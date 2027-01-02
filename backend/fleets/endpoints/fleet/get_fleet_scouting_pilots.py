"""GET /{fleet_id}/scouting/{request_id}/pilots: everyone in Local,
or the capital pilots when those were asked for."""

from authentication import AuthBearer

from fleets.endpoints.fleet.scouting_access import scouted_fleet
from fleets.endpoints.fleet.scouting_schemas import FleetScoutedPilotsResponse
from fleets.helpers.scouting_options import sees_capitals
from fleets.models import EveFleetScoutReport

PATH = "/{fleet_id}/scouting/{request_id}/pilots"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {403: None, 404: None, 200: FleetScoutedPilotsResponse},
    "description": "Every pilot in the newest report on a request.",
}


def get_fleet_scouting_pilots(request, fleet_id: int, request_id: int):
    fleet, error = scouted_fleet(request, fleet_id)
    if error:
        return error
    report = (
        EveFleetScoutReport.objects.filter(
            request__eve_fleet=fleet, request_id=request_id
        )
        .select_related("request")
        .last()
    )
    if report is None:
        return 404, None
    counted = report.request.count_capitals
    if counted and not sees_capitals(request.user):
        return 404, None
    return {
        "name": report.system_name,
        "created_at": report.created_at,
        "count_capitals": counted,
        "pilots": (report.capitals or []) if counted else report.characters,
    }
