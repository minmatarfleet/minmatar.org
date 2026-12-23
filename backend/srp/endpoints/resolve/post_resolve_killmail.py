"""POST resolve-killmail — preview killmail and candidate fleets for SRP."""

from groups.helpers.feature_access import require_feature
from app.errors import ErrorResponse
from authentication import AuthBearer
from fleets.helpers.ally_fleets import srp_denied
from fleets.helpers.private_visibility import private_fleet_hidden_from
from fleets.helpers.visibility import srp_candidate_fleets_q
from fleets.models import EveFleet
from onboarding.srp_gate import require_current_srp_onboarding
from srp.claim_window import claim_deadline, claim_expired
from srp.endpoints.requests.helpers import duplicate_kill
from srp.endpoints.resolve.schemas import (
    CandidateFleetResponse,
    FleetCheckResponse,
    ResolveKillmailRequest,
    ResolveKillmailResponse,
)
from srp.fit_check import check_fit
from srp.fleet_candidates import (
    get_candidate_fleets_queryset,
    serialize_candidate_fleets,
)
from srp.helpers import (
    UNTRACKED_IN_FLEET,
    is_valid_for_reimbursement,
    killmail_details_or_error,
    killmail_system_name,
    srp_program_amounts,
)

PATH = "resolve-killmail"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: ResolveKillmailResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        503: ErrorResponse,
    },
}


def _check_fleet(fleet, details) -> FleetCheckResponse:
    denied = srp_denied(fleet)
    valid, reason = is_valid_for_reimbursement(details, fleet)
    problem = None
    if denied:
        problem = denied[1].detail
    elif not valid:
        problem = reason
    return FleetCheckResponse(
        problem=problem,
        in_fleet=valid and reason != UNTRACKED_IN_FLEET,
        # The fleet's fits are only for pilots who were in it.
        fit_check=(
            None
            if problem
            else check_fit(fleet, details.ship.id, details.items)
        ),
    )


def resolve_killmail_for_srp(request, payload: ResolveKillmailRequest):
    denied = require_feature(request.user, "srp.resolve")
    if denied:
        return denied

    denied = require_current_srp_onboarding(request)
    if denied:
        return denied

    fleet = None
    if payload.fleet_id:
        fleet = EveFleet.objects.filter(id=payload.fleet_id).first()
        # A fleet this pilot may not see answers as one that does not exist.
        if fleet is None or private_fleet_hidden_from(request.user, fleet.id):
            return 404, {"detail": "Fleet not found"}

    details = killmail_details_or_error(
        payload.external_killmail_link, request.user
    )
    if isinstance(details, tuple):
        return details

    fleets_qs = get_candidate_fleets_queryset(details.timestamp)
    # Only fleets the pilot may see: never another group's members-only fleet
    # or a private fleet they were not invited to.
    seen = EveFleet.objects.filter(srp_candidate_fleets_q(request.user))
    fleets_qs = fleets_qs.filter(pk__in=seen.values("pk"))
    candidate_fleets = [
        CandidateFleetResponse.model_validate(d)
        for d in serialize_candidate_fleets(
            fleets_qs, details.victim_character
        )
    ]
    return ResolveKillmailResponse(
        killmail_time=details.timestamp,
        killmail_id=details.killmail_id,
        victim_character_id=details.victim_character.character_id,
        victim_character_name=details.victim_character.character_name,
        ship_type_id=details.ship.id,
        ship_name=details.ship.name,
        candidate_fleets=candidate_fleets,
        solar_system_name=killmail_system_name(details),
        amount=srp_program_amounts([details.ship.id]).get(details.ship.id, 0),
        expires_at=claim_deadline(details.timestamp),
        expired=claim_expired(details.timestamp),
        filed=duplicate_kill(details),
        fleet_check=_check_fleet(fleet, details) if fleet else None,
    )
