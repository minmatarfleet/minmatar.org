"""Keep forwarding rules matching the campaign's picked channels
(``discord.forwarding.mirror``)."""

from __future__ import annotations

from django.conf import settings
from django.db.models import Exists, OuterRef, Q

from campaigns.models import Campaign, CampaignDiscordLink, CampaignStatus
from discord.forwarding.matching import Event, Owner
from discord.forwarding.mirror import mirror_channel
from discord.models import DiscordChannelForwardingRule

# A campaign's channel columns, and the events each one gets.
SLOT_EVENTS = {
    "timers": (Event.TIMERBOARD,),
    "schedule": (Event.FLEET_SCHEDULE,),
    "fleets": (Event.FLEET_PING,),
    "intel": (Event.STRUCTURE_INTEL, Event.TIMER_INTEL),
}


# The columns each sync reads.
CAMPAIGN_FIELDS = frozenset(
    {"coordination_guild_id"}
    | {f"coordination_{slot}_channel_id" for slot in SLOT_EVENTS}
)
LINK_FIELDS = frozenset(
    {"guild_id", "guild_name"} | {f"{slot}_channel_id" for slot in SLOT_EVENTS}
)


def saves_channels(update_fields, fields: frozenset) -> bool:
    """Whether a save wrote any of them; a full save writes them all."""
    return update_fields is None or bool(fields & set(update_fields))


# Planning and running, not finished: the campaign statuses the bot posts
# for (discord_posts.POSTING_STATUSES).
CATCH_UP_STATUSES = (
    CampaignStatus.DRAFT,
    CampaignStatus.SCHEDULED,
    CampaignStatus.ACTIVE,
    CampaignStatus.PAUSED,
)


def sync_all() -> None:
    """Catch edits that skipped the save signal: the previous release during
    a deploy or a rollback. Most campaigns have no channel and no rule, and
    a finished one posts nothing, so neither is read."""
    for campaign in _with_channels(
        Campaign, "coordination_{}_channel_id", "campaign"
    ).filter(status__in=CATCH_UP_STATUSES):
        sync_campaign(campaign)
    for link in _with_channels(
        CampaignDiscordLink, "{}_channel_id", "campaign_link"
    ).filter(campaign__status__in=CATCH_UP_STATUSES):
        sync_link(link)


def _with_channels(model, column: str, target: str):
    picked = Q()
    for slot in SLOT_EVENTS:
        picked |= Q(**{f"{column.format(slot)}__isnull": False})
    ruled = DiscordChannelForwardingRule.objects.filter(
        **{target: OuterRef("pk")}
    )
    return model.objects.filter(picked | Exists(ruled))


def sync_campaign(campaign) -> None:
    for slot, events in SLOT_EVENTS.items():
        mirror_channel(
            getattr(campaign, f"coordination_{slot}_channel_id"),
            events,
            # No server on record means our own.
            guild_id=campaign.coordination_guild_id
            or settings.DISCORD_GUILD_ID,
            owner=Owner.CAMPAIGN_COORDINATION,
            campaign=campaign,
        )


def sync_link(link) -> None:
    for slot, events in SLOT_EVENTS.items():
        mirror_channel(
            getattr(link, f"{slot}_channel_id"),
            events,
            guild_id=link.guild_id,
            guild_name=link.guild_name,
            owner=Owner.CAMPAIGN_ALLY,
            campaign_link=link,
        )
