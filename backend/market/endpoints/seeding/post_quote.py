"""POST /market/seeding/quote"""

from ninja import Router, Schema

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import community_denied
from market.endpoints.seeding.schemas import SeedingLine, SeedingQuoteResponse
from market.helpers.contract_access import fit_lines_denied
from market.helpers.seeding.markets import (
    MARKET_STAGING,
    MarketKey,
    seeding_location_or_404,
)
from market.helpers.seeding.quote import seeding_quote

router = Router(tags=["Market"])


class SeedingQuoteRequest(Schema):
    market: MarketKey = MARKET_STAGING
    lines: list[SeedingLine]


@router.post(
    "/seeding/quote",
    description=(
        "What the picked items and fits cost in Jita, to haul, and make. "
        "A line without a quantity gets a suggestion. Saves nothing."
    ),
    auth=AuthBearer(),
    response={200: SeedingQuoteResponse, 403: ErrorResponse},
)
def post_seeding_quote(request, payload: SeedingQuoteRequest):
    denied = community_denied(request.user) or fit_lines_denied(
        request.user, payload.lines
    )
    if denied:
        return denied
    return 200, seeding_quote(
        seeding_location_or_404(payload.market, request.user),
        [line.dict() for line in payload.lines],
    )
