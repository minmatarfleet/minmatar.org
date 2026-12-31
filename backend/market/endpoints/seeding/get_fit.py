"""GET /market/seeding/fits/{fitting_id}"""

from ninja import Router, Schema
from ninja.errors import HttpError

from app.errors import ErrorResponse
from authentication import AuthLenient
from market.endpoints.seeding.schemas import Chance, SeedingFit
from market.helpers.contract_access import contracts_denied
from market.helpers.seeding.fits import seeding_fit_detail
from market.helpers.seeding.markets import (
    MARKET_STAGING,
    MarketKey,
    seeding_location_or_404,
)

router = Router(tags=["Market"])


class SeedingFitPart(Schema):
    type_id: int
    item_name: str
    quantity: int


class SeedingSeller(Schema):
    entity_id: int
    # "character", "corporation", or empty when we don't know the seller.
    entity_type: str
    name: str
    contracts: int


class SeedingFitDetail(SeedingFit):
    # The market's system: "Amamake".
    location_name: str
    sold_7d: int
    sold_90d: int
    sold_365d: int
    cheapest: int | None = None
    usual_price: int | None = None
    # The whole fit in Jita. Null: a part has no price.
    jita_price: int | None = None
    chance: Chance
    parts: list[SeedingFitPart]
    sellers: list[SeedingSeller]


@router.get(
    "/seeding/fits/{int:fitting_id}",
    description="One fit: what sold, what is in it, and who sells it.",
    auth=AuthLenient(),
    response={200: SeedingFitDetail, 403: ErrorResponse},
)
def get_seeding_fit(
    request, fitting_id: int, market: MarketKey = MARKET_STAGING
):
    denied = contracts_denied(request.user)
    if denied:
        return denied
    location = seeding_location_or_404(market, request.user)
    detail = seeding_fit_detail(location, fitting_id)
    if detail is None:
        raise HttpError(404, "Fit not found")
    return 200, {**detail, "location_name": location.solar_system_name}
