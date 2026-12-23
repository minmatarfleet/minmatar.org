"""Ships selling at our staging market that are worth building.

The build planner opens on these. Each one costs a full profit look-up, so
Celery works them out and a request only reads the cache.
"""

from __future__ import annotations

from datetime import timedelta

from django.db.models import DecimalField, F, Sum
from django.utils import timezone

from app.cache import CachedRollup
from industry.helpers.build_planner import CATEGORY_SHIP
from industry.helpers.build_options import ItemChoice
from industry.helpers.build_profit import SALES_DAYS, build_profit
from market.helpers.restock import restock_location
from market.models import EveMarketInferredSale

# Ships looked at, by what they sold for in all, and how many are shown.
CANDIDATES = 12
SHOWN = 3
TTL_SECONDS = 6 * 60 * 60


def _best_sellers() -> list[int]:
    location = restock_location()
    if location is None:
        return []
    return list(
        EveMarketInferredSale.objects.filter(
            location=location,
            item__eve_group__eve_category_id=CATEGORY_SHIP,
            inferred_at__gte=timezone.now() - timedelta(days=SALES_DAYS),
        )
        .order_by()
        .values("item_id")
        .annotate(
            isk=Sum(
                F("quantity") * F("price"),
                output_field=DecimalField(max_digits=40, decimal_places=2),
            )
        )
        .order_by("-isk", "item_id")
        .values_list("item_id", flat=True)[:CANDIDATES]
    )


def _idea(type_id: int) -> dict | None:
    """The ship at its best location, or None when it isn't worth making."""
    try:
        result = build_profit(ItemChoice(type_id))
    except LookupError:
        return None
    best = next(iter(result["locations"]), None)
    market = result["market"]
    if (
        best is None
        or best["unpriced"]
        or not market["sold"]
        or (best["profit_isk"] or 0) <= 0
    ):
        return None
    return {
        "type_id": type_id,
        "name": result["name"],
        "profit_each_isk": best["profit_isk"] // result["quantity"],
        "margin_percent": best["margin_percent"],
        "sold": market["sold"],
        "market_name": market["system_name"],
    }


def compute_build_ideas() -> list[dict]:
    """The ships that would earn the most from a month of sales."""
    ideas = [idea for tid in _best_sellers() if (idea := _idea(tid))]
    ideas.sort(key=lambda row: (-row["profit_each_isk"] * row["sold"]))
    return ideas[:SHOWN]


def refresh_build_ideas() -> int:
    ideas = compute_build_ideas()
    IDEAS.store(ideas)
    return len(ideas)


def build_ideas() -> list[dict]:
    """The cached ideas; none while the first refresh is on its way."""
    return IDEAS.get_or_queue() or []


def _queue_refresh(**_params) -> None:
    # Imported here: the task module imports this helper.
    from industry.tasks import (  # pylint: disable=import-outside-toplevel
        refresh_build_ideas_task,
    )

    refresh_build_ideas_task.delay()


IDEAS = CachedRollup(
    key="industry:build_ideas:v1",
    ttl=TTL_SECONDS,
    lock_key="industry:build_ideas:computing",
    lock_ttl=10 * 60,
    enqueue=_queue_refresh,
)
