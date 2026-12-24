"""Set a corporation's affiliation from the site (#3004).

A pilot's affiliation comes from the first ``AffiliationType`` (highest
priority) whose lists match their primary character: the character itself,
its corporation, alliance or faction, or a default type
(``groups.tasks.update_affiliations``, every 30 minutes). The People Team
puts a corporation on a type's corporation list, or takes it off, here;
pilots follow at the next update. Creating or deleting types stays in the
Django admin (superusers).
"""

from __future__ import annotations

from audit.helpers import record_change
from dataclasses import dataclass

from django.db import transaction

from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.models import EveCorporation
from groups.helpers.affiliation_rules import (
    VIA_ALLIANCE,
    VIA_CORPORATION,
    VIA_DEFAULT,
    VIA_FACTION,
)
from groups.helpers.feature_access import can_use_feature, user_has_legacy_perm
from groups.models import (
    AffiliationType,
    CorporationAffiliationChange,
    EveCorporationGroup,
)

FEATURE = "corporations.affiliation.manage"
LEGACY_PERMISSION = "groups.change_affiliationtype"
HISTORY_LIMIT = 20


def can_manage_corporation_affiliations(user) -> bool:
    """The feature, or the admin's change-affiliation permission
    (superusers always)."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return can_use_feature(user, FEATURE) or user_has_legacy_perm(
        user, LEGACY_PERMISSION
    )


@dataclass(frozen=True)
class AffiliationRow:
    affiliation: AffiliationType
    # The corporation is on the type's own corporation list.
    listed: bool
    # Why the corporation's pilots match the type, or None.
    via: str | None


def _via(corporation: EveCorporation, affiliation, listed: bool):
    if listed:
        return VIA_CORPORATION
    alliance_id = corporation.alliance_id
    if alliance_id and any(
        a.pk == alliance_id for a in affiliation.alliances.all()
    ):
        return VIA_ALLIANCE
    faction_id = corporation.faction_id
    if faction_id and any(
        f.pk == faction_id for f in affiliation.factions.all()
    ):
        return VIA_FACTION
    if affiliation.default:
        return VIA_DEFAULT
    return None


def affiliation_rows(corporation: EveCorporation) -> list[AffiliationRow]:
    """Every affiliation type, highest priority first, and how the
    corporation matches it."""
    types = (
        AffiliationType.objects.order_by("-priority")
        .select_related("group")
        .prefetch_related("alliances", "factions")
    )
    listed_ids = set(
        AffiliationType.corporations.through.objects.filter(
            evecorporation_id=corporation.pk
        ).values_list("affiliationtype_id", flat=True)
    )
    rows = []
    for affiliation in types:
        listed = affiliation.pk in listed_ids
        rows.append(
            AffiliationRow(
                affiliation=affiliation,
                listed=listed,
                via=_via(corporation, affiliation, listed),
            )
        )
    return rows


def effective_affiliation(rows: list[AffiliationRow]):
    """The type the corporation's pilots get (unless a pilot is listed by
    name on a higher type): the first that matches."""
    for row in rows:
        if row.via is not None:
            return row.affiliation
    return None


def corporation_groups(corporation: EveCorporation):
    return list(
        EveCorporationGroup.objects.filter(corporation=corporation)
        .select_related("group")
        .order_by("group__name")
    )


def history(**filters):
    """The latest changes matching the filter (``corporation=`` or
    ``affiliation=``), newest first, and their authors' mains."""
    entries = list(
        CorporationAffiliationChange.objects.filter(**filters).select_related(
            "changed_by", "corporation"
        )[:HISTORY_LIMIT]
    )
    primaries = primary_characters_for_users(
        {e.changed_by_id for e in entries if e.changed_by_id}
    )
    return entries, primaries


def set_listed(
    corporation: EveCorporation,
    affiliation: AffiliationType,
    listed: bool,
    by,
) -> bool:
    """Put the corporation on the type's list, or take it off. Returns
    whether anything changed; an unchanged call writes no history."""
    with transaction.atomic():
        # Lock the type so two clicks can't both record the change.
        affiliation = (
            AffiliationType.objects.select_for_update()
            .select_related("group")
            .get(pk=affiliation.pk)
        )
        on_list = affiliation.corporations.filter(pk=corporation.pk).exists()
        if on_list == listed:
            return False
        if listed:
            affiliation.corporations.add(corporation)
        else:
            affiliation.corporations.remove(corporation)
        CorporationAffiliationChange.objects.create(
            corporation=corporation,
            affiliation=affiliation,
            affiliation_name=str(affiliation)[:150],
            action=(
                CorporationAffiliationChange.ACTION_ADDED
                if listed
                else CorporationAffiliationChange.ACTION_REMOVED
            ),
            changed_by=by,
        )
        # Not undone from the list: it gives and takes roles.
        record_change(
            by,
            f"{corporation.name} {'added to' if listed else 'removed from'} "
            f"{affiliation}",
            screen="affiliation_types",
        )
    return True
