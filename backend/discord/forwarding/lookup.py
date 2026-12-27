"""Where an alliance event that needs no matching is posted."""

from __future__ import annotations

from discord.forwarding.matching import Owner
from discord.models import DiscordChannelForwardingRule


def _rows(event: str):
    return (
        DiscordChannelForwardingRule.objects.filter(
            event=event,
            owner=Owner.ALLIANCE,
            paused_at__isnull=True,
            channel__guild__is_active=True,
        )
        .order_by("pk")
        .values_list("channel__channel_id", "channel__guild__guild_id")
    )


def channel_for(event: str) -> tuple[int, int] | None:
    """(channel_id, guild_id) of the one channel that gets the event."""
    return _rows(event).first()


def channel_ids_for(event: str) -> list[int]:
    """Every channel that gets the event."""
    return [channel_id for channel_id, _ in _rows(event)]
