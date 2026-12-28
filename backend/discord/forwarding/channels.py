"""The channel picked for something: a campaign's schedule, an audience's
pings. The pick is its forwarding rules, stored nowhere else."""

from __future__ import annotations

from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
)


def set_channel(
    channel_id: int | None,
    events,
    *,
    guild_id: int,
    guild_name: str = "",
    registered_by=None,
    **target,
) -> None:
    """Make ``target``'s rules for ``events`` go to ``channel_id``, and no
    other channel. ``target`` is everything else that identifies them. A
    rule already on that channel is left as it is."""
    for event in events:
        existing = DiscordChannelForwardingRule.objects.filter(
            event=event, **target
        )
        if not channel_id:
            existing.delete()
            continue
        existing.exclude(channel__channel_id=channel_id).delete()
        if existing.exists():
            continue
        DiscordChannelForwardingRule.register(
            channel=_channel(channel_id, guild_id, guild_name),
            event=event,
            registered_by=registered_by,
            **target,
        )


def _channel(channel_id: int, guild_id: int, guild_name: str):
    channel = DiscordChannel.objects.filter(channel_id=channel_id).first()
    if channel is not None:
        return channel
    guild, _ = DiscordGuild.objects.get_or_create(
        guild_id=guild_id, defaults={"name": guild_name or str(guild_id)}
    )
    channel, _ = DiscordChannel.objects.get_or_create(
        channel_id=channel_id,
        defaults={"guild": guild, "name": "", "channel_type": "text"},
    )
    return channel
