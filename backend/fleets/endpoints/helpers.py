"""Shared helpers for fleet HTTP endpoints."""

import logging
from datetime import datetime
from typing import Optional

from django.contrib.auth.models import User
from django.utils import timezone

from discord.outbox import queue_channel_message
from eveonline.helpers.characters import user_characters
from eveonline.helpers.prime_time import prime_bucket
from fittings.helpers.doctrine_variants import variant_for_fleet
from fittings.models import EveDoctrine
from groups.helpers.feature_access import can_use_feature, require_feature

from fleets.models import (
    EveFleet,
    EveFleetAudience,
    EveFleetInstance,
    close_fleet_cleanup,
)
from fleets.helpers.fc_rights import is_fleet_fc
from fleets.helpers.fleet_boss import alt_for_boss, boss_characters
from fleets.helpers.fleet_location import resolve_scheduled_fleet_location
from fleets.helpers.fleet_doctrine import doctrine_choice_error
from fleets.endpoints.schemas import EveFleetResponse, EveFleetTrackingResponse
from fleets.notifications import get_fleet_discord_notification

logger = logging.getLogger(__name__)


def fixup_fleet_status(
    fleet: EveFleet, tracking: Optional[EveFleetTrackingResponse]
) -> str:
    """Override status for older fleets."""
    if not fleet:
        return None
    if not fleet.status:
        return None

    if fleet.status == "active" and tracking:
        if tracking.end_time:
            return "complete"

    return fleet.status


# What make_fleet_response reads, for list endpoints to select_related.
FLEET_RESPONSE_RELATED = (
    "created_by__eveplayer__primary_character",
    "doctrine",
    "location",
    "audience",
    # An allied fleet's audience is its campaign's (effective_audience).
    "campaign__ally_fleet_audience",
    "host_group__tribe",
)


def fleet_host_fields(fleet: EveFleet) -> dict:
    """The host fields every fleet response carries: tribe group or campaign."""
    # pylint: disable=import-outside-toplevel
    from tribes.helpers.publishing import host_group_ref

    return {
        "host_group": (
            host_group_ref(fleet.host_group) if fleet.host_group_id else None
        ),
        "open_to_alliance": bool(fleet.open_to_alliance),
        "on_schedule": bool(fleet.on_schedule),
        "ally_fleet": bool(fleet.ally_fleet),
    }


def _primary_character(user):
    """The user's primary character, or None (no user, player or primary)."""
    if user is None:
        return None
    try:
        return user.eveplayer.primary_character
    except User.eveplayer.RelatedObjectDoesNotExist:
        return None


def fleet_commander_alt_fields(
    fleet: EveFleet, boss_id: int | None, fc_character=None, bosses=None
) -> dict:
    """The FC's other character running the fleet in game (null on the
    main), for fleet responses. docs/fleets/fleet-on-alt.md."""
    if fc_character is None:
        fc_character = _primary_character(fleet.created_by)
    alt = alt_for_boss(fleet, boss_id, fc_character, bosses)
    return {
        "fleet_commander_alt_character_id": alt.character_id if alt else None,
        "fleet_commander_alt_name": alt.character_name if alt else None,
    }


def fleet_voice_fields(fleet: EveFleet) -> dict:
    # pylint: disable=import-outside-toplevel
    from fleets.helpers.voice_options import fleet_voice_fields as fields

    return fields(fleet)


def first_fleet_instances(fleets) -> dict[int, EveFleetInstance]:
    """{fleet id: its first instance} in one query, for a list endpoint to
    hand to ``make_fleet_response`` instead of a lookup per fleet."""
    instances: dict[int, EveFleetInstance] = {}
    rows = EveFleetInstance.objects.filter(
        eve_fleet_id__in=[fleet.id for fleet in fleets]
    ).order_by("pk")
    for instance in rows:
        # The lowest id, as .first() picks for one fleet.
        instances.setdefault(instance.eve_fleet_id, instance)
    return instances


def make_fleet_responses(fleets) -> list[EveFleetResponse]:
    """``make_fleet_response`` for a list, with the instance and FC alt
    lookups done once for the whole list instead of once per fleet. The
    fleets come select_related with ``FLEET_RESPONSE_RELATED``."""
    fleets = list(fleets)
    instances = first_fleet_instances(fleets)
    alt_boss_ids = set()
    for fleet in fleets:
        instance = instances.get(fleet.id)
        main = _primary_character(fleet.created_by)
        # A boss who is the FC's main needs no lookup (alt_for_boss).
        if instance and not (main and main.character_id == instance.boss_id):
            alt_boss_ids.add(instance.boss_id)
    bosses = boss_characters(alt_boss_ids)
    return [
        make_fleet_response(fleet, instances.get(fleet.id), bosses)
        for fleet in fleets
    ]


# make_fleet_response looks the instance up itself unless a list endpoint
# passes what first_fleet_instances found (None: the fleet has none).
_LOOK_UP_INSTANCE = object()


def make_fleet_response(
    fleet: EveFleet, instance=_LOOK_UP_INSTANCE, bosses=None
) -> EveFleetResponse:
    tracking = None
    if instance is _LOOK_UP_INSTANCE:
        instance = EveFleetInstance.objects.filter(eve_fleet=fleet).first()
    if instance:
        tracking = EveFleetTrackingResponse.model_validate(instance)

    fc_character = _primary_character(fleet.created_by)
    return {
        "id": fleet.id,
        "type": fleet.type,
        "description": fleet.description,
        "objective": fleet.objective or None,
        "start_time": fleet.start_time,
        "fleet_commander": fleet.created_by.id if fleet.created_by else 0,
        "fleet_commander_character_id": (
            fc_character.character_id if fc_character else None
        ),
        "fleet_commander_name": (
            fc_character.character_name if fc_character else None
        ),
        **fleet_commander_alt_fields(
            fleet,
            instance.boss_id if instance else None,
            fc_character,
            bosses,
        ),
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
        "status": fixup_fleet_status(fleet, tracking),
        "cancelled_at": fleet.cancelled_at,
        "doctrine_id": fleet.doctrine.id if fleet.doctrine else None,
        "doctrine_name": fleet.doctrine.name if fleet.doctrine else None,
        "doctrine_variant": fleet.variant,
        "aar_link": fleet.aar_link,
        "roam_report_url": fleet.roam_report_url,
        **fleet_host_fields(fleet),
        **fleet_voice_fields(fleet),
    }


def time_region(time: datetime) -> str:
    return prime_bucket(time.hour)


def _fleet_authorized(request, fleet: EveFleet) -> bool:
    """
    True if user can view this fleet (and thus list/volunteer for roles).
    Strategic FCs see every fleet, whatever its audience or host group.
    """
    if can_use_feature(request.user, "fleets.view", fleet=fleet):
        return True
    if is_fleet_fc(request.user, fleet):
        return True
    return is_strategic_fc(request.user)


# Discord's SUPPRESS_NOTIFICATIONS message flag (an @silent message).
SILENT_MESSAGE_FLAG = 4096


def _send_group_pre_ping(fleet: EveFleet) -> bool:
    """A quiet pre-ping in the group's channel (or its tribe's): no
    mention, sent silently, so the fleet shows as scheduled without
    notifying anyone (docs/tribes/tribe-publishing.md rule 3)."""
    group = fleet.host_group
    channel_id = group.effective_discord_channel_id
    if not channel_id:
        return False
    notification = get_fleet_discord_notification(
        is_pre_ping=True,
        fleet_id=fleet.id,
        fleet_type=fleet.get_type_display(),
        fleet_location=(
            fleet.formup_location.location_name
            if fleet.formup_location
            else "Ask FC"
        ),
        fleet_audience=group.name,
        fleet_commander_name=fleet.fleet_commander.character_name,
        fleet_commander_id=fleet.fleet_commander.character_id,
        fleet_description=fleet.description,
        fleet_objective=fleet.objective,
        fleet_voice_channel=None,
        fleet_voice_channel_link=None,
        fleet_start_time=fleet.start_time,
        fleet_doctrine=fleet.doctrine,
        fleet_variant=fleet.variant,
        content="",
    )
    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.fleet_post_destinations import send_group_post

    # Silent everywhere, also in the corporation channels that follow the
    # group, but only for a fleet open to the alliance: a members-only
    # fleet stays in the group's channel (docs/tribes/group-fleet-roundup.md).
    send_group_post(
        group,
        "pre_ping",
        notification,
        f"group pre-ping for fleet {fleet.id}",
        queue=queue_channel_message,
        to_follows=fleet.open_to_alliance,
    )
    return True


def send_discord_pre_ping(fleet: EveFleet) -> bool:
    """Queue a Discord pre-ping for a fleet; a worker posts it.

    Returns False when the fleet has no channel to ping. A tribe group
    fleet pre-pings its group's channel quietly (``_send_group_pre_ping``);
    a private fleet never pre-pings (docs/fleets/private-fleets.md).
    """
    if fleet.invite_only:
        return False
    if fleet.host_group_id:
        return _send_group_pre_ping(fleet)
    audience = fleet.effective_audience
    if not audience:
        return False
    if not audience.discord_channel_id:
        logger.error(
            "Error sending Discord pre-ping for fleet %d : no channel",
            fleet.id,
        )
        return False

    notification = get_fleet_discord_notification(
        is_pre_ping=True,
        fleet_id=fleet.id,
        fleet_type=fleet.get_type_display(),
        fleet_location=(
            fleet.formup_location.location_name
            if fleet.formup_location
            else "Ask FC"
        ),
        fleet_audience=audience.name,
        fleet_commander_name=fleet.fleet_commander.character_name,
        fleet_commander_id=fleet.fleet_commander.character_id,
        fleet_description=fleet.description,
        fleet_objective=fleet.objective,
        fleet_voice_channel=None,
        fleet_voice_channel_link=None,
        fleet_start_time=fleet.start_time,
        fleet_doctrine=fleet.doctrine,
        fleet_variant=fleet.variant,
    )

    queue_channel_message(
        audience.discord_channel_id,
        payload=notification,
        context=f"pre-ping for fleet {fleet.id}",
    )
    return True


def _fleet_patch_audience_location_errors(
    fleet: EveFleet, payload
) -> Optional[dict]:
    if payload.audience_id:
        if not EveFleetAudience.objects.filter(
            id=payload.audience_id
        ).exists():
            return {"detail": "Audience does not exist"}
        fleet.audience = EveFleetAudience.objects.get(id=payload.audience_id)

    # Only a change is checked: a fleet already on a doctrine that has since
    # been removed keeps it when the form is saved again.
    if (
        "doctrine_id" in payload.model_fields_set
        and payload.doctrine_id != fleet.doctrine_id
    ):
        error = doctrine_choice_error(payload.doctrine_id)
        if error:
            return {"detail": error[1].detail}

    if payload.location_id:
        location_result = resolve_scheduled_fleet_location(payload.location_id)
        if isinstance(location_result, tuple):
            _, body = location_result
            return body
        fleet.location = location_result
    return None


def _apply_doctrine_variant(
    fleet: EveFleet, chosen, doctrine_changed: bool
) -> None:
    """The FC's choice, or the default of a doctrine just picked. A fleet
    that has neither keeps what it was scheduled with: a new default, or a
    Navy variant added later, never changes a fleet by itself."""
    if fleet.doctrine is None:
        fleet.doctrine_variant = ""
    elif chosen or doctrine_changed:
        fleet.doctrine_variant = variant_for_fleet(
            fleet.doctrine, fleet.formup_location, chosen
        )


def _fleet_apply_optional_scalar_updates(fleet: EveFleet, payload) -> None:
    if payload.type:
        fleet.type = payload.type
    if payload.description:
        fleet.description = payload.description
    if "objective" in payload.model_fields_set:
        fleet.objective = (payload.objective or "").strip()
    if payload.start_time:
        fleet.start_time = payload.start_time
    if payload.status:
        fleet.status = payload.status
    # An explicit null clears the doctrine ("No doctrine" in the edit form).
    # Leave an unchanged id alone so a soft-deleted doctrine stays on the fleet.
    doctrine_changed = False
    if "doctrine_id" in payload.model_fields_set:
        if not payload.doctrine_id:
            fleet.doctrine = None
        elif payload.doctrine_id != fleet.doctrine_id:
            fleet.doctrine = EveDoctrine.objects.get(id=payload.doctrine_id)
            doctrine_changed = True
    _apply_doctrine_variant(fleet, payload.doctrine_variant, doctrine_changed)
    if payload.aar_link:
        fleet.aar_link = payload.aar_link
    if "hide_volunteers" in payload.model_fields_set:
        fleet.hide_volunteers = bool(payload.hide_volunteers)
    # Left out or null: unchanged. Moving a fleet into a group keeps it too.
    if payload.track_mining is not None:
        if fleet.track_mining and not payload.track_mining:
            # Switched off mid-fleet: close every stint now, so readings
            # stop and the ore so far is kept.
            # pylint: disable=import-outside-toplevel
            from fleets.helpers.mining import close_open_segments

            close_open_segments(fleet)
        fleet.track_mining = payload.track_mining


def update_instance_endtime(fleet: EveFleet) -> None:
    for instance in EveFleetInstance.objects.filter(eve_fleet=fleet):
        if not instance.end_time:
            instance.end_time = timezone.now()
            instance.save()
    close_fleet_cleanup(fleet)


def try_refresh_active_fleet_motd(fleet: EveFleet) -> None:
    """Regenerate and push MOTD when the fleet is actively tracked."""
    if fleet.disable_motd:
        return
    instance = EveFleetInstance.objects.filter(
        eve_fleet=fleet, end_time__isnull=True
    ).first()
    if not instance:
        return
    try:
        instance.refresh_motd()
    except Exception as e:
        logger.warning("Failed to refresh MOTD for fleet %s: %s", fleet.id, e)


def is_strategic_fc(user) -> bool:
    """True if this user may manage any fleet and see hidden volunteer rosters."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return can_use_feature(user, "fleets.manage_any")


def community_view_denied(user):
    """None when the pilot may read community-wide fleet figures (the
    ``fleets.view`` feature, or a strategic FC), else the 403 to return."""
    denied = require_feature(user, "fleets.view")
    if denied and not is_strategic_fc(user):
        return denied
    return None


def sees_all_volunteers(user, fleet: EveFleet) -> bool:
    """
    True if this user sees every name on the fleet's roster: always when the
    roster is shown, else only the fleet's own FC and Strategic FCs.
    """
    if not fleet.hide_volunteers:
        return True
    if user is not None and user == fleet.created_by:
        return True
    return is_strategic_fc(user)


def limit_volunteers_to_viewer(request, fleet, volunteers):
    """
    When the fleet hides its roster, only its FC and Strategic FCs see every
    signup. Everyone else sees volunteers for their own characters.
    """
    if sees_all_volunteers(request.user, fleet):
        return volunteers
    own_ids = {
        character.character_id for character in user_characters(request.user)
    }
    return volunteers.filter(character_id__in=own_ids)


def _fleet_manager(request, fleet: EveFleet) -> bool:
    """True if user may manage FC-only fleet settings (refits, cyno systems)."""
    if is_fleet_fc(request.user, fleet):
        return True
    if is_strategic_fc(request.user):
        return True
    return can_use_feature(request.user, "fleets.delete")


def make_role_volunteer_response(volunteer, reveal_system: bool = False):
    """
    Serialize a role volunteer. The assigned cyno system is private: it is
    only included when ``reveal_system`` is True (FC or the pilot's own user).
    """
    from fleets.endpoints.schemas import (  # pylint: disable=import-outside-toplevel
        EveFleetRoleVolunteerResponse,
    )

    return EveFleetRoleVolunteerResponse(
        id=volunteer.id,
        character_id=volunteer.character_id,
        character_name=volunteer.character_name,
        role=volunteer.role,
        subtype=volunteer.subtype,
        quantity=volunteer.quantity,
        solar_system_id=volunteer.solar_system_id if reveal_system else None,
        solar_system_name=(
            (volunteer.solar_system_name or None) if reveal_system else None
        ),
    )


def _system_reveal_predicate(request, fleet: EveFleet):
    """Return volunteer -> bool: may this requester see its cyno system?"""
    if _fleet_manager(request, fleet):
        return lambda volunteer: True
    own_ids = {c.character_id for c in user_characters(request.user)}
    return lambda volunteer: volunteer.character_id in own_ids


def make_ship_volunteer_response(
    volunteer, reveal_system: bool = False, dropped: frozenset = frozenset()
):
    """``dropped``: ``composition.dropped_by_variant`` of its fleet."""
    from fleets.endpoints.schemas import (  # pylint: disable=import-outside-toplevel
        EveFleetShipVolunteerResponse,
    )

    return EveFleetShipVolunteerResponse(
        id=volunteer.id,
        character_id=volunteer.character_id,
        character_name=volunteer.character_name,
        fitting_id=volunteer.fitting_id,
        fleet_fitting_id=volunteer.fleet_fitting_id,
        fitting_name=volunteer.target_name,
        ship_id=volunteer.target_ship_id,
        ship_type_id=volunteer.ship_type_id,
        off_doctrine=volunteer.is_off_doctrine,
        pick_again=volunteer.fitting_id in dropped,
        bursts=list(volunteer.bursts or []),
        solar_system_id=volunteer.solar_system_id if reveal_system else None,
        solar_system_name=(
            volunteer.solar_system_name or None if reveal_system else None
        ),
    )


def make_composition_entry_response(
    entry, srp_amount: int = 0, viewer_fit="open"
):
    from fleets.endpoints.schemas import (  # pylint: disable=import-outside-toplevel
        EveFleetCompositionEntryResponse,
        EveFleetFittingRefitOption,
    )

    return EveFleetCompositionEntryResponse(
        key=entry.key,
        fitting_id=entry.fitting_id,
        fleet_fitting_id=entry.fleet_fitting_id,
        name=entry.name,
        ship_id=entry.ship_id,
        ship_name=entry.ship_name,
        ship_group=entry.ship_group,
        role=entry.role,
        source=entry.source,
        eft_format=entry.eft_format,
        refits=[
            EveFleetFittingRefitOption(id=rid, name=rname)
            for rid, rname in entry.refits
        ],
        module_slots=entry.module_slots,
        fit_roles=make_fit_roles_response(entry.roles),
        doctrine_role=entry.doctrine_role,
        main_ship=entry.main_ship,
        capital_class=entry.capital_class,
        capital_order=entry.capital_order,
        srp_amount=srp_amount,
        viewer_fit=viewer_fit,
    )


def make_fit_roles_response(roles):
    from fleets.endpoints.schemas import (  # pylint: disable=import-outside-toplevel
        EveFleetFitRolesResponse,
    )

    return EveFleetFitRolesResponse(
        links=roles.links,
        burst_slots=roles.burst_slots,
        bursts_online=roles.bursts_online,
        bursts_fitted=roles.bursts_fitted,
        cyno=roles.cyno,
        logi=roles.logi,
        interdiction=roles.interdiction,
        ecm=roles.ecm,
        neuts=roles.neuts,
    )


def make_fleet_refit_response(refit):
    from fleets.endpoints.schemas import (  # pylint: disable=import-outside-toplevel
        EveFleetFittingRefitModule,
        EveFleetFittingRefitResponse,
    )
    from fleets.helpers.refits import (  # pylint: disable=import-outside-toplevel
        parse_cargo_modules,
        resolve_module_type_ids,
    )

    modules = parse_cargo_modules(refit.cargo_modules)
    type_ids = resolve_module_type_ids([name for name, _ in modules])
    return EveFleetFittingRefitResponse(
        id=refit.id,
        fitting_id=refit.fitting_id,
        fleet_fitting_id=refit.fleet_fitting_id,
        fitting_name=refit.target_name,
        ship_id=refit.target_ship_id,
        refit_id=refit.refit_id,
        name=refit.name,
        cargo_modules=refit.cargo_modules,
        eft_format=refit.eft_format,
        esi_fitting_id=refit.esi_fitting_id,
        modules=[
            EveFleetFittingRefitModule(
                name=name, quantity=qty, type_id=type_ids.get(name)
            )
            for name, qty in modules
        ],
        notes=refit.notes,
    )


def etag_json_response(request, model):
    """
    Serialize a response model with an ETag, answering 304 when the client
    already has this exact body (polling clients skip the download, the
    parse and the re-render).
    """
    # pylint: disable=import-outside-toplevel
    import hashlib

    from django.http import HttpResponse

    body = model.model_dump_json()
    etag = '"' + hashlib.sha1(body.encode()).hexdigest()[:24] + '"'
    if etag in request.headers.get("If-None-Match", ""):
        response = HttpResponse(status=304)
    else:
        response = HttpResponse(body, content_type="application/json")
    response["ETag"] = etag
    response["Cache-Control"] = "private, no-cache"
    return response
