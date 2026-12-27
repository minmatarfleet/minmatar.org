"""Superuser configuration of tribes and groups, and the log of it.

Owned by the ``tribes.configure`` feature (a STAFF feature: holders of the
``tribes.change_tribegroup`` permission, and superusers). It covers what a
chief must not change on their own: a group's join rules and feature
switches, locks on requirements and ranks, and a tribe's description and
Discord channel. Granting pilot features to a group's members is narrower:
superusers only (``can_grant``).

Every change writes a ``TribeConfigChange`` row (who, what, when, before and
after) and the site-wide audit entry. Chief-level edits (requirements, ranks,
About) log through ``log_change`` too.
"""

from __future__ import annotations

from django.db import transaction

from discord.models import DiscordGuild
from groups.features.registry import FEATURE_DEFINITIONS
from groups.features.types import FeatureScope
from groups.helpers.feature_access import can_use_feature
from groups.models import AffiliationType, PilotFeature
from tribes.helpers.config_log import log_change
from tribes.helpers.structure import (
    DESCRIPTION_MAX,
    StructureError,
)
from tribes.models import (
    Tribe,
    TribeConfigChange,
    TribeGroup,
    TribeGroupRank,
    TribeGroupRequirement,
)

FEATURE = "tribes.configure"
CONTENT_MAX = 20000

TOGGLES = (
    "invite_only",
    "posts_enabled",
    "fleets_enabled",
    "events_enabled",
    "allow_open_fleets",
    "allow_alliance_posts",
    "roster_hidden",
)
TOKEN_TYPES = tuple(value for value, _ in TribeGroup.TOKEN_TYPE_CHOICES)


def can_configure(user) -> bool:
    """The configure feature (superusers always)."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return can_use_feature(user, FEATURE)


def can_grant(user) -> bool:
    """Only superusers hand pilot features to a group (owner decision)."""
    return can_configure(user) and bool(getattr(user, "is_superuser", False))


def can_link_channel(user) -> bool:
    """Superusers only, so nobody looks through or posts into channels that
    aren't theirs (BearThatCares, Dec 24, 2026)."""
    return bool(getattr(user, "is_superuser", False))


LINK_REFUSED = "Only superusers can choose a Discord channel."


CONFIGURE_REFUSED = (
    "Only superusers and staff with the tribes.change_tribegroup permission "
    "can change this."
)
GRANT_REFUSED = "Only superusers can grant or revoke pilot features."


def require_configure(user) -> None:
    if not can_configure(user):
        raise StructureError(CONFIGURE_REFUSED, status_code=403)


def _where(group: TribeGroup) -> str:
    return f"{group.tribe.name} / {group.name}"


# ---- Tribe -------------------------------------------------------------


def update_tribe_details(
    by,
    tribe: Tribe,
    *,
    fields: set[str],
    description: str | None = None,
    discord_channel_id: int | None = None,
    discord_guild_id: int | None = None,
) -> Tribe:
    """Change the tribe's description, Discord channel or its own server.

    ``fields`` names what was sent, so null can clear a channel or server.
    """
    require_configure(by)
    changes_before: dict = {}
    changes_after: dict = {}
    with transaction.atomic():
        tribe = Tribe.objects.select_for_update().get(pk=tribe.pk)
        if "description" in fields:
            text = (description or "").strip()
            if len(text) > DESCRIPTION_MAX:
                raise StructureError(
                    f"Keep the description under {DESCRIPTION_MAX} characters."
                )
            if text != tribe.description:
                changes_before["description"] = tribe.description[:500]
                changes_after["description"] = text[:500]
                tribe.description = text
        if "discord_channel_id" in fields:
            if discord_channel_id is not None and discord_channel_id <= 0:
                raise StructureError("That isn't a Discord channel id.")
            if discord_channel_id != tribe.discord_channel_id:
                if not can_link_channel(by):
                    raise StructureError(LINK_REFUSED, status_code=403)
                changes_before["discord_channel_id"] = tribe.discord_channel_id
                changes_after["discord_channel_id"] = discord_channel_id
                tribe.discord_channel_id = discord_channel_id
        if "discord_guild_id" in fields:
            guild = None
            if discord_guild_id is not None:
                guild = DiscordGuild.objects.filter(
                    guild_id=discord_guild_id, is_active=True
                ).first()
                if guild is None:
                    raise StructureError("The bot isn't in that server.")
            if (guild.pk if guild else None) != tribe.discord_guild_id:
                changes_before["discord_guild_id"] = tribe.discord_guild_id
                changes_after["discord_guild_id"] = guild.pk if guild else None
                tribe.discord_guild = guild
        if not changes_after:
            return tribe
        tribe.save()
        log_change(
            by,
            "tribe",
            f"Tribe {tribe.name}: changed {', '.join(sorted(changes_after))}",
            tribe=tribe,
            before=changes_before,
            after=changes_after,
        )
    return tribe


# ---- Group rules and switches -----------------------------------------


def group_rules(group: TribeGroup) -> dict:
    return {
        "required_token_type": group.required_token_type or None,
        "require_off_trial": group.require_off_trial,
        "allowed_affiliation_ids": sorted(
            group.allowed_affiliations.values_list("pk", flat=True)
        ),
        **{name: bool(getattr(group, name)) for name in TOGGLES},
    }


def update_group_rules(
    by,
    group: TribeGroup,
    *,
    fields: set[str],
    required_token_type: str | None = None,
    require_off_trial: bool | None = None,
    allowed_affiliation_ids: list[int] | None = None,
    toggles: dict | None = None,
) -> dict:
    """Join rules and feature switches. Returns the group's rules now."""
    require_configure(by)
    toggles = toggles or {}
    token = None
    if "required_token_type" in fields:
        token = (required_token_type or "").strip()
        if token and token not in TOKEN_TYPES:
            raise StructureError("That isn't a token type groups can ask for.")
    affiliations = None
    if "allowed_affiliation_ids" in fields:
        ids = set(allowed_affiliation_ids or [])
        affiliations = list(AffiliationType.objects.filter(pk__in=ids))
        if len(affiliations) != len(ids):
            raise StructureError("Unknown affiliation.")
    with transaction.atomic():
        group = TribeGroup.objects.select_for_update().get(pk=group.pk)
        before = group_rules(group)
        if token is not None:
            group.required_token_type = token
        if "require_off_trial" in fields and require_off_trial is not None:
            group.require_off_trial = require_off_trial
        for name, value in toggles.items():
            if name in TOGGLES and value is not None:
                setattr(group, name, bool(value))
        group.save()
        if affiliations is not None:
            group.allowed_affiliations.set(affiliations)
        after = group_rules(group)
        changed = sorted(key for key in after if after[key] != before[key])
        if changed:
            log_change(
                by,
                "rules",
                f"Group {_where(group)}: changed {', '.join(changed)}",
                group=group,
                before={key: before[key] for key in changed},
                after={key: after[key] for key in changed},
            )
    return after


def toggle_changes(group: TribeGroup, values: dict) -> list[str]:
    """The switches in ``values`` (name -> bool or None) that differ from the
    group's: what a chief (without tribes.configure) may not change."""
    return [
        name
        for name in TOGGLES
        if values.get(name) is not None
        and bool(values[name]) != bool(getattr(group, name))
    ]


# ---- Grants ------------------------------------------------------------


def grantable_codes() -> list[str]:
    """Features the members of a group can hold: tribe-membership scope."""
    return sorted(
        code
        for code, definition in FEATURE_DEFINITIONS.items()
        if definition.scope == FeatureScope.TRIBE_MEMBERSHIP
    )


def group_grants(group: TribeGroup) -> list[dict]:
    granted = set(
        PilotFeature.objects.filter(
            code__in=grantable_codes(), tribe_groups=group
        ).values_list("code", flat=True)
    )
    synced = set(
        PilotFeature.objects.filter(code__in=grantable_codes()).values_list(
            "code", flat=True
        )
    )
    return [
        {
            "code": code,
            "label": FEATURE_DEFINITIONS[code].label,
            "description": FEATURE_DEFINITIONS[code].description,
            "granted": code in granted,
            "available": code in synced,
        }
        for code in grantable_codes()
    ]


def set_grant(by, group: TribeGroup, code: str, granted: bool) -> None:
    """Give or take a pilot feature for every active member of the group.

    Superusers only: staff holding ``tribes.configure`` change everything
    else but not this.
    """
    if not can_grant(by):
        raise StructureError(GRANT_REFUSED, status_code=403)
    if code not in grantable_codes():
        raise StructureError("That feature can't be granted to a group.")
    with transaction.atomic():
        feature = (
            PilotFeature.objects.select_for_update().filter(code=code).first()
        )
        if feature is None:
            raise StructureError(
                "That feature isn't set up yet. Run sync_pilot_features.",
                status_code=409,
            )
        has = feature.tribe_groups.filter(pk=group.pk).exists()
        if has == granted:
            return
        if granted:
            feature.tribe_groups.add(group)
        else:
            feature.tribe_groups.remove(group)
        log_change(
            by,
            "grant",
            f"Group {_where(group)}: {'granted' if granted else 'revoked'} "
            f"{code}",
            group=group,
            before={"code": code, "granted": has},
            after={"code": code, "granted": granted},
        )


# ---- Locks -------------------------------------------------------------


def chief_may_change(user, item) -> bool:
    """Chiefs change unlocked requirements and ranks; locked ones need the
    configure feature."""
    return not item.locked or can_configure(user)


def refuse_locked(user, item, what: str) -> None:
    if not chief_may_change(user, item):
        raise StructureError(
            f"A superuser locked this {what}. Ask them to change it.",
            status_code=403,
        )


def set_lock(by, item, locked: bool) -> None:
    require_configure(by)
    if isinstance(item, TribeGroupRank):
        group, what = item.tribe_group, f"rank {item.name}"
        action = "rank_lock"
    elif isinstance(item, TribeGroupRequirement):
        group, what = item.tribe_group, f"requirement {item.pk}"
        action = "requirement_lock"
    else:  # pragma: no cover
        raise TypeError(item)
    with transaction.atomic():
        if item.locked == locked:
            return
        before = item.locked
        item.locked = locked
        item.save(update_fields=["locked"])
        log_change(
            by,
            action,
            f"Group {_where(group)}: {'locked' if locked else 'unlocked'} "
            f"{what}",
            group=group,
            before={"locked": before},
            after={"locked": locked},
        )


# ---- About -------------------------------------------------------------


def update_group_about(
    by,
    group: TribeGroup,
    *,
    fields: set[str],
    description: str | None = None,
    content: str | None = None,
) -> TribeGroup:
    """A chief's edit of the group's short description and About write-up
    (markdown, rendered escaped by the site)."""
    before: dict = {}
    after: dict = {}
    with transaction.atomic():
        group = TribeGroup.objects.select_for_update().get(pk=group.pk)
        if "description" in fields:
            text = (description or "").strip()
            if len(text) > DESCRIPTION_MAX:
                raise StructureError(
                    f"Keep the description under {DESCRIPTION_MAX} characters."
                )
            if text != group.description:
                before["description"] = group.description[:500]
                after["description"] = text[:500]
                group.description = text
        if "content" in fields:
            text = (content or "").strip()
            if len(text) > CONTENT_MAX:
                raise StructureError(
                    f"Keep the About text under {CONTENT_MAX:,} characters."
                )
            if text != group.content:
                before["content"] = group.content[:500]
                after["content"] = text[:500]
                group.content = text
        if not after:
            return group
        group.save()
        log_change(
            by,
            "about",
            f"Group {_where(group)}: edited {', '.join(sorted(after))}",
            group=group,
            before=before,
            after=after,
        )
    return group


def config_log(
    *, tribe_id: int | None, group_id: int | None, limit: int, offset: int
):
    rows = TribeConfigChange.objects.select_related(
        "tribe", "tribe_group"
    ).order_by("-created_at", "-id")
    if tribe_id is not None:
        rows = rows.filter(tribe_id=tribe_id)
    if group_id is not None:
        rows = rows.filter(tribe_group_id=group_id)
    return rows.count(), list(rows[offset : offset + limit])
