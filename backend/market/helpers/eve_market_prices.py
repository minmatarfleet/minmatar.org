"""Refresh CCP's average and adjusted prices (``EveMarketPrice``).

eveuniverse's own ``update_market_prices`` chains a fetch task into a write
task, and the ESI models django-esi 9 returns can't go through Celery's JSON
serializer, so every run failed (issue #3328). This fetches through our
client, which returns plain dicts, and writes in the same process.
"""

import logging

from django.utils import timezone
from eveuniverse.models import EveMarketPrice, EveType

from eveonline.client import EsiClient

logger = logging.getLogger(__name__)

BATCH_SIZE = 500


def store_eve_market_prices(rows: list) -> int:
    """Upsert one price per type the database knows. Returns rows written.

    Types ESI no longer prices keep their last price: a stale CCP average is
    a better fallback than none.
    """
    prices = {
        row["type_id"]: row for row in rows or [] if row and row.get("type_id")
    }
    known = set(
        EveType.objects.filter(id__in=prices).values_list("id", flat=True)
    )
    now = timezone.now()
    existing = EveMarketPrice.objects.filter(eve_type_id__in=known)
    to_update = []
    for price in existing:
        row = prices[price.eve_type_id]
        price.average_price = row.get("average_price")
        price.adjusted_price = row.get("adjusted_price")
        price.updated_at = now
        to_update.append(price)
    EveMarketPrice.objects.bulk_update(
        to_update,
        ["average_price", "adjusted_price", "updated_at"],
        batch_size=BATCH_SIZE,
    )
    updated_ids = {price.eve_type_id for price in to_update}
    EveMarketPrice.objects.bulk_create(
        [
            EveMarketPrice(
                eve_type_id=type_id,
                average_price=prices[type_id].get("average_price"),
                adjusted_price=prices[type_id].get("adjusted_price"),
            )
            for type_id in known - updated_ids
        ],
        batch_size=BATCH_SIZE,
    )
    return len(known)


def update_eve_market_prices() -> int:
    """Fetch every price from ESI and store it. Returns rows written."""
    response = EsiClient(None).get_market_prices()
    if not response.success() or not response.results():
        logger.warning(
            "Eve Universe market prices not updated: ESI returned %s",
            response.response_code,
        )
        return 0
    written = store_eve_market_prices(response.results())
    logger.info("Updated %d Eve Universe market prices", written)
    return written
