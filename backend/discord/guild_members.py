"""Who is on a corporation's Discord server, read by Celery (#3639).

The Settings tab lists corporation members who aren't on the corporation's
server, so a CEO can have the bot invite them. Page views never call
Discord: ``snapshot_corporation_guild_members`` reads each connected
corporation server on a schedule (and on a CEO's Refresh) and stores the
member ids in ``DiscordGuildMember``, replaced whole.

A failed or empty read marks the list unusable instead of storing it: an
empty or cut-short list must never read as "everyone is missing".
"""

import logging
from datetime import timedelta

import requests
from django.utils import timezone
from ratelimit import RateLimitException

from discord.client import DiscordClient
from discord.models import DiscordGuild, DiscordGuildMember
from eveonline.helpers.db_sync import replace_with_bulk_create

logger = logging.getLogger(__name__)

# Older than this, the list is not used to send invites or say who joined.
USABLE_FOR = timedelta(hours=2)


def save_member_snapshot(guild: DiscordGuild, members: list) -> bool:
    """Store who is on the server. Returns False, and marks the list
    unusable, for an empty read: a server always has its bot."""
    ids = set()
    for member in members or []:
        user = member.get("user") or {}
        if user.get("id"):
            ids.add(int(user["id"]))
    now = timezone.now()
    if not ids:
        mark_unreadable(guild)
        return False
    replace_with_bulk_create(
        delete_queryset=DiscordGuildMember.objects.filter(guild=guild),
        instances=[
            DiscordGuildMember(guild=guild, discord_id=discord_id)
            for discord_id in sorted(ids)
        ],
    )
    guild.member_list_read_at = now
    guild.member_list_ok = True
    guild.save(
        update_fields=["member_list_read_at", "member_list_ok", "updated_at"]
    )
    return True


def mark_unreadable(guild: DiscordGuild) -> None:
    guild.member_list_read_at = timezone.now()
    guild.member_list_ok = False
    guild.save(
        update_fields=["member_list_read_at", "member_list_ok", "updated_at"]
    )


def read_guild_members(guild: DiscordGuild) -> bool:
    """Read one server's members from Discord and store them."""
    client = DiscordClient.for_guild(guild.guild_id)
    try:
        members = client.get_members()
    except (requests.RequestException, RateLimitException) as error:
        logger.warning(
            "Discord member list for guild %s failed: %s",
            guild.guild_id,
            error,
        )
        mark_unreadable(guild)
        return False
    except Exception:  # pylint: disable=broad-exception-caught
        # Anything else (a bad page, a bug): the old list must not stay in
        # use, and the other servers still get read.
        logger.exception(
            "Discord member list for guild %s failed", guild.guild_id
        )
        mark_unreadable(guild)
        return False
    return save_member_snapshot(guild, members)


def corporation_guilds():
    """Active servers a corporation has connected the bot to."""
    return DiscordGuild.objects.filter(
        is_active=True,
        corporations__discord_bot_status__gt="",
    ).distinct()


def snapshot_corporation_guild_members(guild_pk: int | None = None) -> int:
    """Read every connected corporation server, or one. Returns how many
    lists were stored."""
    guilds = corporation_guilds()
    if guild_pk is not None:
        guilds = guilds.filter(pk=guild_pk)
    stored = 0
    for guild in guilds:
        if read_guild_members(guild):
            stored += 1
    return stored


def usable_member_ids(guild: DiscordGuild | None) -> set[int] | None:
    """The Discord ids on the server, or None when the list can't be
    trusted (never read, failed, or older than USABLE_FOR)."""
    if guild is None or not guild.member_list_ok:
        return None
    read_at = guild.member_list_read_at
    if read_at is None or timezone.now() - read_at > USABLE_FOR:
        return None
    return set(
        DiscordGuildMember.objects.filter(guild=guild).values_list(
            "discord_id", flat=True
        )
    )
