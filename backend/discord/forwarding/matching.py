"""What a forwarding rule may be, and which fleets it gets (issue #3556,
tables A-D).

The owner of a rule sets the ceiling, and its filters only narrow it. Both
are worked out from facts gathered at send time, so a corporation
that leaves the alliance or a campaign that closes needs no settings change.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from django.db import models


class Owner(models.TextChoices):
    ALLIANCE = "alliance", "Alliance"
    CORPORATION = "corporation", "Corporation"
    CAMPAIGN_COORDINATION = "campaign_coordination", "Campaign coordination"
    CAMPAIGN_ALLY = "campaign_ally", "Campaign ally"


class Event(models.TextChoices):
    FLEET_SCHEDULE = "fleet_schedule", "Fleet schedule"
    FLEET_PING = "fleet_ping", "Fleet ping"
    TIMERBOARD = "timerboard", "Timerboard"
    STRUCTURE_INTEL = "structure_intel", "Structure intel"
    TIMER_INTEL = "timer_intel", "Timer intel"
    CAPITAL_PING = "capital_ping", "Capital ping"
    AMARR_FLEET_PING = "amarr_fleet_ping", "Amarr fleet ping"
    LP_BUYBACK = "lp_buyback", "LP buyback orders"
    BUYBACK = "buyback", "Buyback orders"
    LP_CONVERSION_ALERT = "lp_conversion_alert", "LP conversion alert"
    RECRUITER_ALERT = "recruiter_alert", "Recruiter alert"
    SHIP_HAUL_REQUEST = "ship_haul_request", "Ship haul request"


FLEET_EVENTS = frozenset({Event.FLEET_SCHEDULE, Event.FLEET_PING})
CAMPAIGN_OWNERS = frozenset({Owner.CAMPAIGN_COORDINATION, Owner.CAMPAIGN_ALLY})
# One channel for the whole site: order threads live in one forum, and an
# alert meant for a few people must not reach a second channel.
SINGLE_CHANNEL_EVENTS = frozenset(
    {
        Event.LP_BUYBACK,
        Event.BUYBACK,
        Event.LP_CONVERSION_ALERT,
        Event.RECRUITER_ALERT,
        Event.SHIP_HAUL_REQUEST,
    }
)
# The alliance's own posts: no other owner, nothing to narrow them by.
ALLIANCE_EVENTS = SINGLE_CHANNEL_EVENTS | {
    Event.CAPITAL_PING,
    Event.AMARR_FLEET_PING,
}
# The Discord channel types an alliance post can go to: order threads need a
# forum.
EVENT_CHANNEL_TYPES = {
    Event.CAPITAL_PING: ("text", "forum"),
    Event.AMARR_FLEET_PING: ("text", "forum"),
    Event.LP_BUYBACK: ("forum",),
    Event.BUYBACK: ("forum",),
    Event.LP_CONVERSION_ALERT: ("text",),
    Event.RECRUITER_ALERT: ("text",),
    Event.SHIP_HAUL_REQUEST: ("text",),
}
# Who may own a rule for each event.
EVENT_OWNERS = {
    Event.FLEET_SCHEDULE: frozenset(Owner),
    Event.FLEET_PING: frozenset(Owner),
    Event.TIMERBOARD: CAMPAIGN_OWNERS | {Owner.ALLIANCE},
    Event.STRUCTURE_INTEL: CAMPAIGN_OWNERS,
    Event.TIMER_INTEL: CAMPAIGN_OWNERS,
    **{event: frozenset({Owner.ALLIANCE}) for event in ALLIANCE_EVENTS},
}

# Campaign statuses. An ally server hears about a running campaign only;
# the coordination server also while it is being planned.
RUNNING = ("scheduled", "active", "paused")
PLANNING_OR_RUNNING = ("draft", *RUNNING)
# Formed on the spot or always up: never on a schedule. They do ping when
# they start.
UNLISTED_KINDS = ("standing", "gang")
OVER = ("cancelled", "complete")


@dataclass(frozen=True)
class FleetFacts:
    """What matching needs to know about a fleet, gathered by ``fleets``."""

    start_time: datetime
    status: str
    kind: str = "strategic"
    invite_only: bool = False
    # The effective audience (an allied fleet takes its campaign's).
    audience_id: int | None = None
    audience_on_schedule: bool = False
    # Every alliance pilot may see the audience's fleets (it isn't limited
    # to narrower groups).
    audience_open_to_alliance: bool = False
    # fleets.helpers.ally_fleets.on_schedule_without_audience.
    listed_without_audience: bool = False
    host_group_id: int | None = None
    open_to_alliance: bool = False
    on_schedule: bool = False
    campaign_id: int | None = None
    campaign_status: str = ""
    # campaigns.services.disclosure.coordinator_may(campaign, "fleets").
    coordinator_may_fleets: bool = False
    fc_corporation_id: int | None = None


@dataclass(frozen=True)
class Rule:
    """A forwarding rule's owner and filters, as they are now."""

    owner: str
    corporation_id: int | None = None
    in_alliance: bool = False
    followed_group_ids: frozenset[int] = frozenset()
    # The campaign that owns a coordination or ally rule; on any other rule
    # a filter, which gives it none of that campaign's access.
    campaign_id: int | None = None
    audience_id: int | None = None
    tribe_group_id: int | None = None
    own_fleets_only: bool = False
    # False when whoever linked an ally server may no longer do so.
    active: bool = True


def lists(rule: Rule, fleet: FleetFacts, now: datetime) -> bool:
    """Whether the fleet has a line on the channel's schedule message."""
    if fleet.kind in UNLISTED_KINDS:
        return False
    if fleet.status != "active" and fleet.start_time < now:
        return False
    if not _may_post(rule, fleet):
        return False
    if rule.owner in CAMPAIGN_OWNERS:
        return _in_campaign(rule, fleet)
    if fleet.host_group_id is not None:
        if not (fleet.open_to_alliance and fleet.on_schedule):
            return False
        return _alliance_clearance(rule) or _follows(rule, fleet)
    if not _alliance_clearance(rule):
        return False
    if _hidden_from_alliance(rule, fleet):
        return False
    if fleet.audience_id is not None:
        # A corporation's server must not show a narrower group's fleet.
        if (
            rule.owner == Owner.CORPORATION
            and not fleet.audience_open_to_alliance
        ):
            return False
        return fleet.audience_on_schedule
    return fleet.listed_without_audience


def pings(rule: Rule, fleet: FleetFacts) -> bool:
    """Whether the channel gets the fleet's start ping."""
    if not _may_post(rule, fleet):
        return False
    if rule.owner in CAMPAIGN_OWNERS:
        return _in_campaign(rule, fleet)
    if fleet.host_group_id is not None:
        # _may_post has checked that it is open to the alliance and in the
        # campaign the rule names.
        return _follows(rule, fleet) or (
            rule.owner == Owner.ALLIANCE and rule.campaign_id is not None
        )
    if rule.owner == Owner.ALLIANCE:
        return _alliance_pings(rule, fleet)
    return _alliance_clearance(rule) and fleet.audience_open_to_alliance


def _alliance_pings(rule: Rule, fleet: FleetFacts) -> bool:
    """Only for the audience or campaign the rule names: a fleet must not
    ping a channel nobody chose for it."""
    if rule.audience_id is None and rule.campaign_id is None:
        return False
    return not _hidden_from_alliance(rule, fleet)


def _hidden_from_alliance(rule: Rule, fleet: FleetFacts) -> bool:
    """The whole alliance may read a channel chosen for a campaign, so a
    narrower audience's fleet stays out unless the rule names it."""
    return (
        rule.owner == Owner.ALLIANCE
        and rule.campaign_id is not None
        and rule.audience_id is None
        and not fleet.audience_open_to_alliance
        and not fleet.listed_without_audience
    )


def _may_post(rule: Rule, fleet: FleetFacts) -> bool:
    """What every owner shares, then the rule's filters: all must match."""
    if not rule.active:
        return False
    if fleet.invite_only:
        return False
    if fleet.status in OVER:
        return False
    if fleet.host_group_id is not None and not fleet.open_to_alliance:
        return False
    if rule.campaign_id not in (None, fleet.campaign_id):
        return False
    # A campaign that isn't running is no campaign to a rule filtered to it.
    # Its own rules decide for themselves (_in_campaign).
    if (
        rule.campaign_id is not None
        and rule.owner not in CAMPAIGN_OWNERS
        and fleet.campaign_status not in RUNNING
    ):
        return False
    if rule.audience_id not in (None, fleet.audience_id):
        return False
    if rule.tribe_group_id not in (None, fleet.host_group_id):
        return False
    if rule.own_fleets_only:
        return (
            rule.corporation_id is not None
            and fleet.fc_corporation_id == rule.corporation_id
        )
    return True


def _in_campaign(rule: Rule, fleet: FleetFacts) -> bool:
    if rule.campaign_id is None or fleet.campaign_id != rule.campaign_id:
        return False
    if rule.owner == Owner.CAMPAIGN_COORDINATION:
        return fleet.campaign_status in PLANNING_OR_RUNNING
    return fleet.campaign_status in RUNNING and fleet.coordinator_may_fleets


def _alliance_clearance(rule: Rule) -> bool:
    if rule.owner == Owner.ALLIANCE:
        return True
    return rule.owner == Owner.CORPORATION and rule.in_alliance


def _follows(rule: Rule, fleet: FleetFacts) -> bool:
    return (
        rule.owner == Owner.CORPORATION
        and fleet.host_group_id in rule.followed_group_ids
    )


def rule_problem(
    *,
    event: str,
    owner: str,
    corporation_id: int | None = None,
    campaign_id: int | None = None,
    campaign_link_id: int | None = None,
    audience_id: int | None = None,
    tribe_group_id: int | None = None,
    own_fleets_only: bool = False,
) -> str | None:
    """Why a rule can't be saved, or None."""
    if event not in EVENT_OWNERS:
        return "Unknown event."
    if owner not in EVENT_OWNERS[event]:
        return "This owner can't have a rule for this event."
    problem = _target_problem(
        owner, corporation_id, campaign_id, campaign_link_id
    )
    if problem:
        return problem
    if event in ALLIANCE_EVENTS and campaign_id is not None:
        return "This event can't be limited to a campaign."
    if own_fleets_only and owner != Owner.CORPORATION:
        return "Only a corporation's rule can be limited to its own fleets."
    if audience_id is not None and (
        owner != Owner.ALLIANCE or event not in FLEET_EVENTS
    ):
        return "Only an alliance fleet rule can name an audience."
    if tribe_group_id is not None and (
        owner in CAMPAIGN_OWNERS or event not in FLEET_EVENTS
    ):
        return (
            "Only an alliance or corporation fleet rule can name a tribe "
            "group."
        )
    if (
        owner == Owner.ALLIANCE
        and event == Event.FLEET_PING
        and tribe_group_id is not None
    ):
        return "A tribe group's fleets ping the group's own channel."
    if (
        owner == Owner.ALLIANCE
        and event == Event.FLEET_PING
        and campaign_id is None
        and audience_id is None
    ):
        return "An alliance ping rule needs an audience or a campaign."
    return None


def _target_problem(
    owner: str,
    corporation_id: int | None,
    campaign_id: int | None,
    campaign_link_id: int | None,
) -> str | None:
    """Each owner names itself, and no other owner."""
    if (corporation_id is not None) != (owner == Owner.CORPORATION):
        return "A corporation's rule, and no other, names a corporation."
    if (campaign_link_id is not None) != (owner == Owner.CAMPAIGN_ALLY):
        return "An allied server's rule, and no other, names its link."
    if owner == Owner.CAMPAIGN_COORDINATION and campaign_id is None:
        return "A coordination rule needs a campaign."
    if owner == Owner.CAMPAIGN_ALLY and campaign_id is not None:
        return "An allied server's campaign comes from its link."
    return None
