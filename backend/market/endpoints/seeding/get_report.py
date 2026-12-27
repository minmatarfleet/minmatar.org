"""GET /market/seeding/report"""

from ninja import Router, Schema

from authentication import AuthLenient
from market.helpers.seeding.markets import (
    MARKET_STAGING,
    MarketKey,
    seeding_location_or_404,
)
from market.helpers.seeding.report import seeding_report

router = Router(tags=["Market"])


class SeedingReportDay(Schema):
    date: str
    isk: int
    # We checked the market less often than usual, so sales are missing.
    missing_data: bool


class SeedingReportType(Schema):
    item_type: str
    isk: int


class SeedingReportItem(Schema):
    type_id: int
    item_name: str
    isk: int


class SeedingReportResponse(Schema):
    location_name: str
    isk: int
    markup: int | None = None
    days: list[SeedingReportDay]
    by_type: list[SeedingReportType]
    top_items: list[SeedingReportItem]


@router.get(
    "/seeding/report",
    description="What sold on sell orders in the last 30 full days.",
    auth=AuthLenient(),
    response=SeedingReportResponse,
)
def get_seeding_report(request, market: MarketKey = MARKET_STAGING):
    return seeding_report(seeding_location_or_404(market, request.user))
