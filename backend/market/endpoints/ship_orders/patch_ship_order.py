"""PATCH /market/ship-orders/{order_id} - a supplier takes or moves it on."""

from typing import Literal

from pydantic import BaseModel

from market.endpoints.ship_orders.common import (
    AUTH,
    RESPONSES,
    denied,
    refused,
)
from market.ship_orders import service
from market.ship_orders.state import ShipOrderSupply, supply

PATH = "/ship-orders/{int:order_id}"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Take a ship order, mark a step, or give it back",
    "auth": AUTH,
    "response": {200: ShipOrderSupply, **RESPONSES},
}


class SupplierAction(BaseModel):
    action: Literal["take", "bought", "sent", "give_back"]


def patch_ship_order(request, order_id: int, payload: SupplierAction):
    if refusal := denied(request.user):
        return refusal
    try:
        if payload.action == "take":
            service.take(request.user, order_id)
        elif payload.action == "give_back":
            service.give_back(request.user, order_id)
        else:
            service.mark(request.user, order_id, payload.action)
    except service.ShipOrderError as exc:
        return refused(exc)
    return 200, supply(request.user)
