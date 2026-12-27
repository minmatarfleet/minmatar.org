"""GET /market/seeding/items/{type_id}"""

from ninja import Router, Schema
from ninja.errors import HttpError

from authentication import AuthLenient
from market.endpoints.seeding.schemas import Chance, SeedingItem
from market.helpers.seeding.items import seeding_item_detail
from market.helpers.seeding.markets import (
    MARKET_STAGING,
    MarketKey,
    seeding_location_or_404,
)

router = Router(tags=["Market"])


class SeedingUsedOn(Schema):
    fitting_id: int
    fitting_name: str
    ship_id: int


class SeedingPriceLevel(Schema):
    price: int
    units: int


class SeedingItemDetail(SeedingItem):
    # The market's system: "Amamake".
    location_name: str
    sold_3d: int
    sold_7d: int
    sold_30d: int
    sold_90d: int
    cheapest: int | None = None
    jita_price: int | None = None
    # Of selling one day of sales more than is here.
    chance: Chance
    # Units sold in each of the last 12 weeks, the last 7 days first.
    weeks: list[int]
    on_sale: list[SeedingPriceLevel]
    used_on: list[SeedingUsedOn]


@router.get(
    "/seeding/items/{int:type_id}",
    description="One item: what sold, what is on sale here, and its fits.",
    auth=AuthLenient(),
    response=SeedingItemDetail,
)
def get_seeding_item(
    request, type_id: int, market: MarketKey = MARKET_STAGING
):
    location = seeding_location_or_404(market, request.user)
    detail = seeding_item_detail(location, type_id)
    if detail is None:
        raise HttpError(404, "Item not found")
    return {**detail, "location_name": location.solar_system_name}
