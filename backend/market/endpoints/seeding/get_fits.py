"""GET /market/seeding/fits"""

from ninja import Router, Schema

from authentication import AuthLenient
from market.endpoints.seeding.schemas import SeedingFit
from market.helpers.seeding.fits import seeding_fits
from market.helpers.seeding.markets import (
    MARKET_STAGING,
    MarketKey,
    seeding_location_or_404,
)

router = Router(tags=["Market"])


class SeedingFitsResponse(Schema):
    location_name: str
    synced_at: str | None = None
    fits: list[SeedingFit]


@router.get(
    "/seeding/fits",
    description=(
        "Fits we want on contract, have up, or sold in a year, the most "
        "ISK sold in 30 days first."
    ),
    auth=AuthLenient(),
    response=SeedingFitsResponse,
)
def get_seeding_fits(request, market: MarketKey = MARKET_STAGING):
    return seeding_fits(seeding_location_or_404(market, request.user))
