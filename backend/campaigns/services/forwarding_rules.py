"""The channels picked for a campaign, on the server it is run from and on
each linked server. They are forwarding rules (``discord.forwarding``)."""

from __future__ import annotations

from django.conf import settings

from discord.forwarding.channels import set_channel
from discord.forwarding.matching import Event, Owner

# What can be picked, and the events each channel gets.
SLOT_EVENTS = {
    "timers": (Event.TIMERBOARD,),
    "schedule": (Event.FLEET_SCHEDULE,),
    "fleets": (Event.FLEET_PING,),
    "intel": (Event.STRUCTURE_INTEL, Event.TIMER_INTEL),
}


def campaign_channels(campaign) -> dict[str, int]:
    """slot -> channel id, on the server the campaign is run from."""
    # The owner too: another owner's rule can name a campaign as a filter.
    return _slots(
        campaign.discord_forwarding_rules.filter(
            owner=Owner.CAMPAIGN_COORDINATION
        ).select_related("channel")
    )


def link_channels(link) -> dict[str, int]:
    """slot -> channel id on a linked server. Lists prefetch
    ``discord_forwarding_rules__channel``."""
    return _slots(link.discord_forwarding_rules.all())


def _slots(rules) -> dict[str, int]:
    by_event = {rule.event: rule.channel.channel_id for rule in rules}
    return {
        slot: by_event[events[0]]
        for slot, events in SLOT_EVENTS.items()
        if events[0] in by_event
    }


def set_campaign_channels(campaign, channel_ids: dict, user=None) -> None:
    """Pick a channel for each slot named; None clears it."""
    for slot, channel_id in channel_ids.items():
        set_channel(
            channel_id,
            SLOT_EVENTS[slot],
            # No server on record means our own.
            guild_id=campaign.coordination_guild_id
            or settings.DISCORD_GUILD_ID,
            registered_by=user,
            owner=Owner.CAMPAIGN_COORDINATION,
            campaign=campaign,
        )


def set_link_channels(link, channel_ids: dict, user=None) -> None:
    for slot, channel_id in channel_ids.items():
        set_channel(
            channel_id,
            SLOT_EVENTS[slot],
            guild_id=link.guild_id,
            guild_name=link.guild_name,
            registered_by=user,
            owner=Owner.CAMPAIGN_ALLY,
            campaign_link=link,
        )
