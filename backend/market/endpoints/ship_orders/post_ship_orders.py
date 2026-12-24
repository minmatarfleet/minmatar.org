"""POST /market/ship-orders - order ships to a place."""

from collections import Counter

from pydantic import BaseModel, Field

from market.endpoints.ship_orders.common import (
    AUTH,
    RESPONSES,
    denied,
    refused,
)
from market.ship_orders import service
from market.ship_orders.state import MyShipOrders, my_orders

PATH = "/ship-orders"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Order ships",
    "description": (
        "``price`` is the total the pilot saw. If the order costs more by "
        "now it is refused with the new price."
    ),
    "auth": AUTH,
    "response": {200: MyShipOrders, **RESPONSES},
}


class OrderedShip(BaseModel):
    fitting_id: int
    quantity: int = Field(ge=1, le=service.MAX_SHIPS)


class PlaceShipOrder(BaseModel):
    destination_id: int
    ships: list[OrderedShip] = Field(
        min_length=1, max_length=service.MAX_SHIPS
    )
    price: int


def post_ship_orders(request, payload: PlaceShipOrder):
    if refusal := denied(request.user):
        return refusal
    lines: Counter = Counter()
    for ship in payload.ships:
        lines[ship.fitting_id] += ship.quantity
    try:
        service.place(
            request.user, payload.destination_id, dict(lines), payload.price
        )
    except service.ShipOrderError as exc:
        return refused(exc)
    return 200, my_orders(request.user)
