"""GET /{fleet_id}/media: what the fleet's pilots shared."""

from authentication import AuthBearer

from fleets.endpoints.fleet.aar_access import readable_fleet
from fleets.endpoints.fleet.media_schemas import FleetMediaResponse
from fleets.endpoints.helpers import _fleet_manager
from fleets.helpers import media

PATH = "/{fleet_id}/media"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: FleetMediaResponse, 403: None, 404: None},
    "description": (
        "Videos and screenshots shared from the fleet, how many combat "
        "logs, and what the viewer has shared, for anyone who can see "
        "the fleet."
    ),
}


def get_fleet_media(request, fleet_id: int):
    fleet, error = readable_fleet(request, fleet_id)
    if error:
        return error
    return media.response(
        fleet, request.user, manages=_fleet_manager(request, fleet)
    )
