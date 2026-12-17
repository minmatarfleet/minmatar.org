"""GET /window/weapon-fittings — catalog fittings the FC Weapon Timer offers."""

from authentication import AuthBearer

from fleets.endpoints.helpers import etag_json_response
from fleets.endpoints.schemas import WeaponFittingsResponse
from fleets.helpers.weapon_fittings import weapon_fittings

PATH = "/window/weapon-fittings"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: WeaponFittingsResponse, 304: None},
    "description": (
        "Every fitting in the catalog that has a weapon, by hull class then "
        "name, for the desktop FC Weapon Timer's fit picker. Names the fit, "
        "its hull and its weapon; the ammo and ranges of one fitting are "
        "at /window/weapon-fittings/{fitting_id}. Sends an ETag; a matching "
        "If-None-Match gets 304."
    ),
}


def get_weapon_fittings(request):
    return etag_json_response(
        request, WeaponFittingsResponse(fittings=weapon_fittings())
    )
