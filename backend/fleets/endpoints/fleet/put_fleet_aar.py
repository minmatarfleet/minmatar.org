"""PUT /{fleet_id}/aar — save the report, and post it."""

from app.errors import ErrorResponse
from authentication import AuthBearer

from fleets.endpoints.fleet.aar_access import writable_fleet
from fleets.endpoints.schemas import FleetAarRequest, FleetAarResponse
from fleets.helpers import aar as reports

PATH = "/{fleet_id}/aar"
METHOD = "put"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: FleetAarResponse,
        400: ErrorResponse,
        403: None,
        404: None,
    },
    "description": (
        "Save the after action report. With post it shows on the fleet and "
        "the bot starts its #aars thread, or edits the one it has. Fleet "
        "managers only, once the fleet is over."
    ),
}


def put_fleet_aar(request, fleet_id: int, payload: FleetAarRequest):
    fleet, error = writable_fleet(request, fleet_id)
    if error:
        return error
    try:
        aar = reports.save(
            fleet, request.user, payload.model_dump(), post=payload.post
        )
    except reports.AarError as problem:
        return 400, {"detail": str(problem)}
    return reports.response(aar, can_edit=True)
