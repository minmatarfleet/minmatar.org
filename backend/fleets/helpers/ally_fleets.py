"""Fleets an allied FC schedules for a campaign (``EveFleet.ally_fleet``).

The rule, in one place: a pilot who holds a campaign's FC role (the role
that edits ``fleets`` in ``campaigns.services.roles.EDITS``, mirrored from
the coordination Discord) but not the alliance's ``fleets.create`` may
schedule strategic, non-strategic or training fleets for that campaign
while it is scheduled, active or paused (``can_host_for``).

Such a fleet has no audience of its own: it pings, is scheduled in and is
shown to its campaign's ``ally_fleet_audience``, read live
(``EveFleet.effective_audience``), and pings the campaign's Discord channels
as every campaign fleet does. With no audience picked it still goes on the
alliance #schedule while the campaign runs (``on_schedule_without_audience``).
It is never private, never sends invite waves, stays out of alliance metrics
and gets SRP only when the campaign says so.
When its FC can no longer host it (role gone, campaign over) it is cancelled
(``cancel_orphaned_ally_fleets``). See docs/campaigns/ally-fleets.md.
"""

from __future__ import annotations

import logging

from app.errors import ErrorResponse
from groups.helpers.feature_access import can_use_feature

logger = logging.getLogger(__name__)

# Statuses a campaign takes fleets in (resolve_campaign uses the same).
OPEN_STATUSES = ("scheduled", "active", "paused")
# Allied fleets are scheduled operations; NPSI and the campaign's standing
# fleets and gangs are not theirs to create.
TYPES = ("strategic", "non_strategic", "training")
TYPES_ERROR = "An allied fleet must be strategic, non-strategic or training"


def _authenticated(user) -> bool:
    return user is not None and getattr(user, "is_authenticated", False)


def can_host_for(user, campaign) -> bool:
    """May ``user`` schedule (and keep running) allied fleets for
    ``campaign``? Alliance FCs never do: they attach the campaign to an
    alliance fleet instead."""
    if not _authenticated(user) or campaign is None:
        return False
    if campaign.status not in OPEN_STATUSES:
        return False
    if can_use_feature(user, "fleets.create"):
        return False
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services.roles import may_edit

    return may_edit(user, campaign, "fleets")


def hostable_campaigns(user) -> list:
    """The campaigns ``user`` may host allied fleets for, soonest first."""
    if not _authenticated(user) or can_use_feature(user, "fleets.create"):
        return []
    # pylint: disable=import-outside-toplevel
    from campaigns.models import Campaign
    from campaigns.services.roles import campaign_ids_editing

    campaign_ids = campaign_ids_editing(user, "fleets")
    if not campaign_ids:
        return []
    return list(
        Campaign.objects.filter(id__in=campaign_ids, status__in=OPEN_STATUSES)
        .select_related("ally_fleet_audience")
        .order_by("start_at", "id")
    )


def on_schedule_without_audience(fleet) -> bool:
    """An allied fleet whose campaign picked no alliance audience still goes
    on the alliance #schedule while its campaign is scheduled, active or
    paused, unless the campaign is undisclosed. Without an audience it only
    pings the campaign's own channels. A picked audience decides instead.
    """
    if not fleet.ally_fleet or fleet.campaign_id is None:
        return False
    campaign = fleet.campaign
    return campaign.status in OPEN_STATUSES and not campaign.undisclosed


def resolve_host_campaign(user, campaign_id):
    """The campaign to host an allied fleet for, or a Ninja error tuple."""
    # pylint: disable-next=import-outside-toplevel
    from fleets.helpers.schedule_fleet import resolve_campaign

    campaign = resolve_campaign(campaign_id, user)
    if isinstance(campaign, tuple):
        return campaign
    if can_host_for(user, campaign):
        return campaign
    if can_use_feature(user, "fleets.create"):
        return 400, ErrorResponse.new(
            "Alliance FCs schedule an alliance fleet and pick the campaign"
        )
    return 403, ErrorResponse.new(
        f"You need the FC role on {campaign.name} to schedule its fleets"
    )


def manages_ally_fleet(user, fleet) -> bool:
    """An allied fleet's FC (while they may still host for the campaign), a
    Strategic FC or one of the campaign's managers."""
    if not fleet.ally_fleet or not _authenticated(user):
        return False
    if user.is_superuser:
        return True
    if user == fleet.created_by and can_host_for(user, fleet.campaign):
        return True
    # pylint: disable=import-outside-toplevel
    from campaigns.services.disclosure import is_manager
    from fleets.endpoints.helpers import is_strategic_fc

    if is_strategic_fc(user):
        return True
    return fleet.campaign is not None and is_manager(user, fleet.campaign)


def srp_covered(fleet) -> bool:
    """False for an allied fleet whose campaign doesn't cover SRP."""
    if fleet is None or not fleet.ally_fleet:
        return True
    return bool(fleet.campaign and fleet.campaign.ally_fleet_srp)


def srp_denied(fleet) -> tuple[int, dict] | None:
    """A 403 when SRP doesn't cover an allied fleet, else None."""
    if srp_covered(fleet):
        return None
    return 403, ErrorResponse.new(
        "SRP doesn't cover this fleet: an allied FC runs it for the campaign"
    )


def cancel_orphaned_ally_fleets(campaign) -> int:
    """Cancel the campaign's allied fleets that haven't started and whose FC
    can no longer host them (role removed, campaign over). Returns how many.
    """
    # pylint: disable-next=import-outside-toplevel
    from fleets.models import EveFleet

    cancelled = 0
    for fleet in EveFleet.objects.filter(
        campaign=campaign, ally_fleet=True, status="pending"
    ).select_related("created_by", "campaign"):
        if can_host_for(fleet.created_by, campaign):
            continue
        fleet.status = "cancelled"
        fleet.save()
        cancelled += 1
        logger.info(
            "Cancelled allied fleet %s: its FC can no longer host for "
            "campaign %s",
            fleet.id,
            campaign.id,
        )
    return cancelled
