"""One endpoint: see the function below."""

from __future__ import annotations

import logging
from typing import Optional

from django.conf import settings
from django.contrib.auth.models import User
from requests import RequestException

from campaigns.endpoints.base import router
from campaigns.endpoints.discord_link_helpers import (
    SESSION_KEY,
    KINDS,
    _may_link,
    _return_url,
    _with_params,
)
from campaigns.models import Campaign, CampaignDiscordLink
from campaigns.services import coordination, disclosure
from discord import bot_install, bot_permissions
from discord.client import DiscordClient, DiscordError
from users.redirects import oauth_redirect

logger = logging.getLogger(__name__)


def _link(campaign: Campaign, guild: dict, user: User) -> None:
    """A manager changing what the bot may do on an ally's server doesn't
    become its owner: the link stops with the coordinator who made it."""
    link, _ = CampaignDiscordLink.objects.get_or_create(
        campaign=campaign,
        guild_id=int(guild["id"]),
        defaults={"linked_by": user},
    )
    link.guild_name = guild.get("name") or ""
    if link.linked_by is None or not disclosure.is_manager(user, campaign):
        link.linked_by = user
    link.save()


@router.get(
    "/discord/bot/callback",
    response={302: None},
    include_in_schema=False,
)
def bot_callback(
    request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    guild_id: Optional[str] = None,
):
    """Discord sends the person back after adding the bot."""
    pending = request.session.pop(SESSION_KEY, None) or {}
    request.session.modified = True
    campaign = Campaign.objects.filter(id=pending.get("campaign_id")).first()
    user = User.objects.filter(id=pending.get("user_id")).first()
    return_url = _return_url(campaign, user)

    def fail(reason: str):
        logger.info("Campaign Discord bot link failed: %s", reason)
        return oauth_redirect(
            _with_params(return_url, f"discord_bot_error={reason}")
        )

    refused = bot_install.refusal(
        pending, campaign if user else None, code, state, error, guild_id
    )
    if refused:
        return fail(refused)
    purpose = pending.get("purpose")
    if not _may_link(user, campaign, purpose):
        return fail("not_allowed")
    # Exchanging the code sets the bot's role to what the link asked for, so
    # our main server is refused before it.
    if not str(guild_id or "").isdigit():
        return fail("missing_guild")
    if bot_permissions.is_main_server(int(guild_id)):
        return fail("alliance_server")
    again = bot_install.ask_for_more(
        request,
        SESSION_KEY,
        pending,
        redirect_uri=settings.DISCORD_CAMPAIGN_BOT_REDIRECT_URL,
        guild_id=guild_id,
        kind=KINDS[purpose],
        owner_pk=campaign.pk,
    )
    if again is not None:
        return again

    try:
        guild = DiscordClient().exchange_bot_code(
            code, settings.DISCORD_CAMPAIGN_BOT_REDIRECT_URL
        )
    except (DiscordError, RequestException) as exc:
        logger.warning("Campaign Discord bot code exchange failed: %s", exc)
        return fail("exchange_failed")

    coordination.remember_guild(guild)
    added_to = int(guild["id"])
    if bot_permissions.is_main_server(added_to):
        logger.error(
            "Campaign %s added the bot to our main server; check the bot's "
            "role there",
            campaign.id,
        )
        return fail("alliance_server")
    bot_install.read_back(added_to)
    if purpose == "ours":
        campaign.coordination_guild_id = added_to
        campaign.save(update_fields=["coordination_guild_id"])
    else:
        _link(campaign, guild, user)
    logger.info(
        "Campaign %s: bot added to Discord guild %s (%s)",
        campaign.id,
        added_to,
        purpose,
    )
    return oauth_redirect(_with_params(return_url, "discord_bot=connected"))
