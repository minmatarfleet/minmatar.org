"""What channel matching needs to know about a fleet and a rule,
read at the time of sending (issue #3556, discord.forwarding.matching).
"""

from __future__ import annotations

from campaigns.services import disclosure
from campaigns.services.discord_link_access import link_is_active
from discord.forwarding.matching import FleetFacts, Owner, Rule
from fleets.helpers.ally_fleets import on_schedule_without_audience
from eveonline.models import EveCorporation
from groups.models import AffiliationType
from universe.access import ALLIANCE_AFFILIATION


def alliance_group_id() -> int | None:
    return (
        AffiliationType.objects.filter(name=ALLIANCE_AFFILIATION)
        .values_list("group_id", flat=True)
        .first()
    )


def fleet_facts(fleet, *, commander, alliance_group) -> FleetFacts:
    """``commander`` (the FC's main) and ``alliance_group`` are passed in so
    a list reads each once. Prefetch the audience's groups."""
    audience = fleet.effective_audience
    campaign = fleet.campaign
    return FleetFacts(
        start_time=fleet.start_time,
        status=fleet.status,
        kind=fleet.type,
        invite_only=fleet.invite_only,
        audience_id=audience.id if audience else None,
        audience_on_schedule=bool(audience and audience.add_to_schedule),
        listed_without_audience=audience is None
        and on_schedule_without_audience(fleet),
        audience_open_to_alliance=_open_to_alliance(audience, alliance_group),
        host_group_id=fleet.host_group_id,
        open_to_alliance=fleet.open_to_alliance,
        on_schedule=fleet.on_schedule,
        campaign_id=fleet.campaign_id,
        campaign_status=campaign.status if campaign else "",
        coordinator_may_fleets=bool(campaign)
        and disclosure.coordinator_may(campaign, "fleets"),
        fc_corporation_id=commander.corporation_id if commander else None,
    )


def _open_to_alliance(audience, alliance_group: int | None) -> bool:
    """No audience groups means everyone; otherwise the Alliance affiliation
    must be one of them."""
    if audience is None:
        return False
    group_ids = {group.id for group in audience.groups.all()}
    return not group_ids or alliance_group in group_ids


# Prefetch for querysets whose rows go through ``rule_of``.
FOLLOWS = "corporation__group_follows"


def bot_in_channel(row) -> bool:
    """A corporation's channel counts while its bot is set up on that
    server, as for the groups it follows."""
    corporation = row.corporation
    return (
        corporation.discord_bot_status == EveCorporation.DISCORD_BOT_OK
        and row.channel.guild_id == corporation.discord_guild_id
    )


def rule_of(row) -> Rule:
    filters = {
        "audience_id": row.audience_id,
        "tribe_group_id": row.tribe_group_id,
        "own_fleets_only": row.own_fleets_only,
    }
    owner = row.owner
    if owner == Owner.CORPORATION:
        corporation = row.corporation
        # Callers prefetch these (FOLLOWS) to stay flat over many rows.
        follows = corporation.group_follows.all()
        return Rule(
            owner=owner,
            corporation_id=corporation.corporation_id,
            active=bot_in_channel(row),
            campaign_id=row.campaign_id,
            in_alliance=corporation.type == "alliance",
            followed_group_ids=frozenset(
                f.tribe_group_id for f in follows if f.is_forwarding()
            ),
            **filters,
        )
    if owner == Owner.CAMPAIGN_ALLY:
        link = row.campaign_link
        return Rule(
            owner=owner,
            campaign_id=link.campaign_id,
            active=link_is_active(link),
            **filters,
        )
    return Rule(owner=owner, campaign_id=row.campaign_id, **filters)
