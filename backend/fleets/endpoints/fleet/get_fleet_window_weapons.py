"""GET /{fleet_id}/window/weapons — the FC Weapon Timer's doctrine fits."""

from authentication import AuthBearer

from fleets.endpoints.helpers import _fleet_authorized, etag_json_response
from fleets.endpoints.schemas import FleetWindowWeaponsResponse
from fleets.helpers.fleet_window import fleet_weapons, is_window_fc
from fleets.models import EveFleet

PATH = "/{fleet_id}/window/weapons"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: FleetWindowWeaponsResponse,
        304: None,
        403: None,
        404: None,
    },
    "description": (
        "Every fit in the fleet's composition that has a weapon, mainline "
        "first, with its ammo, reach and cycle and reload times at skills "
        "V. The desktop FC Weapon Timer reads it once when the FC turns the "
        "timer on, and again only when the fleet's fits change; the fleet "
        "window poll does not carry it. The fleet's FC only (403 for "
        "anyone else). Sends an ETag; a matching If-None-Match gets 304."
    ),
}


def get_fleet_window_weapons(request, fleet_id: int):
    fleet = EveFleet.objects.filter(id=fleet_id).first()
    if not fleet:
        return 404, None
    if not _fleet_authorized(request, fleet) or not is_window_fc(
        fleet, request.user
    ):
        return 403, None
    return etag_json_response(
        request, FleetWindowWeaponsResponse(weapons=fleet_weapons(fleet))
    )
