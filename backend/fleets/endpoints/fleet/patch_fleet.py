"""PATCH /{fleet_id} — update scheduled fleet (FC / privileged)."""

import logging

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import can_use_feature
from tribes.helpers.permissions import user_can_manage_group

from fleets.helpers.voice_options import (
    fleet_voice_fields,
    resolve_fleet_voice,
)
from fleets.endpoints.helpers import (
    _fleet_apply_optional_scalar_updates,
    _fleet_manager,
    _fleet_patch_audience_location_errors,
    fleet_host_fields,
    is_strategic_fc,
    try_refresh_active_fleet_motd,
    update_instance_endtime,
)
from fleets.endpoints.schemas import EveFleetResponse, UpdateEveFleetRequest
from fleets.helpers.coming import queue_ships_picked
from fleets.helpers.schedule_fleet import (
    group_fleet_error,
    resolve_campaign,
    resolve_host_group,
)
from fleets.helpers.ally_fleets import TYPES as ALLY_FLEET_TYPES
from fleets.helpers.ally_fleets import TYPES_ERROR as ALLY_FLEET_TYPES_ERROR
from fleets.helpers.ally_fleets import manages_ally_fleet
from fleets.models import EveFleet

logger = logging.getLogger(__name__)

PATH = "/{fleet_id}"
METHOD = "patch"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: EveFleetResponse,
        403: ErrorResponse,
        400: ErrorResponse,
    },
    "description": (
        "Update the fleet details. Must be the fleet's FC or a Strategic FC "
        "(a tribe group fleet: or a manager of the group)."
    ),
}


def _can_manage_group_fleet(request, fleet: EveFleet) -> bool:
    """A group fleet's FC, a Strategic FC or a manager of its group."""
    if _fleet_manager(request, fleet):
        return True
    return user_can_manage_group(request.user, fleet.host_group)


def _apply_host_group(request, fleet: EveFleet, payload):
    """Move the fleet into or out of a tribe group; None or an error."""
    private_error = _private_fleet_error(fleet, payload)
    if private_error:
        return private_error
    if "host_group_id" not in payload.model_fields_set:
        return None
    if payload.host_group_id == fleet.host_group_id:
        return None
    if payload.host_group_id:
        group = resolve_host_group(request.user, payload.host_group_id)
        if isinstance(group, tuple):
            return group
        fleet.host_group = group
        fleet.audience = None
        return None
    # Back to an alliance fleet: needs an audience and fleets.create.
    if not can_use_feature(request.user, "fleets.create"):
        return 403, {"detail": "User missing permission fleets.add_evefleet"}
    if not payload.audience_id:
        return 400, {"detail": "An alliance fleet needs an audience"}
    fleet.host_group = None
    fleet.open_to_alliance = False
    fleet.on_schedule = False
    return None


def _apply_group_flags(fleet: EveFleet, payload):
    """Validate and apply a group fleet's type and open/schedule flags."""
    if not fleet.host_group_id:
        return None
    if "open_to_alliance" in payload.model_fields_set:
        fleet.open_to_alliance = bool(payload.open_to_alliance)
    if "on_schedule" in payload.model_fields_set:
        fleet.on_schedule = bool(payload.on_schedule)
    opening = (
        "open_to_alliance" in payload.model_fields_set
        and fleet.open_to_alliance
    )
    error = group_fleet_error(fleet.host_group, fleet.type, opening)
    if error:
        return error
    fleet.audience = None
    fleet.on_schedule = fleet.open_to_alliance and fleet.on_schedule
    return None


def _private_fleet_error(fleet, payload):
    """A private fleet stays an alliance fleet. Its campaign, if any, is
    checked by ``resolve_campaign`` (undisclosed only)."""
    if fleet.invite_only and payload.host_group_id:
        return 400, ErrorResponse(
            detail="A private fleet can't be a group fleet"
        )
    return None


def _apply_voice_option(fleet, payload):
    """Apply the voice option, channel and Mumble access. True if any
    changed, or (400, error)."""
    voice = resolve_fleet_voice(payload, fleet)
    if isinstance(voice, tuple):
        return 400, voice[1]
    changed = False
    option = voice.pop("voice_option")
    # An unset option is the default: picking the default isn't a change.
    effective = fleet.effective_voice_option
    if option is not None and option.id != (
        effective.id if effective else None
    ):
        fleet.voice_option = option
        changed = True
    for field, value in voice.items():
        if getattr(fleet, field) != value:
            setattr(fleet, field, value)
            changed = True
    return changed


def _apply_campaign_and_voice(fleet, payload, user):
    """Apply a changed campaign and voice option: (error or None, voice_changed)."""
    if (
        "campaign_id" in payload.model_fields_set
        and payload.campaign_id != fleet.campaign_id
    ):
        # Only a change is validated. A fleet attached to a campaign that has
        # since ended keeps it, and re-saving the fleet cannot detach it by
        # accident.
        campaign = resolve_campaign(
            payload.campaign_id, user, fleet.invite_only
        )
        if isinstance(campaign, tuple):
            return (400, campaign[1]), False
        fleet.campaign = campaign
    voice_changed = _apply_voice_option(fleet, payload)
    if isinstance(voice_changed, tuple):
        return voice_changed, False
    return None, voice_changed


def _ally_fleet_payload(request, fleet: EveFleet, payload):
    """An allied fleet (fleets.helpers.ally_fleets): its FC, a Strategic
    FC or a campaign manager may change it, but it stays the campaign's
    fleet with the campaign's audience. The payload to apply, or an error."""
    if not manages_ally_fleet(request.user, fleet):
        return 403, ErrorResponse.new(
            "Only this fleet's FC or the campaign's managers may change it"
        )
    if payload.host_group_id:
        return 400, ErrorResponse.new(
            "An allied fleet can't move to a tribe group"
        )
    if (
        "campaign_id" in payload.model_fields_set
        and payload.campaign_id != fleet.campaign_id
    ):
        return 400, ErrorResponse.new(
            "An allied fleet stays with its campaign"
        )
    fleet_type = getattr(payload.type, "value", payload.type)
    if fleet_type and fleet_type not in ALLY_FLEET_TYPES:
        return 400, ErrorResponse.new(ALLY_FLEET_TYPES_ERROR)
    # It has no audience of its own: the campaign's is read live.
    return payload.model_copy(update={"audience_id": None})


def _payload_for(request, fleet: EveFleet, payload):
    """The payload this user may apply to the fleet, or a 403/400."""
    if fleet.ally_fleet:
        return _ally_fleet_payload(request, fleet, payload)
    if fleet.host_group_id:
        # Group fleets: their FC or the group's managers. Creating alliance
        # fleets is not needed.
        if not _can_manage_group_fleet(request, fleet):
            return 403, {"detail": "Only this fleet's FC may update it"}
        return payload
    moving_into_group = bool(payload.host_group_id) and (
        "host_group_id" in payload.model_fields_set
    )
    if not (
        request.user.is_superuser
        or can_use_feature(request.user, "fleets.create")
        or is_strategic_fc(request.user)
        or moving_into_group
    ):
        return 403, {"detail": "User missing permission fleets.add_evefleet"}
    # Same rule as the website's manage menu: the fleet's own FC, or a
    # Strategic FC. Being able to create fleets is not enough.
    if not _fleet_manager(request, fleet):
        return 403, {"detail": "Only this fleet's FC may update it"}
    return payload


def update_fleet(request, fleet_id: int, payload: UpdateEveFleetRequest):
    fleet = EveFleet.objects.get(id=fleet_id)
    payload = _payload_for(request, fleet, payload)
    if isinstance(payload, tuple):
        return payload

    error = _apply_host_group(request, fleet, payload)
    if error:
        return error

    if fleet.host_group_id and payload.audience_id:
        # A group fleet has no audience; the id is ignored.
        payload = payload.model_copy(update={"audience_id": None})
    err = _fleet_patch_audience_location_errors(fleet, payload)
    if err:
        return 400, err
    _fleet_apply_optional_scalar_updates(fleet, payload)

    error = _apply_group_flags(fleet, payload)
    if error:
        return error

    error, voice_changed = _apply_campaign_and_voice(
        fleet, payload, request.user
    )
    if error:
        return error

    fleet.save()

    if (
        "doctrine_id" in payload.model_fields_set
        or payload.doctrine_variant
        or "hide_volunteers" in payload.model_fields_set
        or voice_changed
    ):
        try_refresh_active_fleet_motd(fleet)
    if payload.doctrine_id:
        queue_ships_picked(fleet)

    if payload.status and payload.status in ("complete", "cancelled"):
        update_instance_endtime(fleet)

    out = {
        "id": fleet.id,
        "type": fleet.type,
        "description": fleet.description,
        "objective": fleet.objective or None,
        "campaign_id": fleet.campaign_id,
        "campaign_slug": fleet.campaign.slug if fleet.campaign else None,
        "start_time": fleet.start_time,
        "fleet_commander": fleet.created_by.id if fleet.created_by else None,
        "location": (
            fleet.formup_location.location_name
            if fleet.formup_location
            else None
        ),
        "audience": (
            fleet.effective_audience.name if fleet.effective_audience else None
        ),
        "doctrine_id": fleet.doctrine.id if fleet.doctrine else None,
        "doctrine_variant": fleet.variant,
        "status": fleet.status,
        "disable_motd": fleet.disable_motd,
        "hide_volunteers": fleet.hide_volunteers,
        "track_mining": fleet.track_mining,
        "aar_link": fleet.aar_link,
        "roam_report_url": fleet.roam_report_url,
        **fleet_host_fields(fleet),
        **fleet_voice_fields(fleet),
    }

    return EveFleetResponse(**out)
