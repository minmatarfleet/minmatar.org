"""Which parts to buy ahead of time, from past fitting orders.

A part that cost far more than usual on the day (a spike), or that the order
bought something else for (a substitution), again and again.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import timedelta

from django.utils import timezone
from eveuniverse.models import EveType

from app.cache import CachedRollup
from market.helpers.pricing import baseline_region_id
from market.models import (
    EveMarketItemHistory,
    FittingBuyOrder,
    SourcingItem,
    SourcingSettings,
)
from market.sourcing.pricing import USUAL_DAYS, prices

TWO_WEEKS = 14
TTL_SECONDS = 6 * 60 * 60


def _past_orders(limit: int) -> list[FittingBuyOrder]:
    """The last orders whose owner filled in what they paid."""
    ids = list(
        FittingBuyOrder.objects.filter(items__unit_price__isnull=False)
        .order_by("-id")
        .values_list("id", flat=True)
        .distinct()[:limit]
    )
    return list(
        FittingBuyOrder.objects.filter(pk__in=ids).prefetch_related("items")
    )


def _substituted(order: FittingBuyOrder) -> set[int]:
    """The types the order bought something else for."""
    out = set()
    for preferred, rows in (order.shopping_allocations or {}).items():
        if any(
            int(row.get("type_id") or 0) != int(preferred)
            and int(row.get("qty") or 0) > 0
            for row in rows
        ):
            out.add(int(preferred))
    return out


def _daily_averages(type_ids, orders) -> dict[int, dict]:
    """{type: {day: average}} over the 30 days before each order."""
    if not type_ids:
        return {}
    first = min(order.created_at for order in orders).date()
    out: dict[int, dict] = defaultdict(dict)
    for type_id, day, average in EveMarketItemHistory.objects.filter(
        region_id=baseline_region_id(),
        item_id__in=type_ids,
        date__gte=first - timedelta(days=USUAL_DAYS),
    ).values_list("item_id", "date", "average"):
        out[type_id][day] = float(average)
    return out


def _usual(days: dict, on) -> float | None:
    window = [
        average
        for day, average in days.items()
        if on - timedelta(days=USUAL_DAYS) <= day < on
    ]
    return sum(window) / len(window) if window else None


def compute_recommendations() -> list[dict]:
    """The parts that keep causing trouble, before today's prices."""
    settings = SourcingSettings.load()
    orders = _past_orders(settings.lookback_orders)
    if not orders:
        return []
    bought = defaultdict(list)
    for order in orders:
        swapped = _substituted(order)
        for item in order.items.all():
            if item.buy_qty:
                bought[item.eve_type_id].append(
                    (order, item, item.eve_type_id in swapped)
                )
    bought = {
        type_id: rows
        for type_id, rows in bought.items()
        if len(rows) >= settings.used_orders
    }
    history = _daily_averages(list(bought), orders)
    oldest = min(order.created_at for order in orders)
    days = max(TWO_WEEKS, (timezone.now() - oldest).days)

    out = []
    for type_id, rows in bought.items():
        spiked = 0
        paid = []
        for order, item, _ in rows:
            if item.unit_price is None:
                continue
            price = float(item.unit_price)
            paid.append((price, item.buy_qty))
            usual = _usual(history.get(type_id, {}), order.created_at.date())
            if (
                usual
                and price > usual * (1 + settings.spike_pct / 100)
                and (price - usual) * item.buy_qty > settings.spike_isk
            ):
                spiked += 1
        substituted = sum(swapped for *_, swapped in rows)
        if max(spiked, substituted) < settings.trouble_orders:
            continue
        total = sum(item.buy_qty for _, item, _ in rows)
        count = sum(quantity for _, quantity in paid)
        out.append(
            {
                "type_id": type_id,
                "used": len(rows),
                "spiked": spiked,
                "substituted": substituted,
                "quantity": math.ceil(total * TWO_WEEKS / days),
                "paid": (
                    int(sum(price * n for price, n in paid) / count)
                    if count
                    else None
                ),
            }
        )
    return out


def refresh_recommendations() -> int:
    rows = compute_recommendations()
    RECOMMENDATIONS.store(rows)
    return len(rows)


def _queue_refresh(**_params) -> None:
    # Imported here: the task module imports this helper.
    # pylint: disable-next=import-outside-toplevel
    from market.tasks import refresh_sourcing_recommendations

    refresh_sourcing_recommendations.delay()


RECOMMENDATIONS = CachedRollup(
    key="market:sourcing:recommended:v1",
    ttl=TTL_SECONDS,
    lock_key="market:sourcing:recommended:computing",
    lock_ttl=10 * 60,
    enqueue=_queue_refresh,
)


def open_items():
    """Items of postings that still wait for deliveries."""
    return SourcingItem.objects.filter(
        posting__closed_at=None, posting__due_at__gt=timezone.now()
    )


def recommendations() -> list[dict] | None:
    """The parts worth posting at today's prices, the most saved first. None
    while the first ones are being worked out."""
    rows = RECOMMENDATIONS.get_or_queue()
    if rows is None:
        return None
    minimum = SourcingSettings.load().minimum_spread_pct
    ids = {row["type_id"] for row in rows}
    posted = set(
        open_items()
        .filter(eve_type_id__in=ids)
        .values_list("eve_type_id", flat=True)
    )
    today = prices(ids - posted)
    names = dict(
        EveType.objects.filter(id__in=today).values_list("id", "name")
    )
    out = []
    for row in rows:
        price = today.get(row["type_id"])
        if (
            price is None
            or price.spread_pct < minimum
            or not price.make(price.pay)
        ):
            continue
        saved = max(0, (row["paid"] or 0) - price.pay) * row["quantity"]
        out.append(
            {
                **row,
                "name": names.get(row["type_id"], ""),
                "jita_buy": price.buy,
                "jita_sell": price.sell,
                "usual": price.usual,
                "pay": price.pay,
                "save": saved,
            }
        )
    return sorted(out, key=lambda row: (-row["save"], row["name"]))
