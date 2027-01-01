"""Add the bot to a Discord server for a campaign, and pick its channels.

Managers add the bot to the server the campaign is run from ("ours").
Managers, Coordinators, IT and coordinators invited the old way link more
servers ("link") that campaign pings are forwarded to. Both go through
Discord's OAuth2 code grant, which our application requires; the callback
learns the server from the code.
"""

from __future__ import annotations

from app.links import site_url
from campaigns.models import Campaign, CampaignDiscordLink
from campaigns.services import coordination, disclosure
from discord import bot_permissions
from groups.helpers.feature_access import can_use_feature

SESSION_KEY = "campaign_discord_bot"
PURPOSES = ("ours", "link")
# What each purpose may ask for (discord.bot_permissions).
KINDS = {
    "ours": bot_permissions.CAMPAIGN_OURS,
    "link": bot_permissions.CAMPAIGN_ALLY,
}


def links_own_server(user, campaign: Campaign) -> bool:
    """Links their own server: a Coordinator or IT role holder (the
    ``discord`` area), or a coordinator invited before roles."""
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services import roles

    return roles.may_edit(user, campaign, "discord") or disclosure.invited(
        user, campaign
    )


def _may_link(user, campaign: Campaign, purpose: str) -> bool:
    manager = disclosure.is_manager(user, campaign)
    if purpose == "ours":
        # As the settings section it is on (get_coordination).
        return manager and can_use_feature(user, coordination.FEATURE)
    return manager or links_own_server(user, campaign)


def _may_edit(user, link: CampaignDiscordLink) -> bool:
    if disclosure.is_manager(user, link.campaign):
        return True
    return link.linked_by_id == user.id and links_own_server(
        user, link.campaign
    )


def _may_change(user, campaign: Campaign, purpose: str, server: str) -> bool:
    """Whether someone who passed ``_may_link`` may change the bot on this
    server: a linked one they may edit, or the one the campaign is run from.
    Never our main server."""
    if not server.isdigit() or bot_permissions.is_main_server(int(server)):
        return False
    if purpose == "ours":
        return campaign.coordination_guild_id == int(server)
    link = campaign.discord_links.filter(guild_id=int(server)).first()
    return link is not None and _may_edit(user, link)


def _snowflake(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


def _return_url(campaign: Campaign | None, user) -> str:
    if campaign is None:
        return site_url("/campaigns/")
    if user is not None and disclosure.is_manager(user, campaign):
        return site_url(
            f"/campaigns/{campaign.slug}/?section=coordination#settings"
        )
    return site_url(f"/campaigns/{campaign.slug}/#discord")


def _with_params(url: str, params: str) -> str:
    base, _, fragment = url.partition("#")
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}{params}" + (f"#{fragment}" if fragment else "")
