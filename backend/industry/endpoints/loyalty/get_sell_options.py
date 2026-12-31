"""GET /sell-options - the corporations whose LP the pilot can sell."""

from authentication import AuthBearer
from industry.endpoints.loyalty.schemas import (
    LoyaltyPurchaseDestination,
    LoyaltySellOptionsResponse,
)
from industry.helpers.lp_purchases import destinations

PATH = "/sell-options"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Corporations the signed-in pilot can sell LP from",
    "auth": AuthBearer(),
    "response": {200: LoyaltySellOptionsResponse},
}


def get_sell_options(request):
    corporations, _ = destinations(request.user)
    return LoyaltySellOptionsResponse(
        corporations=[
            LoyaltyPurchaseDestination(id=pk, name=name)
            for pk, name in corporations
        ]
    )
