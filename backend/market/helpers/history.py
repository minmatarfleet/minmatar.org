"""Helpers for updating EVE market item history from ESI region history."""

import logging
from datetime import date as date_type
from datetime import datetime
from decimal import Decimal

from eveonline.client import EsiClient
from eveuniverse.models import EveType

from market.models import EveMarketItemHistory

logger = logging.getLogger(__name__)


DAY_FIELDS = ["average", "highest", "lowest", "order_count", "volume"]


def _save_days(region_id: int, type_id: int, days: dict[date_type, dict]):
    """Write the days that are new or changed. ESI answers with more than a
    year of them, and only the last day or two differ from what we have."""
    if not days:
        return
    stored = {
        row.date: row
        for row in EveMarketItemHistory.objects.filter(
            region_id=region_id, item_id=type_id, date__gte=min(days)
        )
    }
    new, changed = [], []
    for day, values in days.items():
        row = stored.get(day)
        if row is None:
            new.append(
                EveMarketItemHistory(
                    region_id=region_id, item_id=type_id, date=day, **values
                )
            )
        elif any(getattr(row, name) != values[name] for name in values):
            for name, value in values.items():
                setattr(row, name, value)
            changed.append(row)
    # Two tasks can fetch the same type at once: the other one's row stands.
    EveMarketItemHistory.objects.bulk_create(
        new, batch_size=500, ignore_conflicts=True
    )
    EveMarketItemHistory.objects.bulk_update(
        changed, DAY_FIELDS, batch_size=500
    )


def update_region_market_history_for_type(
    region_id: int, type_id: int
) -> tuple[int, int]:
    """
    Fetch region market history for one type from ESI and upsert EveMarketItemHistory.
    Returns (rows_updated_or_created, days_in_response).
    """
    if not EveType.objects.filter(id=type_id).exists():
        logger.info(
            "update_region_market_history_for_type region_id=%s type_id=%s — skipped, EveType does not exist",
            region_id,
            type_id,
        )
        return 0, 0

    logger.info(
        "update_region_market_history_for_type region_id=%s type_id=%s — fetching history from ESI",
        region_id,
        type_id,
    )

    client = EsiClient(None)
    response = client.get_region_market_history(region_id, type_id)
    if not response.success():
        logger.warning(
            "update_region_market_history_for_type region_id=%s type_id=%s — ESI request failed (status %s)",
            region_id,
            type_id,
            response.response_code,
        )
        return 0, 0

    entries = response.results() or []
    logger.info(
        "update_region_market_history_for_type region_id=%s type_id=%s — received %s entries from ESI",
        region_id,
        type_id,
        len(entries),
    )

    days = {}
    updated = 0
    skipped = 0
    for entry in entries:
        date_str = entry.get("date")
        if not date_str:
            skipped += 1
            continue
        try:
            date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            skipped += 1
            logger.warning(
                "update_region_market_history_for_type — invalid date: %r",
                date_str,
            )
            continue

        days[date] = {
            "average": Decimal(str(entry.get("average", 0))),
            "highest": Decimal(str(entry.get("highest", 0))),
            "lowest": Decimal(str(entry.get("lowest", 0))),
            "order_count": int(entry.get("order_count", 0)),
            "volume": int(entry.get("volume", 0)),
        }
        updated += 1
    _save_days(region_id, type_id, days)

    logger.info(
        "update_region_market_history_for_type region_id=%s type_id=%s — completed: %s upserted, %s skipped out of %s entries",
        region_id,
        type_id,
        updated,
        skipped,
        len(entries),
    )

    return updated, len(entries)
