"""Who can see a feature that is still being tried out.

A feature with the ``audience`` scope starts with only the pilots its
managers add, and can be opened to everyone in the alliance. Access itself is
decided in ``groups.helpers.feature_access``; this module reads and changes
the setting. See docs/auth/authorization.md, "Who can see it".

Every change is written to the audit log and sent as
``feature_audience_changed``, so a feature with its own change log can show it.
"""

from __future__ import annotations

from django.contrib.auth.models import User
from django.db import transaction
from django.dispatch import Signal

from audit.helpers import record_change
from eveonline.helpers.characters.characters import main_characters_only
from eveonline.helpers.characters.identity import primary_refs_for_users
from eveonline.models import EveCharacter
from groups.features.registry import FEATURE_DEFINITIONS, FeatureDefinition
from groups.features.types import FeatureScope
from groups.helpers.feature_access import can_use_feature
from groups.models import FeatureAudience, FeatureAudiencePilot, PilotFeature

MIN_QUERY = 2
MAX_RESULTS = 10

# Sent inside the change's transaction, with ``user`` (who changed it),
# ``code``, ``label``, ``field`` ("audience" or "pilot"), ``old`` and ``new``.
feature_audience_changed = Signal()


class NotInAudience(Exception):
    """The pilot isn't one the feature can be opened to."""


def audience_feature(code: str) -> FeatureDefinition | None:
    definition = FEATURE_DEFINITIONS.get(code)
    if definition is None or definition.scope != FeatureScope.AUDIENCE:
        return None
    return definition


def can_manage_audience(user, definition: FeatureDefinition) -> bool:
    if not definition.managed_by:
        return bool(user.is_active and user.is_superuser)
    return can_use_feature(user, definition.managed_by)


def _eligible_users(code: str):
    """Active users with an affiliation the feature is wired to."""
    return User.objects.filter(
        is_active=True,
        useraffiliation__affiliation__in=PilotFeature.objects.filter(
            code=code
        ).values("affiliations"),
    )


def _pilot(user_id: int, character_id: int, name: str) -> dict:
    return {
        "user_id": user_id,
        "character_id": character_id,
        "character_name": name,
    }


def read_audience(code: str) -> dict:
    row = FeatureAudience.objects.filter(code=code).first()
    if row is None:
        return {"everyone": False, "pilots": []}
    user_ids = list(row.pilots.values_list("user_id", flat=True))
    mains = primary_refs_for_users(user_ids)
    usernames = dict(
        User.objects.filter(
            pk__in=[pk for pk in user_ids if pk not in mains]
        ).values_list("pk", "username")
    )
    pilots = [
        _pilot(pk, *mains.get(pk, (0, usernames.get(pk, ""))))
        for pk in user_ids
    ]
    pilots.sort(key=lambda pilot: pilot["character_name"].lower())
    return {"everyone": row.everyone, "pilots": pilots}


def audience_is_everyone(code: str) -> bool:
    return FeatureAudience.objects.filter(code=code, everyone=True).exists()


def audience_user_ids(code: str, among=None) -> set[int]:
    """The pilots on the list, for messages about a feature that isn't open
    to everyone yet. With ``among`` (user ids), which of them the setting
    lets in, also once it is open to everyone."""
    if among is not None:
        users = _eligible_users(code).filter(pk__in=list(among))
        if not audience_is_everyone(code):
            users = users.filter(
                pk__in=FeatureAudiencePilot.objects.filter(
                    audience__code=code
                ).values("user")
            )
        return set(users.values_list("pk", flat=True))
    return set(
        FeatureAudiencePilot.objects.filter(
            audience__code=code, user__in=_eligible_users(code)
        ).values_list("user_id", flat=True)
    )


def find_pilots(code: str, query: str) -> list[dict]:
    """Alliance pilots not on the list yet, by their main's name."""
    needle = (query or "").strip()
    if len(needle) < MIN_QUERY:
        return []
    characters = (
        main_characters_only(
            EveCharacter.objects.filter(
                character_name__icontains=needle,
                user__in=_eligible_users(code),
            )
        )
        .exclude(
            user__in=FeatureAudiencePilot.objects.filter(
                audience__code=code
            ).values("user")
        )
        .order_by("character_name")
        .values_list("user_id", "character_id", "character_name")
    )
    # A pilot without a main can match with several characters.
    found: dict[int, dict] = {}
    for user_id, character_id, name in characters[: MAX_RESULTS * 4]:
        found.setdefault(user_id, _pilot(user_id, character_id, name))
    return list(found.values())[:MAX_RESULTS]


def _name(user) -> str:
    return primary_refs_for_users([user.pk]).get(user.pk, (0, user.username))[
        1
    ]


def _record(by, definition, field: str, old: str, new: str, summary: str):
    record_change(by, f"{definition.code}: {summary}")
    feature_audience_changed.send(
        sender=FeatureAudience,
        user=by,
        code=definition.code,
        label=definition.label,
        field=field,
        old=old,
        new=new,
    )


def _locked(code: str) -> FeatureAudience:
    FeatureAudience.objects.get_or_create(code=code)
    return FeatureAudience.objects.select_for_update().get(code=code)


def _audience_text(everyone: bool) -> str:
    return "Everyone in the alliance" if everyone else "Only added pilots"


@transaction.atomic
def set_everyone(definition: FeatureDefinition, everyone: bool, by) -> None:
    """Open the feature to the alliance, or back to the added pilots."""
    row = _locked(definition.code)
    if row.everyone == everyone:
        return
    row.everyone = everyone
    row.save(update_fields=["everyone", "updated_at"])
    new = _audience_text(everyone)
    _record(
        by,
        definition,
        "audience",
        _audience_text(not everyone),
        new,
        f"who can see it set to {new}",
    )


@transaction.atomic
def add_pilot(definition: FeatureDefinition, user_id: int, by) -> None:
    pilot = _eligible_users(definition.code).filter(pk=user_id).first()
    if pilot is None:
        raise NotInAudience
    row = _locked(definition.code)
    _, created = FeatureAudiencePilot.objects.get_or_create(
        audience=row, user=pilot, defaults={"added_by": by}
    )
    if created:
        name = _name(pilot)
        _record(by, definition, "pilot", "", name, f"added {name}")


@transaction.atomic
def remove_pilot(definition: FeatureDefinition, user_id: int, by) -> None:
    row = _locked(definition.code)
    entry = row.pilots.filter(user_id=user_id).select_related("user").first()
    if entry is None:
        return
    name = _name(entry.user)
    entry.delete()
    _record(by, definition, "pilot", name, "", f"removed {name}")
