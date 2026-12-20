"""Copy a channel picked on another model into its forwarding rules.

Campaigns, their linked servers and fleet audiences still keep their
channels in columns, which stay what people edit until the columns can go
(docs/architecture/deploys.md: not in the release that stops reading them).
"""

from __future__ import annotations

from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
)


def mirror_channel(
    channel_id: int | None,
    events,
    *,
    guild_id: int,
    guild_name: str = "",
    **target,
) -> None:
    """Make ``target``'s rules for ``events`` go to ``channel_id``, and no
    other channel. ``target`` is everything else that identifies them."""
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
