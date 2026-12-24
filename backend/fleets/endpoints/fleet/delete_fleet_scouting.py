"""DELETE /{fleet_id}/scouting/{request_id}: take a request back."""

from app.errors import ErrorResponse
from authentication import AuthBearer

from fleets.endpoints.fleet.scouting_access import scouted_fleet
from fleets.endpoints.fleet.scouting_schemas import (
    FleetScoutingResponse,
)
from fleets.helpers import scouting
from fleets.helpers.scouting_view import view

PATH = "/{fleet_id}/scouting/{request_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        400: ErrorResponse,
        403: ErrorResponse | None,
        404: ErrorResponse | None,
        409: ErrorResponse,
        200: FleetScoutingResponse,
    },
    "description": "Take back a request nobody has reported on.",
}


def delete_fleet_scouting(request, fleet_id: int, request_id: int):
    fleet, error = scouted_fleet(request, fleet_id)
    if error:
        return error
    try:
        scouting.take_back(request.user, fleet, request_id)
    except scouting.ScoutError as refused:
        return refused.status_code, ErrorResponse(detail=str(refused))
    return view(request.user, fleet)
