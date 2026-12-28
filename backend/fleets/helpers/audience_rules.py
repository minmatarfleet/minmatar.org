"""The channel an audience's fleets ping: its forwarding rule."""

from __future__ import annotations

from django.conf import settings

from discord.forwarding.channels import set_channel
from discord.forwarding.matching import Event, Owner

# Not a rule that also names a campaign: that one is for its fleets only.
_TARGET = {
    "owner": Owner.ALLIANCE,
    "campaign": None,
    "tribe_group": None,
}


def ping_channel_id(audience) -> int | None:
    """The first, when the audience has rules for several channels."""
    return (
        audience.discord_forwarding_rules.filter(
            event=Event.FLEET_PING, **_TARGET
        )
        .order_by("pk")
        .values_list("channel__channel_id", flat=True)
        .first()
    )


def set_ping_channel(audience, channel_id: int | None) -> None:
    set_channel(
        channel_id,
        (Event.FLEET_PING,),
        guild_id=settings.DISCORD_GUILD_ID,
        audience=audience,
        **_TARGET,
    )
