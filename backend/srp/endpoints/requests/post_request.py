"""POST \"\" — create an SRP request for a killmail."""

import logging

from django.contrib.auth.models import User
from django.db import transaction

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import require_feature
from onboarding.srp_gate import require_current_srp_onboarding
from fleets.helpers.ally_fleets import srp_denied
from fleets.helpers.private_visibility import private_fleet_hidden_from
from fleets.models import EveFleet
from combatlog.models import CombatLog
from srp.endpoints.requests.helpers import duplicate_kill
from srp.endpoints.requests.schemas import CreateSrpRequest, SrpRequestResponse
from srp.helpers import (
    killmail_details_or_error,
    get_latest_program_amount,
    UNTRACKED_IN_FLEET,
    is_valid_for_reimbursement,
)
from srp.models import EveFleetShipReimbursement

PATH = ""
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: SrpRequestResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        503: ErrorResponse,
    },
    "description": "Create an SRP request (fleet or non-fleet killmail).",
}

logger = logging.getLogger(__name__)


def create_srp_request(request, payload: CreateSrpRequest):
    logger.info(
        "Creating SRP request for %s, %s",
        request.user.username,
        payload.external_killmail_link,
    )

    denied = require_current_srp_onboarding(request)
    if denied:
        return denied

    fleet = None
    if payload.fleet_id:
        fleet = EveFleet.objects.filter(id=payload.fleet_id).first()
        # A fleet this pilot may not see answers as one that does not exist.
        if fleet is None or private_fleet_hidden_from(request.user, fleet.id):
            return 404, {"detail": "Fleet not found"}

    # Evidence is the pilot's own combat log.
    if (
        payload.combat_log_id
        and not CombatLog.objects.filter(
            id=payload.combat_log_id, created_by=request.user
        ).exists()
    ):
        return 404, {"detail": "Combat log not found"}
    # An allied FC's fleet is covered only when its campaign says so.
    denied = require_feature(
        request.user, "srp.submit", fleet=fleet
    ) or srp_denied(fleet)
    if denied:
        return denied

    details = killmail_details_or_error(
        payload.external_killmail_link, request.user
    )
    if isinstance(details, tuple):
        return details

    # One filing at a time per pilot, so two simultaneous requests for the
    # same killmail cannot both pass the duplicate check.
    with transaction.atomic():
        User.objects.select_for_update().filter(pk=request.user.pk).first()
        return _create_locked(request, payload, fleet, details)


def _create_locked(request, payload, fleet, details):
    if duplicate_kill(details):
        return 400, {"detail": "SRP already exists for this killmail"}

    valid, reason = is_valid_for_reimbursement(details, fleet)
    if not valid:
        return 403, {"detail": f"Killmail not eligible for SRP, {reason}"}

    reimbursement_program_amount = get_latest_program_amount(details.ship)
    if not reimbursement_program_amount:
        return 403, {
            "detail": "Ship type is not covered by the reimbursement program"
        }
    reimbursement_amount = reimbursement_program_amount.srp_value

    reimbursement = EveFleetShipReimbursement.objects.create(
        fleet=fleet,
        user=request.user,
        external_killmail_link=payload.external_killmail_link,
        status="pending",
        character_id=details.victim_character.character_id,
        character_name=details.victim_character.character_name,
        primary_character_id=details.victim_primary_character.character_id,
        primary_character_name=details.victim_primary_character.character_name,
        killmail_id=details.killmail_id,
        ship_type_id=details.ship.id,
        ship_name=details.ship.name,
        amount=reimbursement_amount,
        reimbursement_program_amount=reimbursement_program_amount,
        is_corp_ship=payload.is_corp_ship,
        not_tracked_in_fleet=reason == UNTRACKED_IN_FLEET,
        corp_id=(
            details.victim_character.corporation_id
            if details.victim_character
            else None
        ),
        category=payload.category if payload.category else None,
        comments=payload.comments,
        combat_log_id=payload.combat_log_id if payload.combat_log_id else None,
    )

    if fleet:
        fleet_id = fleet.id
    else:
        fleet_id = None

    return SrpRequestResponse(
        id=reimbursement.id,
        fleet_id=fleet_id,
        external_killmail_link=payload.external_killmail_link,
        status="pending",
        character_id=details.victim_character.character_id,
        character_name=details.victim_character.character_name,
        primary_character_id=details.victim_primary_character.character_id,
        primary_character_name=details.victim_primary_character.character_name,
        ship_type_id=details.ship.id,
        ship_name=details.ship.name,
        killmail_id=details.killmail_id,
        amount=reimbursement_amount,
        is_corp_ship=reimbursement.is_corp_ship,
        corp_id=(
            details.victim_character.corporation_id
            if details.victim_character
            else None
        ),
        category=reimbursement.category,
        comments=reimbursement.comments,
        combat_log_id=reimbursement.combat_log_id,
        not_tracked_in_fleet=reimbursement.not_tracked_in_fleet,
    )
