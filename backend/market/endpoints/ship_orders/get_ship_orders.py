"""GET /market/ship-orders - what can be ordered, and where to."""

from market.endpoints.ship_orders.common import AUTH, RESPONSES, denied
from market.ship_orders.state import ShipOrderCatalog, catalog

PATH = "/ship-orders"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Doctrine fits that can be ordered to a place, with prices",
    "auth": AUTH,
    "response": {200: ShipOrderCatalog, **RESPONSES},
}


def get_ship_orders(request, destination_id: int | None = None):
    if refusal := denied(request.user):
        return refusal
    return 200, catalog(request.user, destination_id)
