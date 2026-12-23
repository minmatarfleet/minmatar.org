"""GET /{fleet_id}/scouting: the Scouting tab."""

from authentication import AuthBearer

from fleets.endpoints.fleet.scouting_access import scouted_fleet
from fleets.endpoints.fleet.scouting_schemas import FleetScoutingResponse
from fleets.helpers.scouting_view import view

PATH = "/{fleet_id}/scouting"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {403: None, 404: None, 200: FleetScoutingResponse},
    "description": (
        "What the FC asked Recon to watch and what they found. Only for "
        "the fleet's FC, Strategic FCs and Recon."
    ),
}


def get_fleet_scouting(request, fleet_id: int):
    fleet, error = scouted_fleet(request, fleet_id)
    if error:
        return error
    return view(request.user, fleet)
