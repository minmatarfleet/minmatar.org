"""Isolated secondary Discord guild seats for tribe groups."""

from __future__ import annotations

import logging
from datetime import timedelta
from functools import partial
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests
from django.conf import settings
from django.contrib.auth.models import User
from django.core import signing
from django.db import transaction
from django.utils import timezone

from app.cache import cache_get, cache_set
from app.links import site_url
from discord import bot_permissions
from discord.client import DiscordClient, DiscordError, discord_authorize_url
from discord.core import format_discord_nickname
from discord.helpers import (
    is_discord_permission_denied_error,
    is_discord_unknown_guild_member_error,
)
from discord.models import DiscordGuild, DiscordUser
from eveonline.helpers.characters import user_primary_character
from notifications.service import notify_users
from notifications.types.tribes import TRIBE_EXTERNAL_GUILD_CLEANUP_KEY
from tribes.models import (
    TribeExternalGuild,
    TribeExternalGuildSeat,
    TribeGroup,
    TribeGroupMembership,
)

logger = logging.getLogger(__name__)

CLEANUP_FAILURE_ALERT_THRESHOLD = 3
# A 403 kick (role hierarchy or missing Kick Members) does not change until
# someone fixes the guild. Retrying every reconcile only burns the API.
CLEANUP_PERMISSION_RETRY = timedelta(days=1)
# Discord refuses to rename some members (the bot lacks Manage Nicknames, or
# they rank above it). Like a refused kick, asking again every pass is wasted.
NICKNAME_PERMISSION_RETRY = timedelta(days=1)
NICKNAME_REFUSED_KEY = "tribes:external_guild:nick_refused:v1:{seat_id}"
_PERMISSION_KICK_MARKER = "the bot cannot kick them"
# The taskboard rule that lists stuck seats for the group's chiefs.
EXTERNAL_GUILD_CLEANUP_RULE = "external_guild_cleanup"
OAUTH_STATE_SALT = "tribes.external_guild.oauth"
OAUTH_STATE_MAX_AGE = 60 * 60 * 24 * 7

# Pulse / Fishermen secondary guild. Approve DMs no-op without this binding.
# Entitled seats get Minmatar Fleet Alliance (grant only — never a kick filter).
FISHERMEN_GROUP_CODE = "pulse.fishermen"
FISHERMEN_GUILD_ID = 834087499658952735
FISHERMEN_MEMBER_ROLE_ID = 1543301902375329922  # Minmatar Fleet Alliance
FISHERMEN_ALERT_CHANNEL_ID = 1543302547157286972  # info-fl33t

# Secondary guild nicks are alliance-branded, not corp ticker.
EXTERNAL_GUILD_NICK_PREFIX = "[FL33T] "


def expected_external_guild_nickname(eve_name: str) -> str:
    """`[FL33T] Primary Character Name`, truncated to Discord's 32-char limit."""
    name = (eve_name or "").strip()
    if not name:
        return ""
    return format_discord_nickname(EXTERNAL_GUILD_NICK_PREFIX, name)


# Seats that still hold (or may hold) a place on the server.
LIVE_SEATS = (
    TribeExternalGuildSeat.STATUS_PENDING_JOIN,
    TribeExternalGuildSeat.STATUS_PRESENT,
    TribeExternalGuildSeat.STATUS_PENDING_REMOVE,
    TribeExternalGuildSeat.STATUS_CLEANUP_FAILED,
)

# Members without a seat are invited (a DM each) this many per binding on each
# reconcile (every 15 minutes), so switching on a big group doesn't send them
# all at once.
INVITES_PER_RECONCILE = 20


def client_for_binding(binding: TribeExternalGuild) -> DiscordClient:
    return DiscordClient.for_guild(binding.guild.guild_id)


def binding_for_group(group_id: int) -> TribeExternalGuild | None:
    return (
        TribeExternalGuild.objects.filter(
            tribe_group_id=group_id, is_active=True
        )
        .select_related("guild", "tribe_group", "tribe_group__tribe")
        .first()
    )


def seed_fishermen_external_guild() -> TribeExternalGuild | None:
    """Create the Fishermen binding if the group and Discord guild exist."""
    group = TribeGroup.objects.filter(code=FISHERMEN_GROUP_CODE).first()
    guild = DiscordGuild.objects.filter(guild_id=FISHERMEN_GUILD_ID).first()
    if group is None or guild is None:
        logger.warning(
            "Cannot seed Fishermen external guild: group=%s guild=%s",
            group,
            guild,
        )
        return None
    binding, created = TribeExternalGuild.objects.get_or_create(
        tribe_group=group,
        defaults={
            "guild": guild,
            "member_role_id": FISHERMEN_MEMBER_ROLE_ID,
            "alert_channel_id": FISHERMEN_ALERT_CHANNEL_ID,
            "is_active": True,
        },
    )
    if created:
        logger.info(
            "Seeded Fishermen external guild binding %s → %s",
            group.code,
            guild.name,
        )
    return binding


def _snapshot_fields(user: User) -> dict:
    discord_user = DiscordUser.objects.filter(user_id=user.id).first()
    if not discord_user:
        return {}
    primary = user_primary_character(user)
    username = (discord_user.discord_tag or "").split("#", maxsplit=1)[0]
    return {
        "discord_user_id": discord_user.id,
        "discord_username": username or discord_user.discord_tag or "",
        "discord_nickname": discord_user.nickname or "",
        "eve_name": (primary.character_name if primary else "") or "",
    }


def ensure_seat(
    user: User, binding: TribeExternalGuild
) -> TribeExternalGuildSeat | None:
    fields = _snapshot_fields(user)
    if not fields:
        logger.warning(
            "Cannot create external guild seat for user %s: no DiscordUser",
            user.id,
        )
        return None

    seat, created = TribeExternalGuildSeat.objects.get_or_create(
        binding=binding,
        discord_user_id=fields["discord_user_id"],
        defaults={
            "user": user,
            "discord_username": fields["discord_username"],
            "discord_nickname": fields["discord_nickname"],
            "eve_name": fields["eve_name"],
            "status": TribeExternalGuildSeat.STATUS_PENDING_JOIN,
        },
    )
    update_fields = [
        "user",
        "discord_username",
        "discord_nickname",
        "eve_name",
    ]
    seat.user = user
    seat.discord_username = fields["discord_username"]
    seat.discord_nickname = fields["discord_nickname"]
    seat.eve_name = fields["eve_name"]
    was_removed = seat.status == TribeExternalGuildSeat.STATUS_REMOVED
    if seat.status in (
        TribeExternalGuildSeat.STATUS_REMOVED,
        TribeExternalGuildSeat.STATUS_PENDING_REMOVE,
        TribeExternalGuildSeat.STATUS_CLEANUP_FAILED,
    ):
        seat.status = TribeExternalGuildSeat.STATUS_PENDING_JOIN
        seat.last_error = ""
        seat.failure_count = 0
        update_fields.extend(["status", "last_error", "failure_count"])
        # Once removed, whether they are on the server again is their own
        # doing, until a join through the site adds them.
        if was_removed:
            seat.invited = False
            update_fields.append("invited")
    if not created:
        seat.save(update_fields=update_fields + ["updated_at"])
    return seat


def _save_seat(seat: TribeExternalGuildSeat, *fields: str) -> None:
    seat.save(update_fields=[*fields, "updated_at"])


def _mark_present(seat: TribeExternalGuildSeat) -> None:
    seat.status = TribeExternalGuildSeat.STATUS_PRESENT
    seat.last_error = ""
    seat.failure_count = 0
    seat.last_synced_at = timezone.now()
    _save_seat(
        seat,
        "status",
        "last_error",
        "failure_count",
        "last_synced_at",
        "discord_username",
        "discord_nickname",
    )


def _mark_removed(seat: TribeExternalGuildSeat) -> None:
    seat.status = TribeExternalGuildSeat.STATUS_REMOVED
    seat.last_error = ""
    seat.failure_count = 0
    seat.last_synced_at = timezone.now()
    _save_seat(seat, "status", "last_error", "failure_count", "last_synced_at")


def _http_error_summary(exc: Exception) -> str:
    response = getattr(exc, "response", None)
    if response is None:
        return str(exc)
    try:
        body = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict) and (body.get("message") or body.get("code")):
        message = body.get("message", "")
        code = body.get("code")
        return (f"{response.status_code} {message} (code {code})").strip()
    return str(exc)


def _kick_failure_message(exc: Exception) -> str:
    summary = _http_error_summary(exc)
    if is_discord_permission_denied_error(exc):
        return (
            f"kick: {summary}. Member is still in the guild; "
            "the bot cannot kick them (role hierarchy or missing Kick Members)."
        )
    return f"kick: {summary}"


def is_permission_kick_error(message: str) -> bool:
    """True for a 403 kick: the member is still there and the bot can't
    kick them until the server's roles change."""
    return _PERMISSION_KICK_MARKER in (message or "")


def _permission_kick_on_cooldown(seat: TribeExternalGuildSeat) -> bool:
    """True when a 403 kick was tried recently and should not be repeated."""
    if seat.status != TribeExternalGuildSeat.STATUS_CLEANUP_FAILED:
        return False
    if not is_permission_kick_error(seat.last_error):
        return False
    if seat.updated_at is None:
        return False
    return timezone.now() - seat.updated_at < CLEANUP_PERMISSION_RETRY


def _record_seat_error(
    seat: TribeExternalGuildSeat, error: str, *, alert: bool = False
) -> None:
    message = str(error)[:2000]
    seat.last_error = message
    seat.failure_count = (seat.failure_count or 0) + 1
    fields = ["last_error", "failure_count"]
    if alert and seat.failure_count >= CLEANUP_FAILURE_ALERT_THRESHOLD:
        already_failed = (
            seat.status == TribeExternalGuildSeat.STATUS_CLEANUP_FAILED
        )
        seat.status = TribeExternalGuildSeat.STATUS_CLEANUP_FAILED
        fields.append("status")
        _save_seat(seat, *fields)
        # Once per stuck seat: the chiefs' task stays open until it's gone,
        # so a retry that still fails says nothing new (#3232).
        if not already_failed:
            _alert_cleanup_failed(seat)
        return
    _save_seat(seat, *fields)


def _refresh_identity(seat: TribeExternalGuildSeat, member: dict) -> None:
    user_payload = member.get("user") if isinstance(member, dict) else None
    if not isinstance(user_payload, dict):
        return
    username = user_payload.get("username")
    if isinstance(username, str) and username:
        seat.discord_username = username
    nick = member.get("nick") or user_payload.get("global_name")
    if isinstance(nick, str) and nick:
        seat.discord_nickname = nick


def _refresh_eve_name(seat: TribeExternalGuildSeat) -> None:
    if seat.user_id is None:
        return
    fields = _snapshot_fields(seat.user)
    if fields:
        seat.eve_name = fields["eve_name"]


def _apply_expected_nickname(
    client: DiscordClient, seat: TribeExternalGuildSeat, member: dict
) -> bool:
    """Set `[FL33T] Primary` on the secondary guild. True if Discord was PATCHed."""
    expected = expected_external_guild_nickname(seat.eve_name)
    if not expected:
        return False
    current = member.get("nick") if isinstance(member, dict) else None
    if current == expected:
        seat.discord_nickname = expected
        return False
    refused_key = NICKNAME_REFUSED_KEY.format(seat_id=seat.pk)
    if cache_get(refused_key) == expected:
        return False
    if bot_permissions.lacks(seat.binding.guild, bot_permissions.NAMES):
        return False
    try:
        client.update_user(seat.discord_user_id, expected)
    except (DiscordError, requests.RequestException, RuntimeError) as exc:
        logger.warning(
            "Failed external-guild nick for seat %s (discord %s): %s",
            seat.pk,
            seat.discord_user_id,
            exc,
        )
        if is_discord_permission_denied_error(exc):
            cache_set(
                refused_key,
                expected,
                int(NICKNAME_PERMISSION_RETRY.total_seconds()),
            )
        return False
    seat.discord_nickname = expected
    return True


def _try_oauth_guild_join(
    client: DiscordClient,
    seat: TribeExternalGuildSeat,
    access_token: str,
) -> bool:
    """Join guild via OAuth token. Returns False when the seat was errored."""
    try:
        added = client.add_guild_member(seat.discord_user_id, access_token)
    except DiscordError as exc:
        if getattr(exc, "status_code", None) != 400:
            _record_seat_error(seat, f"guild_join: {exc}")
            return False
    except requests.RequestException as exc:
        _record_seat_error(seat, f"guild_join: {exc}")
        return False
    else:
        # True only when they weren't on the server before.
        if added is True and not seat.invited:
            seat.invited = True
            _save_seat(seat, "invited")
    return True


def _fetch_member_for_entitled_seat(
    client: DiscordClient,
    seat: TribeExternalGuildSeat,
    *,
    send_dm_if_pending: bool,
) -> dict | None:
    """Return Discord member payload, or None when pending/errored."""
    try:
        return client.get_user(seat.discord_user_id)
    except requests.exceptions.HTTPError as exc:
        if is_discord_unknown_guild_member_error(exc):
            seat.status = TribeExternalGuildSeat.STATUS_PENDING_JOIN
            seat.last_error = ""
            _save_seat(seat, "status", "last_error")
            if send_dm_if_pending:
                send_pending_join_dm(seat)
            return None
        _record_seat_error(seat, f"get_member: {exc}")
        return None
    except (DiscordError, requests.RequestException, RuntimeError) as exc:
        _record_seat_error(seat, f"get_member: {exc}")
        return None


def apply_seat(
    seat: TribeExternalGuildSeat,
    *,
    entitled: bool,
    access_token: str | None = None,
    send_dm_if_pending: bool = False,
) -> str:
    """
    Bring a seat to the desired Discord state.

    Returns the resulting seat status.
    """
    client = client_for_binding(seat.binding)
    if not entitled:
        return _apply_remove(seat, client)

    if access_token and not _try_oauth_guild_join(client, seat, access_token):
        return seat.status

    member = _fetch_member_for_entitled_seat(
        client, seat, send_dm_if_pending=send_dm_if_pending
    )
    if member is None:
        return seat.status

    _refresh_eve_name(seat)
    _refresh_identity(seat, member)
    held_roles = {str(role_id) for role_id in member.get("roles") or []}
    if str(seat.binding.member_role_id) not in held_roles:
        try:
            client.add_user_role(
                seat.discord_user_id, seat.binding.member_role_id
            )
        except (DiscordError, requests.RequestException, RuntimeError) as exc:
            _record_seat_error(seat, f"add_role: {exc}")
            return seat.status

    _apply_expected_nickname(client, seat, member)
    _mark_present(seat)
    return seat.status


def _apply_remove(seat: TribeExternalGuildSeat, client: DiscordClient) -> str:
    """Take the seat away: kick only someone the binding itself added to the
    server; anyone else keeps their place and loses the member role. So does
    everyone where the server doesn't let the bot remove people."""
    if seat.status == TribeExternalGuildSeat.STATUS_REMOVED:
        return seat.status
    if seat.binding.guild.is_primary:
        logger.error(
            "Binding %s points at the alliance server: removing nobody",
            seat.binding.pk,
        )
        return seat.status
    # A permission-denied kick does not succeed until the guild changes.
    # Leave the seat failed and try again after CLEANUP_PERMISSION_RETRY.
    if _permission_kick_on_cooldown(seat):
        return seat.status
    # Stay on cleanup_failed across retries so the chiefs are alerted once,
    # not on every pass.
    if seat.status != TribeExternalGuildSeat.STATUS_CLEANUP_FAILED:
        seat.status = TribeExternalGuildSeat.STATUS_PENDING_REMOVE
        _save_seat(seat, "status")
    try:
        if seat.invited and not bot_permissions.lacks(
            seat.binding.guild, bot_permissions.KICK
        ):
            client.kick_guild_member(seat.discord_user_id)
        else:
            client.remove_user_role(
                seat.discord_user_id, seat.binding.member_role_id
            )
    except requests.exceptions.HTTPError as exc:
        if is_discord_unknown_guild_member_error(exc):
            _mark_removed(seat)
            return seat.status
        _record_seat_error(seat, _kick_failure_message(exc), alert=True)
        return seat.status
    except (DiscordError, requests.RequestException, RuntimeError) as exc:
        _record_seat_error(seat, _kick_failure_message(exc), alert=True)
        return seat.status
    _mark_removed(seat)
    return seat.status


def on_membership_became_active(membership: TribeGroupMembership) -> None:
    binding = binding_for_group(membership.tribe_group_id)
    if binding is None:
        return
    seat = ensure_seat(membership.user, binding)
    if seat is None:
        return
    apply_seat(seat, entitled=True, send_dm_if_pending=True)


def on_membership_became_inactive(membership: TribeGroupMembership) -> None:
    binding = binding_for_group(membership.tribe_group_id)
    if binding is None:
        return
    still_active = TribeGroupMembership.objects.filter(
        user=membership.user,
        tribe_group_id=membership.tribe_group_id,
        status=TribeGroupMembership.STATUS_ACTIVE,
    ).exists()
    if still_active:
        return
    seat = (
        TribeExternalGuildSeat.objects.filter(
            binding=binding, user=membership.user
        )
        .exclude(status=TribeExternalGuildSeat.STATUS_REMOVED)
        .first()
    )
    if seat is None:
        fields = _snapshot_fields(membership.user)
        if not fields:
            return
        seat = TribeExternalGuildSeat.objects.filter(
            binding=binding,
            discord_user_id=fields["discord_user_id"],
        ).first()
        if seat is None:
            return
    apply_seat(seat, entitled=False)


def prepare_seats_for_user_delete(user: User) -> None:
    seats = list(
        TribeExternalGuildSeat.objects.filter(user=user)
        .exclude(status=TribeExternalGuildSeat.STATUS_REMOVED)
        .select_related("binding__guild", "binding__tribe_group")
    )
    if not seats:
        return
    fields = _snapshot_fields(user)
    for seat in seats:
        if fields:
            seat.discord_username = fields.get(
                "discord_username", seat.discord_username
            )
            seat.discord_nickname = fields.get(
                "discord_nickname", seat.discord_nickname
            )
            seat.eve_name = (
                fields.get("eve_name", seat.eve_name) or seat.eve_name
            )
        seat.user = None
        _save_seat(
            seat,
            "user",
            "discord_username",
            "discord_nickname",
            "eve_name",
        )
        # A switched-off binding is paused: the seat is dealt with when it
        # is switched on again.
        if seat.binding.is_active:
            apply_seat(seat, entitled=False)


def seat_for_user_group(
    user: User, group_id: int
) -> TribeExternalGuildSeat | None:
    binding = binding_for_group(group_id)
    if binding is None:
        return None
    return (
        TribeExternalGuildSeat.objects.filter(binding=binding, user=user)
        .exclude(status=TribeExternalGuildSeat.STATUS_REMOVED)
        .first()
    )


def allowlisted_redirect_url(url: str) -> str:
    """A page of this website: anything else (another host, a scheme without
    a host such as ``http:host``, a non-http scheme) becomes the site root."""
    base = site_url()
    if not url:
        return base
    try:
        parts = urlsplit(url)
    except ValueError:
        return base
    base_parts = urlsplit(base)
    if parts.scheme or parts.netloc:
        if (
            parts.scheme.lower() not in ("http", "https")
            or parts.netloc.lower() != base_parts.netloc.lower()
            or "@" in parts.netloc
        ):
            return base
        return url
    path = parts.path or "/"
    if not path.startswith("/") or path.startswith("//"):
        return base
    return urlunsplit(
        (
            base_parts.scheme,
            base_parts.netloc,
            path,
            parts.query,
            parts.fragment,
        )
    )


def encode_oauth_state(
    *, group_id: int, user_id: int, redirect_url: str
) -> str:
    return signing.dumps(
        {
            "group_id": group_id,
            "user_id": user_id,
            "redirect_url": allowlisted_redirect_url(redirect_url),
        },
        salt=OAUTH_STATE_SALT,
    )


def decode_oauth_state(state: str) -> dict | None:
    try:
        payload = signing.loads(
            state, salt=OAUTH_STATE_SALT, max_age=OAUTH_STATE_MAX_AGE
        )
    except signing.BadSignature:
        return None
    if not isinstance(payload, dict):
        return None
    if "group_id" not in payload or "user_id" not in payload:
        return None
    payload["redirect_url"] = allowlisted_redirect_url(
        payload.get("redirect_url") or ""
    )
    return payload


def group_page_path(group: TribeGroup) -> str:
    """Site path of the group's page, where join results are shown."""
    return f"/alliance/tribes/{group.tribe_id}/{group.id}/"


def pending_join_return_url(seat: TribeExternalGuildSeat) -> str:
    return f"{site_url()}{group_page_path(seat.binding.tribe_group)}"


def pending_join_oauth_url(seat: TribeExternalGuildSeat) -> str | None:
    redirect_uri = getattr(settings, "DISCORD_EXTERNAL_GUILD_REDIRECT_URL", "")
    if not redirect_uri or seat.user_id is None:
        return None
    state = encode_oauth_state(
        group_id=seat.binding.tribe_group_id,
        user_id=seat.user_id,
        redirect_url=pending_join_return_url(seat),
    )
    return discord_authorize_url(
        settings.DISCORD_CLIENT_ID, redirect_uri, state=state
    )


def build_pending_join_dm_message(seat: TribeExternalGuildSeat) -> str:
    guild_name = seat.binding.guild.name
    group_name = seat.binding.tribe_group.name
    join_url = pending_join_oauth_url(seat)
    if not join_url:
        base = site_url()
        join_url = (
            f"{base}/redirects/external_guild_join"
            f"?group_id={seat.binding.tribe_group_id}"
        )
    return (
        f"**Welcome to {group_name}**\n"
        f"Ops run on the **{guild_name}** Discord "
        f"(separate from Minmatar Fleet).\n"
        f"Click to authorize Discord and join:\n{join_url}"
    )


def send_pending_join_dm(seat: TribeExternalGuildSeat) -> bool:
    try:
        DiscordClient().send_dm(
            str(seat.discord_user_id),
            message=build_pending_join_dm_message(seat),
        )
        return True
    except (DiscordError, requests.RequestException, RuntimeError) as exc:
        logger.warning(
            "Failed pending-join DM for seat %s (discord %s): %s",
            seat.pk,
            seat.discord_user_id,
            exc,
        )
        return False


def join_seat_with_oauth_token(
    seat: TribeExternalGuildSeat, access_token: str
) -> bool:
    return (
        apply_seat(seat, entitled=True, access_token=access_token)
        == TribeExternalGuildSeat.STATUS_PRESENT
    )


def reconcile_external_guilds() -> dict:
    stats = {
        "bindings": 0,
        "joined": 0,
        "kicked": 0,
        "alerts": 0,
        "errors": 0,
        "seats_ensured": 0,
        "nicks_updated": 0,
    }
    seed_fishermen_external_guild()
    bindings = TribeExternalGuild.objects.filter(
        is_active=True
    ).select_related("guild", "tribe_group")
    for binding in bindings:
        stats["bindings"] += 1
        try:
            result = _reconcile_binding(binding)
            for key, value in result.items():
                stats[key] = stats.get(key, 0) + value
        except Exception as exc:  # pylint: disable=broad-except
            stats["errors"] += 1
            logger.exception(
                "External guild reconcile failed for binding %s: %s",
                binding.pk,
                exc,
            )
    return stats


def _ensure_seats_for_active_members(
    binding: TribeExternalGuild, active_user_ids: set[int]
) -> dict:
    """Create seats (and pending-join DMs) for active members missing one."""
    result = {"joined": 0, "seats_ensured": 0, "nicks_updated": 0}
    if not active_user_ids:
        return result
    seated_user_ids = set(
        TribeExternalGuildSeat.objects.filter(binding=binding)
        .exclude(status=TribeExternalGuildSeat.STATUS_REMOVED)
        .exclude(user_id=None)
        .values_list("user_id", flat=True)
    )
    missing_ids = active_user_ids - seated_user_ids
    if not missing_ids:
        return result
    # Pilots with no Discord get no seat, so they mustn't use up the batch.
    batch = User.objects.filter(
        id__in=missing_ids, discord_user__isnull=False
    ).order_by("pk")[:INVITES_PER_RECONCILE]
    for user in batch:
        seat = ensure_seat(user, binding)
        if seat is None:
            continue
        before_nick = seat.discord_nickname
        status = apply_seat(seat, entitled=True, send_dm_if_pending=True)
        result["seats_ensured"] += 1
        if status == TribeExternalGuildSeat.STATUS_PRESENT:
            result["joined"] += 1
            seat.refresh_from_db()
            if seat.discord_nickname != before_nick:
                result["nicks_updated"] += 1
    return result


def _reconcile_seats(
    binding: TribeExternalGuild, active_user_ids: set[int]
) -> dict:
    """Join/nick entitled seats. Kick only seats that lost entitlement.

    Never guild-scan for unseated role holders. member_role is granted to
    entitled seats; it is not a "kick everyone else who has this role" filter.
    """
    result = {"joined": 0, "kicked": 0, "alerts": 0, "nicks_updated": 0}
    seats = list(
        TribeExternalGuildSeat.objects.filter(binding=binding).exclude(
            status=TribeExternalGuildSeat.STATUS_REMOVED
        )
    )
    for seat in seats:
        entitled = seat.user_id is not None and seat.user_id in active_user_ids
        before = seat.status
        before_nick = seat.discord_nickname
        status = apply_seat(seat, entitled=entitled)
        if entitled and status == TribeExternalGuildSeat.STATUS_PRESENT:
            if before != TribeExternalGuildSeat.STATUS_PRESENT:
                result["joined"] += 1
            seat.refresh_from_db()
            if seat.discord_nickname != before_nick:
                result["nicks_updated"] += 1
        elif (
            entitled
            and status == TribeExternalGuildSeat.STATUS_PENDING_JOIN
            and before == TribeExternalGuildSeat.STATUS_PRESENT
        ):
            send_pending_join_dm(seat)
        elif not entitled and status == TribeExternalGuildSeat.STATUS_REMOVED:
            result["kicked"] += 1
        elif status == TribeExternalGuildSeat.STATUS_CLEANUP_FAILED:
            result["alerts"] += 1
    return result


def _reconcile_binding(binding: TribeExternalGuild) -> dict:
    result = {
        "joined": 0,
        "kicked": 0,
        "alerts": 0,
        "errors": 0,
        "seats_ensured": 0,
        "nicks_updated": 0,
    }
    active_user_ids = set(
        TribeGroupMembership.objects.filter(
            tribe_group_id=binding.tribe_group_id,
            status=TribeGroupMembership.STATUS_ACTIVE,
        ).values_list("user_id", flat=True)
    )
    ensure_stats = _ensure_seats_for_active_members(binding, active_user_ids)
    for key, value in ensure_stats.items():
        result[key] = result.get(key, 0) + value
    seat_stats = _reconcile_seats(binding, active_user_ids)
    for key, value in seat_stats.items():
        result[key] += value
    return result


def _alert_cleanup_failed(seat: TribeExternalGuildSeat) -> None:
    """Open the chiefs' task, then tell them once.

    The binding's alert channel gets the post when it has one; otherwise
    (or when that post fails) the chiefs get a notification, which each
    chief can turn off on Account › Notifications.
    """
    # pylint: disable-next=import-outside-toplevel
    from taskboard.signals import queue_rule_sync

    transaction.on_commit(
        partial(queue_rule_sync, EXTERNAL_GUILD_CLEANUP_RULE)
    )

    binding = seat.binding
    if binding.alert_channel_id:
        nickname = seat.discord_nickname or "—"
        eve_name = seat.eve_name or "—"
        message = (
            f"**External Discord cleanup failed** for "
            f"**{binding.tribe_group}**\n"
            f"- Discord: `{seat.discord_username}` (`{seat.discord_user_id}`)\n"
            f"- Nickname: `{nickname}`\n"
            f"- EVE: `{eve_name}`\n"
            f"- Error: `{seat.last_error[:500]}`"
        )
        try:
            DiscordClient().create_message(
                binding.alert_channel_id, message=message
            )
            return
        except (DiscordError, requests.RequestException) as exc:
            logger.warning(
                "Failed alert channel post for seat %s: %s", seat.pk, exc
            )
    _notify_chiefs_cleanup_failed(seat)


def _notify_chiefs_cleanup_failed(seat: TribeExternalGuildSeat) -> None:
    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.chiefs import ChiefResolver

    group = seat.binding.tribe_group
    # Every timezone chief, else the tribe chief, else the executor.
    chiefs = list(ChiefResolver().for_group(group).users)
    if not chiefs:
        return
    try:
        notify_users(
            chiefs,
            TRIBE_EXTERNAL_GUILD_CLEANUP_KEY,
            {
                "group_name": group.name,
                "guild_name": seat.binding.guild.name,
                "who": seat.eve_name
                or seat.discord_username
                or str(seat.discord_user_id),
                "error": seat.last_error,
                "url": site_url("/tasks/"),
            },
        )
    except Exception:  # pylint: disable=broad-except
        # One seat's alert must not stop the reconcile of the others; the
        # chiefs' task still opens.
        logger.exception("Cleanup alert failed for seat %s", seat.pk)


def append_query(base_url: str, **params: str) -> str:
    parts = urlsplit(base_url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.update({k: v for k, v in params.items() if v is not None})
    return urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            parts.path,
            urlencode(query),
            parts.fragment,
        )
    )
