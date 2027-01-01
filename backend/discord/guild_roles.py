"""Map existing Discord roles on a corporation or tribe server.

The alliance Discord and a Fishermen server are not mapped here. This module
adds and removes mapped roles for linked accounts, and sets their nickname
to `[TICKER] Main`, as the alliance Discord does. It does not kick anyone,
and it does not create, rename, or delete roles. Removing unmapped roles
from people who left is discord.guild_departures, when a corporation turns
it on.
"""

import logging
from datetime import timedelta

import requests
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from ratelimit import RateLimitException

from discord import bot_permissions
from discord.client import DiscordClient, discord_error_code
from discord.core import format_discord_nickname
from discord.models import DiscordGuild, DiscordRoleMapping, DiscordUser
from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.models import EveCharacter, EveCorporation
from tribes.models import Tribe, TribeGroupMembership

logger = logging.getLogger(__name__)

# Discord permission and error codes.
KICK_MEMBERS = 1 << 1
BAN_MEMBERS = 1 << 2
ADMINISTRATOR = 1 << 3
MANAGE_GUILD = 1 << 5
MANAGE_ROLES = 1 << 28
# A role carrying any of these is never handed out automatically: it would
# make every holder a moderator of the server.
MODERATION_PERMISSIONS = (
    ADMINISTRATOR | MANAGE_GUILD | MANAGE_ROLES | BAN_MEMBERS | KICK_MEMBERS
)
# A tribe group's external server gives one role to every member, so it also
# refuses these (``assignable_roles``).
MANAGE_CHANNELS = 1 << 4
MANAGE_MESSAGES = 1 << 13
MENTION_EVERYONE = 1 << 17
MANAGE_NICKNAMES = 1 << 27
MANAGE_WEBHOOKS = 1 << 29
MODERATE_MEMBERS = 1 << 40
EVERY_MEMBER_PERMISSIONS = (
    MODERATION_PERMISSIONS
    | MANAGE_CHANNELS
    | MANAGE_MESSAGES
    | MENTION_EVERYONE
    | MANAGE_NICKNAMES
    | MANAGE_WEBHOOKS
    | MODERATE_MEMBERS
)
MISSING_ACCESS = 50001
MISSING_PERMISSIONS = 50013
UNKNOWN_GUILD = 10004
UNKNOWN_MEMBER = 10007
UNKNOWN_ROLE = 10011
# Missing Permissions on one nickname means that person outranks the bot
# (or owns the server). On this many in a row, the bot has lost Manage
# Nicknames, so the pass stops renaming.
NICKNAME_LOST_AFTER = 3

# A call that means this server can no longer be managed.
STOP_CODES = {
    MISSING_ACCESS,
    MISSING_PERMISSIONS,
    UNKNOWN_GUILD,
    UNKNOWN_MEMBER,
}

CORPORATION_STATES = (
    DiscordRoleMapping.STATE_MEMBER,
    DiscordRoleMapping.STATE_DIRECTOR,
    DiscordRoleMapping.STATE_RECRUITER,
    DiscordRoleMapping.STATE_STRUCTURE_MANAGER,
    DiscordRoleMapping.STATE_ALLIANCE_MEMBER,
)
TRIBE_STATES = (
    DiscordRoleMapping.STATE_MEMBER,
    DiscordRoleMapping.STATE_ALLIANCE_MEMBER,
)

# Office states belong to a corporation. A tribe save cannot include them.
CORPORATION_ONLY_STATES = frozenset(CORPORATION_STATES) - frozenset(
    TRIBE_STATES
)


class MappingError(ValueError):
    """A role mapping the form cannot save. `code` is the API detail."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class _StopGuild(Exception):
    """This server's bot can no longer edit roles. Stop the pass."""


def install_block_reason(
    guild_id, *, corporation_id=None, tribe_id=None
) -> str | None:
    """Why this install must not exchange its OAuth code, or None.

    Exchanging the code adds the bot. On a server the bot is already in,
    that resets the bot's managed role to whatever the URL requested, so a
    protected server is refused before the exchange. `missing_guild` is
    refused for the same reason: an empty guild id used to fall through
    and exchange anyway.
    """
    try:
        parsed = int(guild_id or 0)
    except (TypeError, ValueError):
        return "missing_guild"
    if not parsed:
        return "missing_guild"
    if parsed == int(settings.DISCORD_GUILD_ID or 0):
        return "alliance_server"
    if DiscordGuild.objects.filter(guild_id=parsed, is_primary=True).exists():
        return "alliance_server"
    if DiscordGuild.objects.filter(
        guild_id=parsed, tribe_group_bindings__isnull=False
    ).exists():
        return "alliance_server"
    corporations = EveCorporation.objects.filter(
        discord_guild__guild_id=parsed
    )
    if corporation_id is not None:
        corporations = corporations.exclude(corporation_id=corporation_id)
    if corporations.exists():
        return "guild_taken"
    tribes = Tribe.objects.filter(discord_guild__guild_id=parsed)
    if tribe_id is not None:
        tribes = tribes.exclude(pk=tribe_id)
    if tribes.exists():
        return "guild_taken"
    return None


def _protected(guild: DiscordGuild) -> bool:
    """Alliance Discord or a Fishermen server. Never pass one to for_guild
    from this module."""
    if guild.is_primary or guild.guild_id == int(
        settings.DISCORD_GUILD_ID or 0
    ):
        return True
    return guild.tribe_group_bindings.exists()


def guild_owner(guild: DiscordGuild):
    """The one corporation or tribe this server belongs to, else None."""
    corporations = list(guild.corporations.all()[:2])
    tribes = list(guild.tribes.all()[:2])
    if len(corporations) + len(tribes) != 1:
        return None
    if corporations:
        return "corporation", corporations[0]
    return "tribe", tribes[0]


def clear_role_mappings(guild: DiscordGuild | None) -> None:
    """Drop mappings once nothing on the site still points at the server."""
    if guild is None:
        return
    if guild.corporations.exists() or guild.tribes.exists():
        return
    guild.role_mappings.all().delete()
    guild.added_corporations.all().delete()
    # The member policy belongs to the corporation that set it.
    guild.member_exemptions.all().delete()
    guild.member_removals.all().delete()
    guild.member_policy = DiscordGuild.MEMBER_POLICY_OFF
    guild.member_action = DiscordGuild.MEMBER_ACTION_OFF
    guild.members_held_at = None
    guild.members_held_count = 0
    guild.members_approved_at = None
    guild.strip_roles_on_leave = False
    guild.roles_strip_held_at = None
    guild.roles_strip_held_count = 0
    guild.roles_strip_approved_at = None
    guild.role_strips.all().delete()
    guild.save(
        update_fields=[
            "member_policy",
            "member_action",
            "members_held_at",
            "members_held_count",
            "members_approved_at",
            "strip_roles_on_leave",
            "roles_strip_held_at",
            "roles_strip_held_count",
            "roles_strip_approved_at",
            "updated_at",
        ]
    )


def _bits(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _mark_cannot_manage(guild: DiscordGuild) -> None:
    guild.can_manage_roles = False
    guild.bot_is_administrator = False
    guild.bot_permissions = None
    guild.can_kick_members = False
    guild.roles_checked_at = timezone.now()
    guild.save(
        update_fields=[
            "can_manage_roles",
            "bot_is_administrator",
            "bot_permissions",
            "can_kick_members",
            "roles_checked_at",
            "updated_at",
        ]
    )


def _permission_lost(error: BaseException) -> bool:
    if not isinstance(error, requests.HTTPError):
        return False
    status = error.response.status_code if error.response is not None else None
    return discord_error_code(error) in STOP_CODES or status in (401, 403, 404)


def _read_roles(client):
    """The bot's member record and the server's roles, or an exception."""
    try:
        me = client.get_current_user()
        member = client.get_user(me["id"])
        roles = client.get_roles()
    except (requests.RequestException, RateLimitException) as error:
        return error
    if not isinstance(roles, list) or not isinstance(member, dict):
        return None
    return member, roles


def _role_id(role) -> int | None:
    try:
        return int(role["id"])
    except (KeyError, TypeError, ValueError):
        return None


def _held_permissions(guild: DiscordGuild, roles: list, member: dict) -> int:
    """Permissions from @everyone plus the roles this member holds.

    GET /guilds/{id}/members/{id} has no ``permissions`` field. That
    field is only on an interaction member, so reading it reported every
    real install as unable to edit roles.
    """
    by_id = {}
    for role in roles:
        role_id = _role_id(role)
        if role_id is not None:
            by_id[role_id] = role
    held = {guild.guild_id}
    for raw in member.get("roles") or []:
        try:
            held.add(int(raw))
        except (TypeError, ValueError):
            continue
    bits = 0
    for role_id in held:
        role = by_id.get(role_id)
        if role is not None:
            bits |= _bits(role.get("permissions"))
    return bits


def _own_permissions(roles: list, member: dict) -> int:
    """Permissions from the roles the bot was given, without @everyone's."""
    held = {str(role_id) for role_id in member.get("roles") or []}
    bits = 0
    for role in roles:
        if str(role.get("id")) in held:
            bits |= _bits(role.get("permissions"))
    return bits


def _catalog(guild: DiscordGuild, roles: list, member: dict):
    bot_role_ids = {int(role_id) for role_id in member.get("roles") or []}
    positions = [
        int(role.get("position") or 0)
        for role in roles
        if _role_id(role) in bot_role_ids
    ]
    bot_position = max(positions, default=0)
    permissions = _held_permissions(guild, roles, member)
    can_manage = bool(permissions & (ADMINISTRATOR | MANAGE_ROLES))
    rows = []
    for role in roles:
        role_id = _role_id(role)
        if role_id is None:
            continue
        position = int(role.get("position") or 0)
        managed = bool(role.get("managed"))
        everyone = role_id == guild.guild_id or role.get("name") == "@everyone"
        rows.append(
            {
                "id": str(role_id),
                "name": str(role.get("name") or "")[:100],
                "position": position,
                "managed": managed,
                "assignable": (
                    can_manage
                    and not everyone
                    and not managed
                    and position < bot_position
                ),
            }
        )
    rows.sort(key=lambda row: row["position"], reverse=True)
    return rows, can_manage


def assignable_roles(guild: DiscordGuild, client) -> list[dict]:
    """The roles the bot may give on this server, read live, stored nowhere:
    below the bot's top role, not @everyone or managed, and granting no
    moderation permission (EVERY_MEMBER_PERMISSIONS). Raises what the read
    raised. For callers whose server is one ``snapshot_guild_roles`` must
    not touch (a tribe group's external server)."""
    read = _read_roles(client)
    if isinstance(read, BaseException):
        raise read
    if read is None:
        raise requests.RequestException("Discord returned no roles")
    member, roles = read
    permissions = {
        _role_id(role): _bits(role.get("permissions")) for role in roles
    }
    rows, _ = _catalog(guild, roles, member)
    return [
        {"id": int(row["id"]), "name": row["name"]}
        for row in rows
        if row["assignable"]
        and not permissions.get(int(row["id"]), 0) & EVERY_MEMBER_PERMISSIONS
    ]


def snapshot_guild_roles(guild: DiscordGuild, client=None) -> bool:
    """Store the roles this bot can assign, and whether it may edit roles.

    Page views read the stored rows. A protected server is left untouched.
    A permission failure is recorded so the form can ask for the bot again.
    Discord being down leaves the previous snapshot in place. `client` is
    the guild's client; the corporation invite refresh passes the one it
    already built.
    """
    if _protected(guild):
        logger.warning(
            "Not reading roles on protected Discord guild %s", guild.guild_id
        )
        return False
    if client is None:
        client = DiscordClient.for_guild(guild.guild_id)
    loaded = _read_roles(client)
    if isinstance(loaded, BaseException):
        if _permission_lost(loaded):
            _mark_cannot_manage(guild)
        else:
            logger.warning(
                "Discord role snapshot for guild %s failed: %s",
                guild.guild_id,
                loaded,
            )
        return False
    if loaded is None:
        return False
    member, roles = loaded
    rows, can_manage = _catalog(guild, roles, member)
    guild.roles = rows
    guild.can_manage_roles = can_manage
    guild.can_kick_members = bool(
        _held_permissions(guild, roles, member)
        & (ADMINISTRATOR | KICK_MEMBERS)
    )
    guild.roles_checked_at = timezone.now()
    guild.save(
        update_fields=[
            "roles",
            "can_manage_roles",
            "can_kick_members",
            "roles_checked_at",
            "updated_at",
        ]
    )
    bot_permissions.store_bot_permissions(
        guild, _own_permissions(roles, member)
    )
    _refresh_mapping_problems(guild, {int(row["id"]): row for row in rows})
    return True


def _role_rows(guild: DiscordGuild) -> list:
    """Every row that hands out a role here: the server's corporation's or
    tribe's, and the added corporations'."""
    return [
        *guild.role_mappings.all(),
        *guild.added_corporations.filter(role_id__isnull=False),
    ]


def _refresh_mapping_problems(guild: DiscordGuild, by_id: dict) -> None:
    for mapping in _role_rows(guild):
        row = by_id.get(mapping.role_id)
        if row is None:
            problem = DiscordRoleMapping.PROBLEM_MISSING
        elif not row["assignable"]:
            problem = DiscordRoleMapping.PROBLEM_ABOVE_BOT
        else:
            problem = ""
        if mapping.problem != problem:
            mapping.problem = problem
            mapping.save(update_fields=["problem", "updated_at"])


def _known_role_ids(guild: DiscordGuild) -> set[int]:
    ids = set()
    for row in guild.roles or []:
        try:
            ids.add(int(row["id"]))
        except (KeyError, TypeError, ValueError):
            continue
    return ids


def pick_role(guild: DiscordGuild, role_id) -> int | None:
    """A role id from the form, or None when it is empty."""
    if role_id in (None, ""):
        return None
    try:
        parsed = int(role_id)
    except (TypeError, ValueError) as exc:
        raise MappingError("unknown_role") from exc
    if parsed not in _known_role_ids(guild):
        raise MappingError("unknown_role")
    return parsed


def lock_setup(guild: DiscordGuild) -> None:
    """One change to a server's roles and corporations at a time, so two
    rows can't end up with one role. Held until the transaction ends."""
    DiscordGuild.objects.select_for_update().get(pk=guild.pk)


def _save_added_roles(guild: DiscordGuild, rows: list, taken: set) -> None:
    """The form's changes to the added corporations, inside its save.
    ``taken`` are the roles the other rows use. A corporation the form
    doesn't list keeps what it has, and one that isn't added yet is
    ignored: adding asks its leaders first."""
    form = {row.corporation_id: row for row in rows}
    guild.added_corporations.filter(
        corporation__corporation_id__in=[
            row.corporation_id for row in rows if row.remove
        ]
    ).delete()
    used = set(taken)
    changed = []
    for row in guild.added_corporations.select_related("corporation"):
        asked = form.get(row.corporation.corporation_id)
        role_id = pick_role(guild, asked.role_id) if asked else row.role_id
        if role_id is not None and role_id in used:
            raise MappingError("duplicate_role")
        used.add(role_id)
        if role_id != row.role_id:
            row.role_id = role_id
            row.problem = ""
            changed.append(row)
    # Cleared first, so two rows can swap roles.
    guild.added_corporations.filter(pk__in=[r.pk for r in changed]).update(
        role_id=None
    )
    for row in changed:
        row.save(update_fields=["role_id", "problem", "updated_at"])


def replace_role_mappings(
    guild: DiscordGuild,
    rows: list,
    allowed: set[str],
    added: list | None = None,
) -> None:
    """Replace this server's mappings with the form. Empty role clears a state.

    ``added`` are the added corporations' roles (``_save_added_roles``).
    """
    if not guild.can_manage_roles or guild.roles_checked_at is None:
        raise MappingError("cannot_manage_roles")
    chosen: dict[str, int] = {}
    for row in rows:
        state = getattr(row, "state", None) or (
            row.get("state") if isinstance(row, dict) else None
        )
        role_id = (
            getattr(row, "role_id", None)
            if not isinstance(row, dict)
            else row.get("role_id")
        )
        if state not in allowed:
            raise MappingError("state_not_allowed")
        parsed = pick_role(guild, role_id)
        if parsed is None:
            continue
        if parsed in chosen.values():
            raise MappingError("duplicate_role")
        chosen[state] = parsed

    with transaction.atomic():
        lock_setup(guild)
        _save_added_roles(guild, added or [], set(chosen.values()))
        guild.role_mappings.all().delete()
        DiscordRoleMapping.objects.bulk_create(
            [
                DiscordRoleMapping(guild=guild, state=state, role_id=role_id)
                for state, role_id in chosen.items()
            ]
        )
    transaction.on_commit(lambda: queue_reconcile(guild.pk))


def queue_reconcile(guild_pk: int) -> None:
    # guild_roles is imported by discord.tasks, so this import stays local.
    from discord.tasks import (  # pylint: disable=import-outside-toplevel
        reconcile_guild_role_mappings as reconcile_task,
    )

    reconcile_task.delay(guild_pk)


def tribe_bot_configured() -> bool:
    return bool(
        settings.DISCORD_CLIENT_ID and settings.DISCORD_TRIBE_BOT_REDIRECT_URL
    )


def link_tribe_guild(tribe: Tribe, guild: dict) -> int | None:
    """Point the tribe at the server the bot was just added to.

    Returns the previous server id when the tribe moved, so the caller
    can release it. Does not call Discord.
    """
    guild_id = int(guild["id"])
    blocked = install_block_reason(guild_id, tribe_id=tribe.pk)
    if blocked:
        raise MappingError(blocked)
    row, _ = DiscordGuild.objects.update_or_create(
        guild_id=guild_id,
        defaults={
            "name": str(guild.get("name") or "")[:255] or str(guild_id),
            "is_active": True,
            "last_seen_at": timezone.now(),
        },
    )
    previous_id = None
    if tribe.discord_guild_id and tribe.discord_guild_id != row.pk:
        previous_id = tribe.discord_guild.guild_id
    tribe.discord_guild = row
    tribe.save(update_fields=["discord_guild", "updated_at"])
    if previous_id is not None:
        old = DiscordGuild.objects.filter(guild_id=previous_id).first()
        clear_role_mappings(old)
    return previous_id


def unlink_tribe_guild(tribe: Tribe) -> int | None:
    """Drop the tribe's server. Returns its guild id when there was one."""
    guild = tribe.discord_guild
    if guild is None:
        return None
    guild_id = guild.guild_id
    tribe.discord_guild = None
    tribe.save(update_fields=["discord_guild", "updated_at"])
    clear_role_mappings(guild)
    return guild_id


def tribe_discord_settings(tribe: Tribe) -> dict:
    guild = tribe.discord_guild
    payload = role_sync_payload(guild)
    return {
        "available": tribe_bot_configured(),
        "connected": guild is not None,
        "guild_name": guild.name if guild else None,
        "bot_access": bot_permissions.access_out(
            bot_permissions.TRIBE, tribe.pk, guild
        ),
        **payload,
    }


def queue_snapshot(guild_pk: int) -> None:
    # guild_roles is imported by discord.tasks, so this import stays local.
    from discord.tasks import (  # pylint: disable=import-outside-toplevel
        snapshot_guild_roles_task,
    )

    snapshot_guild_roles_task.delay(guild_pk)


def role_sync_payload(guild: DiscordGuild | None) -> dict:
    """What the settings form reads. No Discord calls."""
    if guild is None:
        return {
            "can_manage_roles": False,
            "checked": False,
            "checked_at": None,
            "roles": [],
            "mappings": [],
            "strip_on_leave": False,
            "strip_held": None,
            "strip_checked_at": None,
            "strip_last_count": 0,
            "strip_pending": [],
            "strip_pending_total": 0,
            "strip_recent": [],
        }
    mapped = {
        mapping.role_id: mapping for mapping in guild.role_mappings.all()
    }
    in_use = {row.role_id for row in _role_rows(guild)}
    roles = []
    for row in guild.roles or []:
        try:
            role_id = int(row["id"])
        except (KeyError, TypeError, ValueError):
            continue
        if row.get("assignable") or role_id in in_use:
            roles.append(
                {"id": str(role_id), "name": row.get("name") or str(role_id)}
            )
    return {
        "can_manage_roles": bool(guild.can_manage_roles),
        "checked": guild.roles_checked_at is not None,
        "checked_at": guild.roles_checked_at,
        "roles": roles,
        "mappings": [
            {
                "state": mapping.state,
                "role_id": str(mapping.role_id),
                "problem": mapping.problem or None,
            }
            for mapping in mapped.values()
        ],
        "strip_on_leave": bool(guild.strip_roles_on_leave),
        "strip_held": (
            {
                "since": guild.roles_strip_held_at,
                "count": guild.roles_strip_held_count,
                "approved": guild.roles_strip_approved_at is not None,
            }
            if guild.roles_strip_held_at is not None
            else None
        ),
        "strip_checked_at": guild.roles_strip_checked_at,
        "strip_last_count": guild.roles_strip_last_count,
        **_strip_lists(guild),
    }


# The Settings tab lists this many people waiting and recently stripped.
STRIP_LIST_LIMIT = 50


def _strip_lists(guild: DiscordGuild) -> dict:
    """Who is waiting to lose their roles, and whose roles were removed
    (discord.guild_departures), for the Settings tab."""
    grace = timedelta(hours=guild.member_grace_hours)
    pending = guild.role_strips.filter(stripped_at__isnull=True)
    recent = guild.role_strips.filter(stripped_at__isnull=False).order_by(
        "-stripped_at"
    )
    return {
        "strip_pending_total": pending.count(),
        "strip_pending": [
            {
                "discord_id": str(row.discord_id),
                "username": row.username or None,
                "display_name": row.display_name or None,
                "flagged_at": row.flagged_at,
                "strip_after": row.flagged_at + grace,
            }
            for row in pending[:STRIP_LIST_LIMIT]
        ],
        "strip_recent": [
            {
                "discord_id": str(row.discord_id),
                "username": row.username or None,
                "display_name": row.display_name or None,
                "stripped_at": row.stripped_at,
                "roles": [
                    {"id": str(role.get("id")), "name": role.get("name") or ""}
                    for role in row.roles or []
                    if isinstance(role, dict)
                ],
            }
            for row in recent[:STRIP_LIST_LIMIT]
        ],
    }


def _character_user_ids(**filters) -> set[int]:
    return set(
        EveCharacter.objects.filter(
            user_id__isnull=False, **filters
        ).values_list("user_id", flat=True)
    )


def still_counts(corporation: EveCorporation) -> bool:
    """An added corporation counts while it is in the alliance or the
    Associates. Its row stays when it leaves, so its pilots lose the role."""
    alliance = corporation.alliance
    return (
        alliance is not None
        and alliance.alliance_id in FL33T_MEMBER_ALLIANCE_IDS
    )


def member_corporations_here(
    guild: DiscordGuild, corporation: EveCorporation, *, left: bool = False
) -> list[EveCorporation]:
    """Whose members are "corporation members" on this server: the server's
    corporation and the added ones that accepted. With ``left``, also those
    that left the alliance since."""
    added = guild.added_corporations.filter(
        accepted_at__isnull=False
    ).select_related("corporation__alliance")
    return [
        corporation,
        *(
            row.corporation
            for row in added
            if left or still_counts(row.corporation)
        ),
    ]


def allowed_user_ids(
    guild: DiscordGuild, corporation: EveCorporation, *, alliance: bool
) -> set[int]:
    """Site users who belong on a corporation's server: members of the
    corporations here, and the alliance's when it lets them in."""
    allowed = _character_user_ids(
        corporation_id__in=[
            row.corporation_id
            for row in member_corporations_here(guild, corporation)
        ]
    )
    if alliance:
        allowed |= _character_user_ids(
            alliance_id__in=FL33T_MEMBER_ALLIANCE_IDS
        )
    return allowed


def qualifying_user_ids(
    kind: str, owner, states: set[str]
) -> dict[str, set[int]]:
    """Site users who should hold each mapped state. Not an auth.Group source."""
    result: dict[str, set[int]] = {}
    if DiscordRoleMapping.STATE_ALLIANCE_MEMBER in states:
        result[DiscordRoleMapping.STATE_ALLIANCE_MEMBER] = _character_user_ids(
            alliance_id__in=FL33T_MEMBER_ALLIANCE_IDS
        )
    if kind == "corporation":
        if DiscordRoleMapping.STATE_MEMBER in states:
            result[DiscordRoleMapping.STATE_MEMBER] = _character_user_ids(
                corporation_id=owner.corporation_id
            )
        offices = (
            (DiscordRoleMapping.STATE_DIRECTOR, "directors"),
            (DiscordRoleMapping.STATE_RECRUITER, "recruiters"),
            (DiscordRoleMapping.STATE_STRUCTURE_MANAGER, "stewards"),
        )
        for state, field in offices:
            if state not in states:
                continue
            result[state] = set(
                getattr(owner, field)
                .filter(user_id__isnull=False)
                .values_list("user_id", flat=True)
            )
        return result
    if kind == "tribe":
        if DiscordRoleMapping.STATE_MEMBER in states:
            result[DiscordRoleMapping.STATE_MEMBER] = set(
                TribeGroupMembership.objects.filter(
                    tribe_group__tribe_id=owner.pk,
                    status=TribeGroupMembership.STATUS_ACTIVE,
                ).values_list("user_id", flat=True)
            )
        return result
    raise MappingError("state_not_allowed")


def _members(client) -> list:
    return client.get_members()


def _apply(client, discord_id: int, role_id: int, add: bool) -> str:
    try:
        if add:
            client.add_user_role(discord_id, role_id)
        else:
            client.remove_user_role(discord_id, role_id)
    except requests.HTTPError as error:
        code = discord_error_code(error)
        if code == UNKNOWN_ROLE:
            return DiscordRoleMapping.PROBLEM_MISSING
        if code == MISSING_PERMISSIONS:
            return DiscordRoleMapping.PROBLEM_ABOVE_BOT
        if code in STOP_CODES:
            raise _StopGuild() from error
        raise
    return ""


def _role_ids(values) -> set[int]:
    parsed = set()
    for role_id in values or []:
        try:
            parsed.add(int(role_id))
        except (TypeError, ValueError):
            continue
    return parsed


def _accounts(members: list) -> list[tuple[int, set[int], int | None]]:
    """(discord id, role ids, site user id) for people, not bots."""
    parsed = []
    discord_ids = []
    for member in members:
        user = member.get("user") or {}
        if user.get("bot"):
            continue
        try:
            discord_id = int(user["id"])
        except (KeyError, TypeError, ValueError):
            continue
        discord_ids.append(discord_id)
        parsed.append((discord_id, _role_ids(member.get("roles"))))
    linked = dict(
        DiscordUser.objects.filter(id__in=discord_ids).values_list(
            "id", "user_id"
        )
    )
    return [
        (discord_id, current, linked.get(discord_id))
        for discord_id, current in parsed
    ]


def _nicks(members: list) -> dict[int, str | None]:
    """Discord id -> the nickname the member has on this server."""
    nicks = {}
    for member in members:
        user = member.get("user") or {}
        try:
            nicks[int(user["id"])] = member.get("nick")
        except (KeyError, TypeError, ValueError):
            continue
    return nicks


def _sync_account(
    client,
    discord_id: int,
    user_id: int,
    current: set[int],
    mappings,
    qualifying: dict,
    problems: dict,
    failed: set,
) -> tuple[int, int]:
    adds = 0
    removes = 0
    for mapping in mappings:
        should = user_id in qualifying.get(mapping.state, set())
        if should == (mapping.role_id in current):
            continue
        problem = _apply(client, discord_id, mapping.role_id, should)
        if problem:
            problems[mapping.state] = problem
            failed.add(mapping.state)
            continue
        if mapping.state not in failed:
            problems[mapping.state] = ""
        adds += int(should)
        removes += int(not should)
    return adds, removes


def _expected_nicknames(user_ids) -> dict[int, str]:
    """Site user id -> `[TICKER] Main`, like the alliance Discord."""
    mains = primary_characters_for_users(user_ids)
    corporation_ids = {
        main.corporation_id for main in mains.values() if main.corporation_id
    }
    tickers = dict(
        EveCorporation.objects.filter(
            corporation_id__in=corporation_ids
        ).values_list("corporation_id", "ticker")
    )
    return {
        user_id: format_discord_nickname(
            "[" + (tickers.get(main.corporation_id) or "?") + "] ",
            main.character_name,
        )
        for user_id, main in mains.items()
        if main.character_name
    }


class _Nicknames:
    """Set each linked member's nickname, once per pass, until the bot
    turns out not to have Manage Nicknames."""

    def __init__(self, guild: DiscordGuild, client, expected: dict):
        self.guild = guild
        self.client = client
        self.expected = expected
        self.denied_in_a_row = 0
        # Naming members is a choice; where it is off, don't try.
        self.stopped = bot_permissions.lacks(guild, bot_permissions.NAMES)
        self.renamed = 0

    def sync(self, discord_id: int, user_id: int, current) -> None:
        expected = self.expected.get(user_id)
        if self.stopped or not expected or current == expected:
            return
        try:
            self.client.update_user(discord_id, expected)
        except requests.HTTPError as error:
            self._failed(discord_id, error)
            return
        except requests.RequestException as error:
            logger.warning(
                "Discord nickname on guild %s for %s failed: %s",
                self.guild.guild_id,
                discord_id,
                error,
            )
            return
        self.denied_in_a_row = 0
        self.renamed += 1

    def _failed(self, discord_id: int, error) -> None:
        code = discord_error_code(error)
        if code == UNKNOWN_MEMBER:
            return
        if code != MISSING_PERMISSIONS:
            logger.warning(
                "Discord nickname on guild %s for %s failed: %s",
                self.guild.guild_id,
                discord_id,
                error,
            )
            return
        # The server owner, or someone whose top role is above the bot's.
        self.denied_in_a_row += 1
        if self.denied_in_a_row >= NICKNAME_LOST_AFTER:
            self.stopped = True
            logger.warning(
                "Discord guild %s: bot cannot set nicknames (needs Manage "
                "Nicknames and a role above the members)",
                self.guild.guild_id,
            )


def _save_problems(mappings, problems: dict) -> None:
    for mapping in mappings:
        problem = problems.get(mapping.state, "")
        if mapping.problem != problem:
            mapping.problem = problem
            mapping.save(update_fields=["problem", "updated_at"])


def _load_members(guild: DiscordGuild, client):
    try:
        return _members(client)
    except requests.HTTPError as error:
        if discord_error_code(error) in STOP_CODES:
            _mark_cannot_manage(guild)
            return None
        raise
    except (requests.RequestException, RateLimitException) as error:
        logger.warning(
            "Discord role reconcile for guild %s failed: %s",
            guild.guild_id,
            error,
        )
        return None


def reconcile_guild(guild: DiscordGuild) -> None:
    """Add and remove mapped roles for linked accounts on this one server."""
    if _protected(guild) or not guild.can_manage_roles or not guild.is_active:
        return
    mappings = list(guild.role_mappings.all())
    # Roles of a corporation that hasn't accepted are left alone.
    added = list(
        guild.added_corporations.filter(
            role_id__isnull=False, accepted_at__isnull=False
        ).select_related("corporation__alliance")
    )
    if not mappings and not added:
        return
    owned = guild_owner(guild)
    if owned is None:
        logger.warning(
            "Discord guild %s has role mappings and no single owner",
            guild.guild_id,
        )
        return
    kind, owner = owned
    qualifying = qualifying_user_ids(
        kind, owner, {mapping.state for mapping in mappings}
    )
    for row in added:
        qualifying[row.state] = (
            _character_user_ids(corporation_id=row.corporation.corporation_id)
            if still_counts(row.corporation)
            else set()
        )
    mappings += added
    client = DiscordClient.for_guild(guild.guild_id)
    members = _load_members(guild, client)
    if members is None:
        return

    problems = {mapping.state: mapping.problem for mapping in mappings}
    failed: set[str] = set()
    adds = 0
    removes = 0
    accounts = _accounts(members)
    nicknames = _Nicknames(
        guild,
        client,
        _expected_nicknames(
            {user_id for _, _, user_id in accounts if user_id is not None}
        ),
    )
    current_nicks = _nicks(members)
    try:
        for discord_id, current, user_id in accounts:
            if user_id is None:
                continue
            nicknames.sync(discord_id, user_id, current_nicks.get(discord_id))
            added, removed = _sync_account(
                client,
                discord_id,
                user_id,
                current,
                mappings,
                qualifying,
                problems,
                failed,
            )
            adds += added
            removes += removed
    except _StopGuild:
        _mark_cannot_manage(guild)
        return

    _save_problems(mappings, problems)
    if adds or removes or nicknames.renamed:
        logger.info(
            "Discord guild %s role mappings: %s added, %s removed, "
            "%s renamed",
            guild.guild_id,
            adds,
            removes,
            nicknames.renamed,
        )


def reconcile_guild_role_mappings(guild_pk: int | None = None) -> None:
    """One pass over owned servers that have mappings, or a single server."""
    queryset = (
        DiscordGuild.objects.filter(can_manage_roles=True, is_active=True)
        .filter(
            Q(role_mappings__isnull=False)
            | Q(added_corporations__accepted_at__isnull=False)
        )
        .distinct()
    )
    if guild_pk is not None:
        queryset = DiscordGuild.objects.filter(pk=guild_pk)
    for guild in queryset:
        reconcile_guild(guild)
