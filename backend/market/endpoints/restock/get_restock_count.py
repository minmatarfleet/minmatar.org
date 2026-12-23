"""GET /market/restock/count"""

from ninja import Router, Schema
from ninja.errors import HttpError

from market.helpers.restock import restock_location
from market.helpers.seeding.count import seeding_count

router = Router(tags=["Market"])


class RestockCountResponse(Schema):
    location_id: int
    location_name: str
    items: int
    ships: int


@router.get(
    "/restock/count",
    description=(
        "How many items and ships are worth bringing, as the Basic lists on "
        "Market seeding show them. Ships are fits with none on contract that "
        "sold in the last 30 days. Without location_id: the first "
        "market-active location."
    ),
    response=RestockCountResponse,
)
def get_restock_count(request, location_id: int | None = None):
    location = restock_location(location_id)
    if location is None:
        raise HttpError(404, "Location not found or not market-active")
    return seeding_count(location)
