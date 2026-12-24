"""GET /market/ship-orders/mine - the pilot's own orders."""

from market.endpoints.ship_orders.common import AUTH, RESPONSES, denied
from market.ship_orders.state import MyShipOrders, my_orders

PATH = "/ship-orders/mine"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "The pilot's live ship orders",
    "auth": AUTH,
    "response": {200: MyShipOrders, **RESPONSES},
}


def get_ship_orders_mine(request):
    if refusal := denied(request.user):
        return refusal
    return 200, my_orders(request.user)
