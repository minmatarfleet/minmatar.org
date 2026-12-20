"""POST resolve-killmail — preview killmail and candidate fleets for SRP."""

from groups.helpers.feature_access import require_feature
from app.errors import ErrorResponse
from authentication import AuthBearer
from fleets.helpers.visibility import srp_candidate_fleets_q
from fleets.models import EveFleet
from onboarding.srp_gate import require_current_srp_onboarding
from srp.endpoints.resolve.schemas import (
    CandidateFleetResponse,
    ResolveKillmailRequest,
    ResolveKillmailResponse,
)
from srp.fleet_candidates import (
    get_candidate_fleets_queryset,
    serialize_candidate_fleets,
)
from srp.helpers import (
    killmail_details_or_error,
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


def resolve_killmail_for_srp(request, payload: ResolveKillmailRequest):
    denied = require_feature(request.user, "srp.resolve")
    if denied:
        return denied

    denied = require_current_srp_onboarding(request)
    if denied:
        return denied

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
    )
