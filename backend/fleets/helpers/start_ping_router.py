"""A fleet's start ping to every channel a forwarding rule picks (#3556).

A tribe group's own channels are pinged by ``EveFleet.notify_discord``; this
adds the rules, the audience's channel among them
(``fleets.helpers.audience_rules``). No channel is pinged twice for one fleet
(``DiscordPingSent``).
"""

from __future__ import annotations

from django.db.models import Q

from campaigns.services import discord_posts
from discord.models import DiscordChannelForwardingRule, DiscordPingSent
from discord.outbox import on_commit_enqueue
from discord.forwarding.matching import CAMPAIGN_OWNERS, Event, Owner, pings
from discord.tasks import post_channel_ping
from fleets.helpers.channel_facts import (
    FOLLOWS,
    alliance_group_id,
    fleet_facts,
    rule_of,
)
from fleets.helpers.start_ping import ALLIANCE_PING_CONTENT
from tribes.helpers.fleet_post_destinations import Destination

# On a channel registered by several owners, the first of these words it
# (issue #3556, table B: highest clearance first).
PRIORITY = (
    Owner.ALLIANCE,
    Owner.CAMPAIGN_COORDINATION,
    Owner.CORPORATION,
    Owner.CAMPAIGN_ALLY,
)


def matching_rules(
    fleet, *, commander, campaign_only=False
) -> list[DiscordChannelForwardingRule]:
    """The rules the fleet's start ping goes to, one per channel. Also what
    the fleet form's preview lists."""
    rows = (
        DiscordChannelForwardingRule.objects.filter(
            event=Event.FLEET_PING,
            paused_at__isnull=True,
        )
        .select_related(
            "channel__guild",
            "corporation__alliance",
            "corporation__faction",
            "audience",
            "campaign",
            "campaign_link__campaign",
            "campaign_link__linked_by",
        )
        .prefetch_related(FOLLOWS)
    )
    # A rule that names a campaign or an audience only ever gets its fleets.
    wanted = Q(campaign__isnull=True, campaign_link__isnull=True)
    if fleet.campaign_id is not None:
        wanted |= Q(campaign_id=fleet.campaign_id)
        wanted |= Q(campaign_link__campaign_id=fleet.campaign_id)
    audience = fleet.effective_audience
    named = Q(audience__isnull=True)
    if audience is not None:
        named |= Q(audience=audience)
    rows = rows.filter(wanted, named)
    if campaign_only:
        rows = rows.filter(owner__in=CAMPAIGN_OWNERS)
    rows = sorted(rows, key=lambda row: (PRIORITY.index(row.owner), row.pk))
    if not rows:
        return []
    facts = fleet_facts(
        fleet, commander=commander, alliance_group=alliance_group_id()
    )
    found = {}
    for row in rows:
        if row.channel_id not in found and pings(rule_of(row), facts):
            found[row.channel_id] = row
    return list(found.values())


def rule_names(fleet, *, commander, already=()) -> list[str]:
    """Who else the preview says gets the ping, by server or campaign."""
    names = set()
    for row in matching_rules(fleet, commander=commander):
        if row.channel.channel_id in already:
            continue
        if row.owner == Owner.CORPORATION:
            names.add(row.corporation.name)
        elif row.owner == Owner.CAMPAIGN_COORDINATION:
            names.add(row.campaign.name)
        elif row.owner == Owner.CAMPAIGN_ALLY:
            names.add(row.campaign_link.guild_name or row.channel.guild.name)
        else:
            names.add(row.channel.guild.name)
    return sorted(names)


def route_start_ping(fleet, *, already=(), campaign_only=False) -> None:
    """``already`` are channels pinged by the caller. ``campaign_only`` is
    for a fleet that went active without a start ping ("Start now")."""
    for channel_id in already:
        _claim(fleet.id, channel_id)
    for row in matching_rules(
        fleet, commander=fleet.fleet_commander, campaign_only=campaign_only
    ):
        if not _claim(fleet.id, row.channel.channel_id):
            continue
        payload = _payload(fleet, row.owner)
        context = f"fleet {fleet.id} start ping (rule {row.id})"
        on_commit_enqueue(
            post_channel_ping, (row.id, payload, context), context
        )


def _claim(fleet_id: int, channel_id: int) -> bool:
    """Whether this is the fleet's first ping in the channel."""
    _, first = DiscordPingSent.objects.get_or_create(
        fleet_id=fleet_id, channel_id=channel_id
    )
    return first


def _payload(fleet, owner: str) -> dict:
    if owner in CAMPAIGN_OWNERS:
        return discord_posts.fleet_ping(
            fleet, relay=owner == Owner.CAMPAIGN_ALLY
        )
    ping = fleet.start_ping()
    if ping is None:
        # An allied fleet with no audience, on a rule that names its campaign.
        return discord_posts.fleet_ping(fleet, relay=False)
    if owner == Owner.CORPORATION:
        # As a followed group's post: @here and no custom emoji, since our
        # roles and emoji don't exist on a corporation's server.
        return Destination(channel_id=0, follow_id=0).apply(
            ping.payload, "start_ping"
        )
    if fleet.host_group_id:
        # The group's role is for its own channel.
        return {**ping.payload, "content": ALLIANCE_PING_CONTENT}
    return ping.payload
