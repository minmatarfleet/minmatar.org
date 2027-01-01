"""GET /{fleet_id} — fleet detail for authorized viewers."""

from typing import Optional

from authentication import AuthBearer
from groups.helpers.feature_access import fleet_hidden_from
from tribes.helpers.publishing import host_group_ref
from tribes.helpers.permissions import user_can_manage_group
from tribes.schemas import RestrictedResponse, restricted

from fleets.helpers.voice_options import fleet_voice_fields
from fleets.helpers.ally_fleets import manages_ally_fleet, srp_covered
from fleets.endpoints.helpers import (
    _fleet_authorized,
    _fleet_manager,
    fleet_commander_alt_fields,
    fleet_host_fields,
)

from fleets.endpoints.schemas import (
    EveFleetDetailResponse,
    EveFleetTrackingResponse,
)
from fleets.helpers.close_mail import aars_forum_url
from fleets.helpers.copy_fleet import can_copy_fleet
from fleets.helpers.private_fleet_discord import thread_url
from fleets.helpers.private_fleets import record_page_view, user_invite
from fleets.helpers.private_visibility import (
    is_hidden_private,
    private_fleet_visible_to,
)
from fleets.models import EveFleet, EveFleetInstance

PATH = "/{fleet_id}"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: EveFleetDetailResponse,
        403: Optional[RestrictedResponse],
        404: None,
    },
    "description": (
        "Get fleet by ID. Requires fleets.view_evefleet. A members-only "
        "tribe group fleet the viewer can't see is a 403 naming the group. "
        "A private fleet the viewer wasn't invited to is a 404, as if it "
        "didn't exist."
    ),
}


def _campaign_fields(fleet, user) -> dict:
    """An undisclosed campaign stays off the fleet for people who may not
    see it."""
    # Imported here: campaigns imports fleets models at load time.
    from campaigns.services import disclosure  # pylint: disable=C0415

    campaign = fleet.campaign
    if campaign is None or not disclosure.sees_details(user, campaign):
        return {"campaign_id": None, "campaign_slug": None}
    return {"campaign_id": campaign.id, "campaign_slug": campaign.slug}


def get_fleet(request, fleet_id: int):
    fleet = EveFleet.objects.filter(id=fleet_id).first()
    if not fleet:
        return 404, None
    if is_hidden_private(fleet) and not private_fleet_visible_to(
        request.user, fleet
    ):
        return 404, None
    if not _fleet_authorized(request, fleet):
        if fleet_hidden_from(request.user, fleet):
            return restricted(host_group_ref(fleet.host_group))
        return 403, None

    tracking = None
    instance = EveFleetInstance.objects.filter(eve_fleet=fleet).first()
    if instance:
        tracking = EveFleetTrackingResponse.model_validate(instance)

    payload = {
        "id": fleet.id,
        "type": fleet.type,
        "description": fleet.description,
        "objective": fleet.objective or None,
        "start_time": fleet.start_time,
        "fleet_commander": fleet.created_by.id if fleet.created_by else 0,
        **fleet_commander_alt_fields(
            fleet, instance.boss_id if instance else None
        ),
        "location_id": fleet.location_id,
        "location": (
            fleet.formup_location.location_name
            if fleet.formup_location
            else "Ask FC"
        ),
        "audience": (
            fleet.effective_audience.name if fleet.effective_audience else None
        ),
        "tracking": tracking,
        "disable_motd": fleet.disable_motd,
        "hide_volunteers": fleet.hide_volunteers,
        "track_mining": fleet.track_mining,
        "status": fleet.status,
        "cancelled_at": fleet.cancelled_at,
        "aar_link": fleet.aar_link,
        **_campaign_fields(fleet, request.user),
        "roam_report_url": fleet.roam_report_url,
        "aar_forum_url": aars_forum_url(),
        "can_copy": can_copy_fleet(request.user, fleet),
        "can_manage": can_manage_fleet(request, fleet),
        "srp_covered": srp_covered(fleet),
        **fleet_host_fields(fleet),
        **fleet_voice_fields(fleet),
        **private_fleet_fields(request.user, fleet),
    }
    if fleet.doctrine:
        payload["doctrine_id"] = fleet.doctrine.id
        payload["doctrine_variant"] = fleet.variant

    return EveFleetDetailResponse(**payload)


def can_manage_fleet(request, fleet) -> bool:
    """Who PATCH /{id} lets change the fleet, for the page's manage menu."""
    if fleet.ally_fleet:
        return manages_ally_fleet(request.user, fleet)
    if _fleet_manager(request, fleet):
        return True
    return bool(fleet.host_group_id) and user_can_manage_group(
        request.user, fleet.host_group
    )


def private_fleet_fields(user, fleet) -> dict:
    """The viewer's invite, the Invites tab and, on a private fleet, the
    thread link. Opening a private fleet's page as an invitee is recorded
    for the leak trace."""
    # pylint: disable=import-outside-toplevel
    from fleets.endpoints.private.invites import can_manage_invites

    invite = user_invite(fleet, user)
    if not fleet.invite_only:
        return {
            "my_invite_answer": invite.answer if invite else None,
            "my_invite_wave": invite.wave.number if invite else None,
            "my_invite_source": invite.source_kind if invite else None,
            "can_manage_invites": can_manage_invites(user, fleet),
        }
    if invite is not None:
        record_page_view(fleet, user)
    manages = can_manage_invites(user, fleet)
    in_thread = manages or (invite is not None and invite.answer == "in")
    return {
        "invite_only": True,
        "declassified_at": fleet.declassified_at,
        "my_invite_answer": invite.answer if invite else None,
        "my_invite_wave": invite.wave.number if invite else None,
        "my_invite_source": invite.source_kind if invite else None,
        "can_manage_invites": manages,
        "discord_thread_url": thread_url(fleet) if in_thread else None,
    }
