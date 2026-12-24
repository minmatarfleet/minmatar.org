"""POST /{fleet_id}/scouting: ask Recon to watch something."""

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from authentication import AuthBearer

from fleets.endpoints.fleet.scouting_access import scouted_fleet
from fleets.endpoints.fleet.scouting_schemas import (
    FleetScoutingAskRequest,
    FleetScoutingResponse,
)
from fleets.helpers import scouting
from fleets.helpers.scouting_view import view

PATH = "/{fleet_id}/scouting"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "throttle": [CallerRateThrottle("20/m", scope="fleet-scouting")],
    "response": {
        400: ErrorResponse,
        403: ErrorResponse | None,
        404: ErrorResponse | None,
        409: ErrorResponse,
        200: FleetScoutingResponse,
    },
    "description": "Ask Recon to watch locations or groups. The fleet's FC and Strategic FCs.",
}


def post_fleet_scouting(
    request, fleet_id: int, payload: FleetScoutingAskRequest
):
    fleet, error = scouted_fleet(request, fleet_id)
    if error:
        return error
    try:
        scouting.ask(
            request.user, fleet, payload.keys, payload.other, payload.ping
        )
    except scouting.ScoutError as refused:
        return refused.status_code, ErrorResponse(detail=str(refused))
    return view(request.user, fleet)
