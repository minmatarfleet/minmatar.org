"""POST /market/seeding/orders"""

from ninja import Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import community_denied
from market.endpoints.seeding.schemas import Haul, SeedingLine
from market.helpers.contract_access import fit_lines_denied
from market.helpers.seeding.markets import (
    MARKET_STAGING,
    MarketKey,
    seeding_location_or_404,
)
from market.helpers.seeding.orders import save_seeding_order


class SaveSeedingOrderRequest(Schema):
    market: MarketKey = MARKET_STAGING
    haul: Haul = "freight"
    lines: list[SeedingLine]


class SaveSeedingOrderResponse(Schema):
    id: int


PATH = "/seeding/orders"
METHOD = "post"
ROUTE_SPEC = {
    "description": (
        "Save the pilot's seeding order. They have one on its way per "
        "market: saving again replaces its lines and restarts its 3 days."
    ),
    "auth": AuthBearer(),
    "response": {200: SaveSeedingOrderResponse, 403: ErrorResponse},
}


def post_seeding_order(request, payload: SaveSeedingOrderRequest):
    denied = community_denied(request.user) or fit_lines_denied(
        request.user, payload.lines
    )
    if denied:
        return denied
    order_id = save_seeding_order(
        seeding_location_or_404(payload.market, request.user),
        request.user,
        [line.dict() for line in payload.lines],
        payload.haul,
    )
    return 200, {"id": order_id}
