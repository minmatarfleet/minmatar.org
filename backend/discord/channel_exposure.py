"""Who can read a corporation's channels that receive alliance fleets
(issue #3556, section 6).

Part of the hourly member pass. Nobody is removed: superusers are told, and
a corporation may have posting paused while anyone is flagged.
"""

from __future__ import annotations

import logging

from django.contrib.auth.models import User
from django.utils import timezone

from discord.client import DiscordClient
from discord.guild_access import read_server
from discord.models import (
    DiscordChannelExposure,
    DiscordChannelForwardingRule,
    DiscordGuild,
    DiscordUser,
)
from discord.permissions import VIEW_CHANNEL, channel_permissions
from discord.forwarding.matching import Event, Owner
from notifications.service import notify_users
from notifications.types.discord import CHANNEL_EXPOSURE_KEY
from universe.access import ALLIANCE_AFFILIATION

logger = logging.getLogger(__name__)

PAUSED_REASON = "exposed"


def _alliance_rules(**filters) -> list:
    """Corporation rules that receive alliance fleets now."""
    rows = DiscordChannelForwardingRule.objects.filter(
        owner=Owner.CORPORATION,
        event__in=(Event.FLEET_SCHEDULE, Event.FLEET_PING),
        **filters,
    ).select_related("channel", "corporation__alliance")
    return [row for row in rows if row.corporation.type == "alliance"]


def check_channel_exposure() -> None:
    """Every server with such a rule, or with a row still open."""
    checked = {row.channel.guild_id for row in _alliance_rules()}
    checked |= set(
        DiscordChannelForwardingRule.objects.filter(
            paused_reason=PAUSED_REASON
        ).values_list("channel__guild_id", flat=True)
    )
    checked |= set(
        DiscordChannelExposure.objects.filter(
            resolved_at__isnull=True
        ).values_list("guild_id", flat=True)
    )
    for guild in DiscordGuild.objects.filter(pk__in=checked, is_active=True):
        try:
            check_guild(guild)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception(
                "Exposure check for guild %s failed", guild.guild_id
            )


def check_guild(guild: DiscordGuild) -> None:
    rows = _alliance_rules(channel__guild=guild)
    channel_ids = {row.channel.channel_id for row in rows}
    _release_others(guild, rows)
    # A channel no longer registered has nothing left to expose.
    DiscordChannelExposure.objects.filter(
        guild=guild, resolved_at__isnull=True
    ).exclude(channel_id__in=channel_ids).update(resolved_at=timezone.now())
    if not rows:
        return
    client = DiscordClient.for_guild(guild.guild_id)
    server = read_server(guild, client, lambda lost: None, "exposure check")
    channels = None
    if server is not None:
        try:
            channels = {
                int(c["id"]): c
                for c in client.get_guild_channels_raw(guild.guild_id)
            }
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning(
                "Could not read the channels of guild %s",
                guild.guild_id,
                exc_info=True,
            )
    if channels is None:
        # Nothing is flagged, resolved or paused on a failed read.
        _checked(guild, failed=True)
        return
    _checked(guild, failed=False)
    _, roles, owner_id, members = server
    for channel_id in channel_ids:
        channel = channels.get(channel_id)
        if channel is None:
            continue
        viewers = _viewers(guild, channel, roles, owner_id, members)
        _record(guild, channel_id, channel.get("name", ""), viewers)
        # A director may have changed the setting during the slow read.
        guild.refresh_from_db(fields=["pause_exposed_channels"])
        _set_pause(
            guild, [r for r in rows if r.channel.channel_id == channel_id]
        )


def _checked(guild: DiscordGuild, *, failed: bool) -> None:
    """Kept on the server: a rule's last_error belongs to posting,
    which clears it."""
    fields = {"exposure_check_failed": failed}
    if not failed:
        fields["exposure_checked_at"] = timezone.now()
    DiscordGuild.objects.filter(pk=guild.pk).update(**fields)


def apply_pause(guild: DiscordGuild) -> None:
    """Pause or resume from the open rows, without reading Discord: for when
    the corporation changes the setting."""
    rows = _alliance_rules(channel__guild=guild)
    _release_others(guild, rows)
    for channel_id in {row.channel.channel_id for row in rows}:
        _set_pause(
            guild, [r for r in rows if r.channel.channel_id == channel_id]
        )


def _viewers(guild, channel, roles, owner_id, members) -> dict[int, tuple]:
    """discord id -> (username, reason) for people who can view the channel
    and aren't linked alliance members."""
    seeing = {}
    for member in members:
        user = member.get("user") or {}
        if user.get("bot"):
            continue
        discord_id = int(user["id"])
        perms = channel_permissions(
            guild_id=guild.guild_id,
            user_id=discord_id,
            roles=roles,
            member_role_ids=member.get("roles") or [],
            overwrites=channel.get("permission_overwrites") or [],
        )
        if discord_id == owner_id or perms & VIEW_CHANNEL:
            seeing[discord_id] = user.get("username", "")
    linked = dict(
        DiscordUser.objects.filter(id__in=seeing).values_list("id", "user_id")
    )
    in_alliance = set(
        User.objects.filter(
            id__in=linked.values(),
            groups__affiliationtype__name=ALLIANCE_AFFILIATION,
        ).values_list("id", flat=True)
    )
    return {
        discord_id: (
            username,
            "not_alliance" if discord_id in linked else "not_linked",
        )
        for discord_id, username in seeing.items()
        if linked.get(discord_id) not in in_alliance
    }


def _record(guild, channel_id: int, channel_name: str, viewers: dict) -> None:
    """Open, reopen and resolve the channel's rows; report what changed."""
    now = timezone.now()
    known = {
        row.discord_id: row
        for row in DiscordChannelExposure.objects.filter(channel_id=channel_id)
    }
    new, resolved = [], []
    created, changed = [], []
    for discord_id, (username, reason) in sorted(viewers.items()):
        row = known.get(discord_id)
        if row is None:
            new.append({"username": username, "reason": reason})
            created.append(
                DiscordChannelExposure(
                    guild=guild,
                    channel_id=channel_id,
                    discord_id=discord_id,
                    username=username,
                    reason=reason,
                )
            )
            continue
        if row.resolved_at is not None:
            new.append({"username": username, "reason": reason})
        if (row.username, row.reason, row.resolved_at) != (
            username,
            reason,
            None,
        ):
            row.username, row.reason, row.resolved_at = username, reason, None
            changed.append(row)
    # One write each, not one per viewer: a channel everyone can read
    # may have hundreds of them, every hour.
    DiscordChannelExposure.objects.bulk_create(created)
    DiscordChannelExposure.objects.bulk_update(
        changed, ["username", "reason", "resolved_at"]
    )
    gone = [
        row
        for discord_id, row in sorted(known.items())
        if row.resolved_at is None and discord_id not in viewers
    ]
    for row in gone:
        row.resolved_at = now
        resolved.append({"username": row.username, "reason": row.reason})
    DiscordChannelExposure.objects.bulk_update(gone, ["resolved_at"])
    if not new and not resolved:
        return
    notify_users(
        User.objects.filter(is_superuser=True),
        CHANNEL_EXPOSURE_KEY,
        {
            "server": guild.name,
            "channel": channel_name,
            "people": new,
            "resolved": resolved,
        },
        idempotency_key=(
            f"channel-exposure:{channel_id}:{int(now.timestamp())}"
        ),
    )


def _release_others(guild, rows) -> None:
    """A rule that no longer gets alliance fleets (its corporation
    left the alliance) has nothing left to pause."""
    for row in DiscordChannelForwardingRule.objects.filter(
        channel__guild=guild, paused_reason=PAUSED_REASON
    ).exclude(pk__in=[row.pk for row in rows]):
        row.paused_at = None
        row.paused_reason = ""
        row.save()


def _set_pause(guild, rows) -> None:
    """Posting stops while anyone is flagged, where the corporation asked."""
    exposed = guild.pause_exposed_channels and (
        DiscordChannelExposure.objects.filter(
            channel_id=rows[0].channel.channel_id, resolved_at__isnull=True
        ).exists()
    )
    for row in rows:
        if exposed and row.paused_at is None:
            row.paused_at = timezone.now()
            row.paused_reason = PAUSED_REASON
        elif not exposed and row.paused_reason == PAUSED_REASON:
            row.paused_at = None
            row.paused_reason = ""
        else:
            continue
        # save(), so the boards refresh: the schedule message goes while
        # paused, and comes back when posting resumes.
        row.save()
