"""GET /purchases/mine - the signed-in pilot's own orders, newest first."""

from typing import List

from authentication import AuthBearer
from industry.endpoints.loyalty.purchase_common import (
    purchase_response,
    purchases,
)
from industry.endpoints.loyalty.schemas import LoyaltyPurchaseResponse

PATH = "/purchases/mine"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Your orders to buy LP or blueprints",
    "auth": AuthBearer(),
    "response": {200: List[LoyaltyPurchaseResponse]},
}

MAX_ROWS = 50


def get_my_purchases(request):
    return [
        purchase_response(purchase)
        for purchase in purchases()
        .filter(buyer=request.user)
        .order_by("-id")[:MAX_ROWS]
    ]
