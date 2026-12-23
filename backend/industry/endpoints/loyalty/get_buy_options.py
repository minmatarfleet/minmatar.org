"""GET /buy-options - ships, LP we have and where it can go, for Buy LP."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.loyalty.schemas import (
    LoyaltyBuyOptionsResponse,
    LoyaltyPurchaseDestination,
    LoyaltyShipOffer,
)
from industry.helpers.lp_purchases import (
    currencies_for_sale,
    destinations,
    has_discord,
    lp_available,
    lp_per_day,
    needs_ticket,
    ship_offers,
)

PATH = "/buy-options"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "What the signed-in pilot can buy with one LP currency",
    "auth": AuthBearer(),
    "response": {200: LoyaltyBuyOptionsResponse, 404: ErrorResponse},
}


def get_buy_options(request, loyalty_point_id: int):
    currency = currencies_for_sale().filter(pk=loyalty_point_id).first()
    if currency is None:
        return 404, ErrorResponse(detail="We aren't selling this LP.")
    corporations, characters = destinations(request.user)
    available = lp_available(currency)
    return 200, LoyaltyBuyOptionsResponse(
        ships=[
            LoyaltyShipOffer(
                type_id=ship.type_id,
                name=ship.name,
                lp_cost=ship.lp_cost,
                isk_cost=ship.isk_cost,
            )
            for ship in ship_offers(currency)
        ],
        lp_today=None if available is None else max(0, available),
        lp_owed=max(0, -(available or 0)),
        lp_per_day=lp_per_day(currency),
        corporations=[
            LoyaltyPurchaseDestination(id=pk, name=name)
            for pk, name in corporations
        ],
        characters=[
            LoyaltyPurchaseDestination(id=pk, name=name)
            for pk, name in characters
        ],
        needs_ticket=needs_ticket(request.user, currency),
        has_discord=has_discord(request.user),
    )
