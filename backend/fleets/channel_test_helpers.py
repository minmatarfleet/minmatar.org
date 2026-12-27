"""The alliance #schedule channel, for tests of what it lists."""

from django.conf import settings

from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
)
from discord.forwarding.matching import Event, Owner
from fleets.helpers.channel_board import schedule_payload

ALLIANCE_SCHEDULE_CHANNEL = 12345


def register_alliance_schedule() -> DiscordChannelForwardingRule:
    guild, _ = DiscordGuild.objects.get_or_create(
        guild_id=settings.DISCORD_GUILD_ID, defaults={"name": "Alliance"}
    )
    channel, _ = DiscordChannel.objects.get_or_create(
        channel_id=ALLIANCE_SCHEDULE_CHANNEL,
        defaults={"guild": guild, "name": "schedule", "channel_type": "text"},
    )
    return DiscordChannelForwardingRule.register(
        channel=channel,
        event=Event.FLEET_SCHEDULE,
        owner=Owner.ALLIANCE,
    )


def alliance_schedule_content() -> str:
    return schedule_payload([register_alliance_schedule()])["content"]
