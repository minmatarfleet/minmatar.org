"""GET /orders/mine - the signed-in pilot's own sell orders, newest first."""

from typing import List

from authentication import AuthBearer
from industry.endpoints.loyalty.schemas import LoyaltyMarketOrderResponse
from industry.endpoints.loyalty.serialization import (
    market_order_response,
    order_context,
)
from industry.models import IndustryLoyaltyPointMarketOrder

PATH = "/orders/mine"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Your orders to sell LP",
    "auth": AuthBearer(),
    "response": {200: List[LoyaltyMarketOrderResponse]},
}

MAX_ROWS = 50


def get_my_orders(request):
    orders = list(
        IndustryLoyaltyPointMarketOrder.objects.select_related(
            "loyalty_point", "created_by", "claimed_by"
        )
        .prefetch_related("claims__claimed_by")
        .filter(
            created_by=request.user,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
        )
        .order_by("-id")[:MAX_ROWS]
    )
    context = order_context(orders)
    return [market_order_response(order, context) for order in orders]
