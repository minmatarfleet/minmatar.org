"""GET /market/ship-orders/supply - what the pilot supplies, and could."""

from market.endpoints.ship_orders.common import AUTH, RESPONSES, denied
from market.ship_orders.state import ShipOrderSupply, supply

PATH = "/ship-orders/supply"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Orders the pilot supplies, and open ones",
    "auth": AUTH,
    "response": {200: ShipOrderSupply, **RESPONSES},
}


def get_ship_orders_supply(request):
    if refusal := denied(request.user):
        return refusal
    return 200, supply(request.user)
