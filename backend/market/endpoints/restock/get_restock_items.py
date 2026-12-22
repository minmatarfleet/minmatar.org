"""GET /market/restock/items"""

from ninja import Router, Schema
from ninja.errors import HttpError

from market.helpers.restock import restock_items, restock_location

router = Router(tags=["Market"])


class RestockItem(Schema):
    type_id: int
    item_name: str
    item_type: str
    bring: int
    slow_week: int
    busy_week: int
    sold_7d: int
    listed: int
    days_left: int | None = None
    times_jita: float | None = None
    sells_for: int
    used_on: list[str]


class RestockItemsResponse(Schema):
    location_id: int
    location_name: str
    synced_at: str | None = None
    items: list[RestockItem]


@router.get(
    "/restock/items",
    description=(
        "Items our fits use that are running out, and how many to bring. "
        "every_item=true adds the items that need no restock (bring 0). "
        "Without location_id: the first market-active location."
    ),
    response=RestockItemsResponse,
)
def get_restock_items(
    request, location_id: int | None = None, every_item: bool = False
):
    location = restock_location(location_id)
    if location is None:
        raise HttpError(404, "Location not found or not market-active")
    payload = restock_items(location)
    if every_item:
        return payload
    return {
        **payload,
        "items": [row for row in payload["items"] if row["bring"] > 0],
    }
