"""GET /window/weapon-fittings/{fitting_id} — one catalog fitting's weapon."""

from authentication import AuthBearer

from fleets.endpoints.helpers import etag_json_response
from fleets.endpoints.schemas import FleetWindowWeaponResponse
from fleets.helpers.weapon_fittings import weapon_fitting

PATH = "/window/weapon-fittings/{fitting_id}"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: FleetWindowWeaponResponse, 304: None, 404: None},
    "description": (
        "The weapon of one catalog fitting and the ammo it carries, with "
        "every skill at V, in the same shape as an entry of "
        "/{fleet_id}/window/weapons. 404 when the fitting does not exist or has no "
        "weapon. Sends an ETag; a matching If-None-Match gets 304."
    ),
}


def get_weapon_fitting(request, fitting_id: int):
    weapon = weapon_fitting(fitting_id)
    if weapon is None:
        return 404, None
    return etag_json_response(request, FleetWindowWeaponResponse(**weapon))
