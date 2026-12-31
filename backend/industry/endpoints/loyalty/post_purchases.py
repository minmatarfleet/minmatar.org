"""POST /purchases - buy LP, or blueprints bought with it."""

from collections import Counter

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from authentication import AuthBearer
from industry.endpoints.loyalty.purchase_common import (
    purchase_response,
    purchases,
)
from industry.endpoints.loyalty.schemas import (
    CreateLoyaltyPurchaseRequest,
    LoyaltyPurchaseResponse,
)
from industry.helpers.lp_purchases import (
    LpPurchaseError,
    create_purchase,
    destinations,
)

PATH = "/purchases"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Order LP or blueprints",
    "auth": AuthBearer(),
    # An order can open a Discord thread and ping the LP team.
    "throttle": [CallerRateThrottle("20/h", scope="lp-purchase")],
    "response": {201: LoyaltyPurchaseResponse, 409: ErrorResponse},
}


def post_purchases(request, payload: CreateLoyaltyPurchaseRequest):
    items: Counter[int] = Counter()
    for item in payload.items:
        if item.quantity <= 0:
            return 409, ErrorResponse(detail="Pick at least 1 of each ship.")
        items[item.type_id] += item.quantity
    # Caches the corporation names, so EVE isn't asked while the order holds
    # its lock.
    destinations(request.user)
    try:
        purchase = create_purchase(
            request.user,
            payload.loyalty_point_id,
            delivery=payload.delivery,
            quantity=payload.quantity,
            items=dict(items),
            send_to_id=payload.send_to_id,
            expected_total_isk=payload.total_isk,
        )
    except LpPurchaseError as exc:
        return 409, ErrorResponse(detail=str(exc))
    return 201, purchase_response(purchases().get(pk=purchase.pk))
