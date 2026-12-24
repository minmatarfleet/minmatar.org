"""GET /{order_id}/lp-needs - LP the navy blueprints cost, and offers (public)."""

from typing import List

from app.errors import ErrorResponse
from industry.endpoints.orders.schemas import (
    OrderLpNeedResponse,
    OrderLpShipResponse,
)
from industry.endpoints.orders.serialization import lp_offer_to_response
from industry.helpers.order_supply import order_lp_needs
from industry.models import IndustryOrder

PATH = "{int:order_id}/lp-needs"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Loyalty points an order needs, and who offered how much",
    "response": {
        200: List[OrderLpNeedResponse],
        404: ErrorResponse,
    },
}


def get_order_lp_needs(request, order_id: int):
    order = IndustryOrder.objects.filter(pk=order_id).first()
    if order is None:
        return 404, ErrorResponse(detail=f"Order {order_id} not found.")
    return 200, [
        OrderLpNeedResponse(
            corporation_id=need.corporation_id,
            corporation_name=need.corporation_name,
            needed=need.needed,
            offered=need.offered,
            ships=[
                OrderLpShipResponse(
                    eve_type_id=type_id, eve_type_name=name, quantity=quantity
                )
                for type_id, name, quantity in need.ships
            ],
            offers=[lp_offer_to_response(offer) for offer in need.offers],
        )
        for need in order_lp_needs(order)
    ]
