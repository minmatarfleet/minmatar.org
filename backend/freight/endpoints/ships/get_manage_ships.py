"""GET /freight/manage/ships - the Ship haulers settings."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from freight.endpoints.manage.common import can_manage, forbidden
from freight.ships.overview import ShipHaulingOverview, overview

PATH = "/manage/ships"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Ship haulers, offers to check and limits",
    "auth": AuthBearer(),
    "response": {200: ShipHaulingOverview, 403: ErrorResponse},
}


def get_manage_ships(request):
    if not can_manage(request.user):
        return forbidden()
    return 200, overview()
