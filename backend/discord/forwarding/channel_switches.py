"""Copy the ``receive_*`` switches on a Discord channel into forwarding rules.

The switches stay what people edit until the columns can go, as for the
channels in ``discord.forwarding.mirror``.
"""

from __future__ import annotations

from discord.forwarding.matching import (
    SINGLE_CHANNEL_EVENTS,
    Event,
    Owner,
)
from discord.models import DiscordChannel, DiscordChannelForwardingRule

SWITCH_EVENTS = {
    "receive_capital_pings": Event.CAPITAL_PING,
    "receive_amarr_fleet_pings": Event.AMARR_FLEET_PING,
    "receive_lp_buyback": Event.LP_BUYBACK,
    "receive_buyback": Event.BUYBACK,
    "receive_lp_conversion_alerts": Event.LP_CONVERSION_ALERT,
    "receive_recruiter_alerts": Event.RECRUITER_ALERT,
}


def sync_channel(channel: DiscordChannel) -> None:
    rules = DiscordChannelForwardingRule.objects.filter(
        channel=channel,
        owner=Owner.ALLIANCE,
        event__in=SWITCH_EVENTS.values(),
    )
    ruled = set(rules.values_list("event", flat=True))
    for switch, event in SWITCH_EVENTS.items():
        wanted = getattr(channel, switch)
        if wanted and event not in ruled:
            # Moves the rule when only one channel may have the event.
            DiscordChannelForwardingRule.register(
                channel=channel, event=event, owner=Owner.ALLIANCE
            )
        elif not wanted and event in ruled:
            rules.filter(event=event).delete()


def sync_all() -> None:
    """Catch edits that skipped the save signal: the previous release during
    a deploy or a rollback.

    Rules of switches now off go first. Then a switch gets its rule, unless
    another channel already holds the only one: two channels can share a
    switch after a queryset update(), and only a save says which was meant.
    """
    rules = DiscordChannelForwardingRule.objects.filter(owner=Owner.ALLIANCE)
    for switch, event in SWITCH_EVENTS.items():
        rules.filter(event=event, **{f"channel__{switch}": False}).delete()
        single = event in SINGLE_CHANNEL_EVENTS
        if single and rules.filter(event=event).exists():
            continue
        missing = (
            DiscordChannel.objects.filter(**{switch: True}).exclude(
                pk__in=rules.filter(event=event).values("channel_id"),
            )
            # The one in use first, as when they were copied.
            .order_by("-guild__is_active", "name", "pk")
        )
        for channel in missing[:1] if single else missing:
            DiscordChannelForwardingRule.register(
                channel=channel, event=event, owner=Owner.ALLIANCE
            )
