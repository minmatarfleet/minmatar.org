"""Which fleets a registered channel may receive (issue #3556, tables A-D).

The owner of a registration sets the ceiling, and its filters only narrow
it. Both are worked out from facts gathered at send time, so a corporation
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


# Campaign statuses. An ally server hears about a running campaign only;
# the coordination server also while it is being planned.
RUNNING = ("scheduled", "active", "paused")
PLANNING_OR_RUNNING = ("draft", *RUNNING)
# Formed on the spot or always up: never listed, never pinged here.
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
    has_audience: bool = False
    audience_on_schedule: bool = False
    # Every alliance pilot may see the audience's fleets (it isn't limited
    # to narrower groups). Only such a fleet pings a registered channel.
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
class Registration:
    """A registered channel's owner and filters, as they are now."""

    owner: str
    corporation_id: int | None = None
    in_alliance: bool = False
    followed_group_ids: frozenset[int] = frozenset()
    # The campaign that owns a coordination or ally registration.
    campaign_id: int | None = None
    only_campaign_id: int | None = None
    only_tribe_group_id: int | None = None
    own_fleets_only: bool = False
    # False when whoever linked an ally server may no longer do so.
    active: bool = True


def lists(
    registration: Registration, fleet: FleetFacts, now: datetime
) -> bool:
    """Whether the fleet has a line on the channel's schedule message."""
    if fleet.status != "active" and fleet.start_time < now:
        return False
    if not _may_post(registration, fleet):
        return False
    if registration.campaign_id is not None:
        return _in_campaign(registration, fleet)
    if fleet.host_group_id is not None:
        if not (fleet.open_to_alliance and fleet.on_schedule):
            return False
        return _alliance_clearance(registration) or _follows(
            registration, fleet
        )
    if not _alliance_clearance(registration):
        return False
    if fleet.has_audience:
        # A corporation's server must not show a narrower group's fleet.
        if (
            registration.owner == Owner.CORPORATION
            and not fleet.audience_open_to_alliance
        ):
            return False
        return fleet.audience_on_schedule
    return fleet.listed_without_audience


def pings(registration: Registration, fleet: FleetFacts) -> bool:
    """Whether the channel gets the fleet's start ping."""
    if not _may_post(registration, fleet):
        return False
    if registration.campaign_id is not None:
        return _in_campaign(registration, fleet)
    if fleet.host_group_id is not None:
        return _follows(registration, fleet)
    return (
        _alliance_clearance(registration) and fleet.audience_open_to_alliance
    )


def _may_post(registration: Registration, fleet: FleetFacts) -> bool:
    """The rules every owner shares, then the registration's filters."""
    if not registration.active:
        return False
    if fleet.invite_only or fleet.kind in UNLISTED_KINDS:
        return False
    if fleet.status in OVER:
        return False
    if fleet.host_group_id is not None and not fleet.open_to_alliance:
        return False
    if registration.only_campaign_id not in (None, fleet.campaign_id):
        return False
    if registration.only_tribe_group_id not in (None, fleet.host_group_id):
        return False
    if registration.own_fleets_only:
        return fleet.fc_corporation_id == registration.corporation_id
    return True


def _in_campaign(registration: Registration, fleet: FleetFacts) -> bool:
    if fleet.campaign_id != registration.campaign_id:
        return False
    if registration.owner == Owner.CAMPAIGN_COORDINATION:
        return fleet.campaign_status in PLANNING_OR_RUNNING
    return fleet.campaign_status in RUNNING and fleet.coordinator_may_fleets


def _alliance_clearance(registration: Registration) -> bool:
    if registration.owner == Owner.ALLIANCE:
        return True
    return registration.owner == Owner.CORPORATION and registration.in_alliance


def _follows(registration: Registration, fleet: FleetFacts) -> bool:
    return (
        registration.owner == Owner.CORPORATION
        and fleet.host_group_id in registration.followed_group_ids
    )
