"""GET /market/seeding/items"""

from ninja import Router, Schema

from authentication import AuthLenient
from market.endpoints.seeding.schemas import SeedingItem
from market.helpers.seeding.items import rows_for_types, seeding_items
from market.helpers.seeding.markets import (
    MARKET_STAGING,
    MarketKey,
    seeding_location_or_404,
)

router = Router(tags=["Market"])


class SeedingItemsResponse(Schema):
    location_name: str
    synced_at: str | None = None
    items: list[SeedingItem]


@router.get(
    "/seeding/items",
    description=(
        "Every item our fits use, the most ISK sold in 30 days first. "
        "``item`` adds one more type by id, on the list or not."
    ),
    auth=AuthLenient(),
    response=SeedingItemsResponse,
)
def get_seeding_items(
    request, market: MarketKey = MARKET_STAGING, item: int | None = None
):
    location = seeding_location_or_404(market, request.user)
    payload = seeding_items(location)
    if item is None or any(row["type_id"] == item for row in payload["items"]):
        return payload
    extra = rows_for_types(location, {item})
    return {**payload, "items": [*extra.values(), *payload["items"]]}
