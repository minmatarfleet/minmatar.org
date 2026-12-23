"""GET /purchases - orders the LP team still has to fill, oldest first."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.loyalty.auth_helpers import can_manage_buyback
from industry.endpoints.loyalty.purchase_common import (
    purchase_response,
    purchases,
)
from industry.endpoints.loyalty.schemas import LoyaltyPurchaseResponse
from industry.models import IndustryLoyaltyPointPurchase

PATH = "/purchases"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Open orders from pilots buying LP (LP team)",
    "auth": AuthBearer(),
    "response": {200: List[LoyaltyPurchaseResponse], 403: ErrorResponse},
}


def get_purchases(request):
    if not can_manage_buyback(request.user):
        return 403, ErrorResponse(detail="feature_denied")
    return 200, [
        purchase_response(purchase)
        for purchase in purchases()
        .filter(status__in=IndustryLoyaltyPointPurchase.OPEN_STATUSES)
        .order_by("id")
    ]
