"""GET /{order_id}/supply - minerals and PI the order needs (public)."""

from app.errors import ErrorResponse
from industry.endpoints.orders.schemas import (
    OrderMaterialNeedResponse,
    OrderSupplyResponse,
)
from industry.helpers.order_supply import MaterialNeed, order_supply
from industry.models import IndustryOrder

PATH = "{int:order_id}/supply"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Minerals and PI an order needs, and what buyback has of each",
    "response": {
        200: OrderSupplyResponse,
        404: ErrorResponse,
    },
}


def _need_to_response(need: MaterialNeed) -> OrderMaterialNeedResponse:
    return OrderMaterialNeedResponse(
        eve_type_id=need.eve_type_id,
        eve_type_name=need.eve_type_name,
        needed=need.needed,
        in_buyback=need.in_buyback,
    )


def get_order_supply(request, order_id: int):
    order = (
        IndustryOrder.objects.filter(pk=order_id)
        .prefetch_related("items__eve_type")
        .first()
    )
    if order is None:
        return 404, ErrorResponse(detail=f"Order {order_id} not found.")
    supply = order_supply(order)
    return 200, OrderSupplyResponse(
        minerals=[_need_to_response(need) for need in supply.minerals],
        pi=[_need_to_response(need) for need in supply.pi],
        missing=supply.missing,
    )
