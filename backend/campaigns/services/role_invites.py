"""Invite links to a campaign's coordination Discord, for role holders.

A role holder who isn't on the coordination server can't get the Discord
role, so the role DM carries a join link (``roles.notify``). The bot makes
one link per server, valid for a week, and shares it until a day before it
expires. It lands in the server's system channel, else the first channel
@everyone can see, like the corporation Discord invites.
"""

from __future__ import annotations

import logging

from django.core.cache import cache
from requests.exceptions import HTTPError

from campaigns.models import Campaign

logger = logging.getLogger(__name__)

INVITE_MAX_AGE = 7 * 24 * 60 * 60
# Shared for six days, so a link in a DM has at least a day left.
CACHE_SECONDS = 6 * 24 * 60 * 60


def _cache_key(server_id: int) -> str:
    return f"campaigns:coordination-invite:{server_id}"


def _server(campaign: Campaign) -> int | None:
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services.coordination import guild_id

    return guild_id(campaign)


def is_on_server(campaign: Campaign, discord_user_id: int | None) -> bool:
    """Whether Discord has them on the coordination server. Asks Discord;
    a failed check counts as not on it, so they get the link."""
    # pylint: disable-next=import-outside-toplevel
    from discord.client import DiscordClient

    server = _server(campaign)
    if not server or not discord_user_id:
        return False
    try:
        DiscordClient(guild_id=server).get_user(discord_user_id)
    except HTTPError as error:
        response = error.response
        if response is None or response.status_code != 404:
            logger.warning(
                "Campaign %s: could not check %s is on the server",
                campaign.id,
                discord_user_id,
            )
        return False
    except Exception:  # pylint: disable=broad-except
        logger.warning(
            "Campaign %s: could not check %s is on the server",
            campaign.id,
            discord_user_id,
        )
        return False
    return True


def join_url(campaign: Campaign) -> str | None:
    """A link to join the coordination server, or None when the bot
    could not make one there."""
    # pylint: disable=import-outside-toplevel
    from discord import bot_permissions
    from discord.client import DiscordClient
    from discord.models import DiscordGuild
    from eveonline.helpers.corporations.discord_bot import landing_channels

    server = _server(campaign)
    if not server:
        return None
    guild = DiscordGuild.objects.filter(guild_id=server).first()
    if guild and bot_permissions.lacks(guild, bot_permissions.INVITE):
        # Turned off for the server: nobody is invited.
        return None
    cached = cache.get(_cache_key(server))
    if cached:
        return cached
    client = DiscordClient(guild_id=server)
    try:
        preferred = client.get_guild().get("system_channel_id")
        channels = landing_channels(
            client.get_guild_channels_raw(server),
            server,
            int(preferred) if preferred else None,
        )
    except Exception:  # pylint: disable=broad-except
        logger.warning("Campaign %s: could not list channels", campaign.id)
        return None
    for channel in channels:
        try:
            invite = client.create_channel_invite(
                channel["id"], INVITE_MAX_AGE
            )
        except HTTPError:
            # No invite permission in this channel: try the next one.
            continue
        except Exception:  # pylint: disable=broad-except
            logger.warning(
                "Campaign %s: invite on server %s failed",
                campaign.id,
                server,
                exc_info=True,
            )
            return None
        url = f"https://discord.gg/{invite['code']}"
        cache.set(_cache_key(server), url, CACHE_SECONDS)
        return url
    logger.warning(
        "Campaign %s: the bot could not make an invite on server %s",
        campaign.id,
        server,
    )
    return None
