"""GET /market/seeding/orders"""

from ninja import Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import community_denied
from market.endpoints.seeding.schemas import Haul, SeedingQuoteResponse
from market.helpers.seeding.markets import (
    MARKET_STAGING,
    MarketKey,
    seeding_location_or_404,
)
from market.helpers.seeding.orders import seeding_orders


class SeedingOrderLine(Schema):
    type_id: int | None = None
    fitting_id: int | None = None
    name: str
    icon_type_id: int
    quantity: int


class SeedingOrder(Schema):
    id: int
    is_mine: bool
    # 0 when the pilot has no main character.
    character_id: int
    character_name: str
    expires_at: str
    lines: list[SeedingOrderLine]
    # The viewer's own order only.
    haul: Haul | None = None
    quote: SeedingQuoteResponse | None = None


PATH = "/seeding/orders"
METHOD = "get"
ROUTE_SPEC = {
    "description": (
        "Who is bringing what: orders on their way, the viewer's own "
        "first. Only its owner sees an order's ISK."
    ),
    "auth": AuthBearer(),
    "response": {200: list[SeedingOrder], 403: ErrorResponse},
}


def get_seeding_orders(request, market: MarketKey = MARKET_STAGING):
    denied = community_denied(request.user)
    if denied:
        return denied
    location = seeding_location_or_404(market, request.user)
    return 200, seeding_orders(location, request.user)
