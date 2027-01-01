"""Coordination Discord: the server a campaign is run from (admins only).

A campaign is coordinated from our own server unless an admin links it to
another server the bot has been added to. The admin picks
the intel, timerboard, fleet schedule and fleet pings channels there
(``services.discord_posts`` says what goes in each). Only servers the bot is
in (``discord.DiscordGuild``, kept by the guild sync) can be picked.
"""

from __future__ import annotations

import logging

from django.conf import settings

from campaigns.models import Campaign
from campaigns.services.forwarding_rules import (
    SLOT_EVENTS,
    campaign_channels,
    link_channels,
)
from discord import bot_permissions
from discord.client import DiscordClient
from discord.models import DiscordGuild

logger = logging.getLogger(__name__)

FEATURE = "campaigns.coordination"
# Announcement channels take the same messages and pings as text ones.
TEXT_CHANNEL_TYPES = ("text", "announcement")
# The channels picked per server (services.forwarding_rules).
CHANNEL_SLOTS = tuple(SLOT_EVENTS)


def servers(administrator_on: set[int]) -> list[dict]:
    """Servers the bot is in, ours first."""
    rows = DiscordGuild.objects.filter(is_active=True).order_by(
        "-is_primary", "name"
    )
    return [
        {
            "id": str(row.guild_id),
            "name": row.name,
            "is_primary": row.is_primary,
            "is_administrator": row.guild_id in administrator_on,
        }
        for row in rows
    ]


def guild_id(campaign: Campaign) -> int | None:
    stored = campaign.coordination_guild_id
    return stored or (int(settings.DISCORD_GUILD_ID or 0) or None)


def is_bot_server(server_id: int) -> bool:
    return DiscordGuild.objects.filter(
        guild_id=server_id, is_active=True
    ).exists() or server_id == int(settings.DISCORD_GUILD_ID or 0)


def text_channels(server_id: int | None) -> list[dict] | None:
    """The server's text channels, or None when Discord could not say."""
    if not server_id:
        return []
    try:
        channels = DiscordClient().get_guild_channels(server_id)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("Could not list channels for server %s", server_id)
        return None
    return sorted(
        (
            {"id": str(channel["id"]), "name": channel["name"]}
            for channel in channels
            if channel.get("type") in TEXT_CHANNEL_TYPES
        ),
        key=lambda channel: channel["name"],
    )


def bot_configured() -> bool:
    return bool(
        settings.DISCORD_CLIENT_ID
        and settings.DISCORD_CAMPAIGN_BOT_REDIRECT_URL
    )


def connect_path(campaign: Campaign, purpose: str) -> str:
    """The API path that starts a bot install for this campaign; the page
    adds a one-time connect code."""
    if not bot_configured():
        return ""
    return (
        f"/api/campaigns/{campaign.slug}/discord/bot/connect?purpose={purpose}"
    )


def remember_guild(guild: dict) -> None:
    """Note a server the bot was just added to, so it can be picked before
    the next guild sync."""
    DiscordGuild.objects.update_or_create(
        guild_id=int(guild["id"]),
        defaults={"name": guild.get("name") or "", "is_active": True},
    )


def server_access(kind: str, campaign_pk: int, server_id) -> dict | None:
    """What the bot can do on a server this campaign uses, read from Discord.
    None for a server the bot isn't in."""
    guild = DiscordGuild.objects.filter(
        guild_id=server_id, is_active=True
    ).first()
    if guild is None:
        return None
    return bot_permissions.access_out(kind, campaign_pk, guild)


def link_out(
    link, with_channels: bool = True, administrator_on: set[int] | None = None
) -> dict:
    channels = text_channels(link.guild_id) if with_channels else []
    picked = link_channels(link)
    return {
        "id": link.id,
        "guild_id": str(link.guild_id),
        "guild_name": link.guild_name,
        **{
            f"{slot}_channel_id": _id(picked.get(slot))
            for slot in CHANNEL_SLOTS
        },
        "linked_by": _linker_name(link),
        "channels": channels or [],
        "channels_unavailable": channels is None,
        "is_administrator": link.guild_id in (administrator_on or ()),
        **_post_state(link),
    }


def _post_state(link) -> dict:
    rows = link.discord_forwarding_rules.all()
    posted = [row.last_posted_at for row in rows if row.last_posted_at]
    return {
        "last_posted_at": max(posted, default=None),
        "post_failed": any(row.last_error for row in rows),
    }


def _id(value) -> str | None:
    return str(value) if value else None


def _linker_name(link) -> str:
    user = link.linked_by
    if user is None:
        return ""
    # Imported here: eveonline imports campaigns models at load time.
    from eveonline.models import EvePlayer  # pylint: disable=C0415

    player = (
        EvePlayer.objects.filter(user=user)
        .select_related("primary_character")
        .first()
    )
    if player and player.primary_character:
        return player.primary_character.character_name
    return user.username


def coordination_out(campaign: Campaign, server_id: int | None = None) -> dict:
    """What the settings section shows. ``server_id`` lists another
    server's channels while an admin is choosing one."""
    selected = server_id or guild_id(campaign)
    channels = text_channels(selected)
    same_server = selected == guild_id(campaign)
    picked = campaign_channels(campaign) if same_server else {}
    administrator_on = bot_permissions.administrator_on()
    bot_servers = servers(administrator_on)
    known = {row["id"]: row["name"] for row in bot_servers}
    return {
        "guild_id": str(selected) if selected else None,
        "guild_name": known.get(str(selected), "") if selected else "",
        "is_default": not campaign.coordination_guild_id,
        **{
            f"{slot}_channel_id": _id(picked.get(slot))
            for slot in CHANNEL_SLOTS
        },
        "servers": bot_servers,
        "channels": channels or [],
        "channels_unavailable": channels is None,
        "invite_url": connect_path(campaign, "ours"),
        "link_url": connect_path(campaign, "link"),
        "links": [
            link_out(link, administrator_on=administrator_on)
            for link in campaign.discord_links.select_related(
                "linked_by"
            ).prefetch_related("discord_forwarding_rules__channel")
        ],
    }
