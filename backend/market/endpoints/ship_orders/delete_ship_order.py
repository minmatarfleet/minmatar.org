"""DELETE /market/ship-orders/{order_id} - the buyer cancels."""

from market.endpoints.ship_orders.common import (
    AUTH,
    RESPONSES,
    denied,
    refused,
)
from market.ship_orders import service
from market.ship_orders.state import MyShipOrders, my_orders

PATH = "/ship-orders/{int:order_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Cancel a ship order",
    "auth": AUTH,
    "response": {200: MyShipOrders, **RESPONSES},
}


def delete_ship_order(request, order_id: int):
    if refusal := denied(request.user):
        return refusal
    try:
        service.cancel(request.user, order_id)
    except service.ShipOrderError as exc:
        return refused(exc)
    return 200, my_orders(request.user)
