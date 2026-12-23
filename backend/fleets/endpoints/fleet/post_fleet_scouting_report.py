"""POST /{fleet_id}/scouting/{request_id}/reports: send Local to the FC."""

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from authentication import AuthBearer

from fleets.endpoints.fleet.scouting_access import scouted_fleet
from fleets.endpoints.fleet.scouting_schemas import (
    FleetScoutingReportRequest,
    FleetScoutingResponse,
)
from fleets.helpers import scouting
from fleets.helpers.scouting_view import view

PATH = "/{fleet_id}/scouting/{request_id}/reports"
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
    "description": "Send what the scout sees in Local. The FC gets a Discord DM.",
}


def post_fleet_scouting_report(
    request,
    fleet_id: int,
    request_id: int,
    payload: FleetScoutingReportRequest,
):
    fleet, error = scouted_fleet(request, fleet_id)
    if error:
        return error
    try:
        scouting.report(
            request.user,
            fleet,
            request_id,
            local=payload.local,
            system=payload.system,
            note=payload.note,
            nobody=payload.nobody,
        )
    except scouting.ScoutError as refused:
        return refused.status_code, ErrorResponse(detail=str(refused))
    return view(request.user, fleet)
