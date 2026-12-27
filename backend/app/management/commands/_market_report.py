"""What sold in Amamake in November 2026, for the economic report's list of
items (#3991): the types Market seeding made, sold at the market the report
names. Everything is invented."""

from datetime import datetime, timezone

from eveonline.models import EveLocation
from market.models import EveMarketInferredSale, EveMarketItemHistory

# LOCATION_ID in frontend/app/src/data/amamake-market/yc128-08-boards.ts
REPORT_LOCATION_ID = 1022167642188


def seed_market_report() -> None:
    location = EveLocation.objects.create(
        location_id=REPORT_LOCATION_ID,
        location_name="Amamake - E2E Report Market",
        short_name="E2E Report Market",
        solar_system_id=30002537,
        solar_system_name="Amamake",
        is_structure=True,
        audience=EveLocation.AUDIENCE_PUBLIC,
    )
    prices = EveMarketItemHistory.objects.order_by("item_id").values_list(
        "item_id", "average"
    )
    EveMarketInferredSale.objects.bulk_create(
        EveMarketInferredSale(
            location=location,
            item_id=item_id,
            quantity=100 * (number + 1),
            price=average,
            inferred_at=datetime(2026, 11, 4, 18, tzinfo=timezone.utc),
            reason=EveMarketInferredSale.REASON_PARTIAL_FILL,
        )
        for number, (item_id, average) in enumerate(prices)
    )
