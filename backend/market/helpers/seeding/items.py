"""Items on sell orders: every item our fits use or we ask for, with what
sold and what to bring."""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Max, Q, Sum
from django.utils import timezone
from eveuniverse.models import EveType

from app.cache import CachedRollup
from eveonline.models import EveLocation
from fittings.models import EveFitting
from industry.helpers.freight_costs import eve_type_volume_m3
from market.helpers.health_common import (
    VOLUME_DAYS_3,
    VOLUME_DAYS_7,
    VOLUME_DAYS_30,
    VOLUME_DAYS_90,
    forge_baseline_by_type,
    windowed_quantity_sum,
)
from market.helpers.inferred_sales_monthly import ISK_EXPR
from market.helpers.item_classification import (
    ITEM_TYPE_OTHER,
    ITEM_VARIANT_OTHER,
    classify_items,
)
from market.helpers.pricing import get_volume_weighted_average_by_type_id
from market.helpers.restock import (
    SALES_WEEKS,
    items_on_fits,
    listed_stock,
    weekly_sums,
)
from market.helpers.seeding import advice
from market.models import EveMarketInferredSale, EveMarketItemExpectation
from market.models.inferred_sale import EveMarketOrderBookSync
from market.models.item import EveMarketItemOrder

# refresh_market_seeding replaces it every 5 minutes. An hour outlasts the half
# hour each day that the item history holds up the market queue.
CACHE_SECONDS = 60 * 60
COMPUTE_LOCK_SECONDS = 60
PRICE_LEVELS = 4

ITEMS = CachedRollup(
    key="market:seeding_items:v2:{location_id}",
    ttl=CACHE_SECONDS,
    lock_key="market:seeding_items:computing:{location_id}",
    lock_ttl=COMPUTE_LOCK_SECONDS,
)


def _sales(
    location: EveLocation, type_ids: list[int]
) -> dict[int, tuple[list[int], int, float]]:
    """Units sold in each of the last 12 weeks, and units and ISK sold in 30
    days, by type. One query: it reads hundreds of thousands of rows."""
    now = timezone.now()
    since_30d = now - timedelta(days=VOLUME_DAYS_30)
    weeks = weekly_sums(now)
    rows = (
        EveMarketInferredSale.objects.filter(
            location=location,
            item_id__in=type_ids,
            inferred_at__gte=now - timedelta(weeks=SALES_WEEKS),
        )
        .order_by()
        .values("item_id")
        .annotate(
            **weeks,
            units_30d=windowed_quantity_sum(since_30d),
            isk_30d=Sum(ISK_EXPR, filter=Q(inferred_at__gte=since_30d)),
        )
    )
    return {
        row["item_id"]: (
            [row[week] for week in weeks],
            int(row["units_30d"]),
            float(row["isk_30d"] or 0),
        )
        for row in rows
    }


def _wanted(location: EveLocation, type_ids: list[int]) -> dict[int, int]:
    """Units we want on sale here, by type."""
    return dict(
        EveMarketItemExpectation.objects.filter(
            location=location, item_id__in=type_ids, quantity__gt=0
        ).values_list("item_id", "quantity")
    )


def build_item_rows(
    location: EveLocation,
    types: list[EveType],
    fits_by_type: dict[int, dict[int, EveFitting]] | None = None,
) -> list[dict]:
    """One row per type, the most ISK sold first."""
    type_ids = [eve_type.id for eve_type in types]
    sales = _sales(location, type_ids)
    stock = listed_stock(location, type_ids)
    jita = forge_baseline_by_type(type_ids)
    jita_30d = get_volume_weighted_average_by_type_id(
        type_ids, days=VOLUME_DAYS_30
    )
    classified = classify_items(type_ids)
    wanted_units = _wanted(location, type_ids)

    rows = []
    for eve_type in types:
        type_id = eve_type.id
        weeks, units, isk = sales.get(type_id, ([0] * SALES_WEEKS, 0, 0.0))
        listed, cheapest = stock.get(type_id, (0, None))
        jita_price = jita.get(type_id) or None
        average_price = jita_30d.get(type_id) or jita_price
        bring = advice.amount_to_bring(units)
        days_left = advice.days_of_supply(listed, units)
        chance = advice.item_chance(weeks, listed, bring)
        wanted = wanted_units.get(type_id)
        sell_at = advice.sell_price(cheapest, jita_price)
        item = classified.get(type_id)
        fits = (fits_by_type or {}).get(type_id, {})
        rows.append(
            {
                "type_id": type_id,
                "item_name": eve_type.name,
                "item_type": item.item_type if item else ITEM_TYPE_OTHER,
                "tech": item.item_variant if item else ITEM_VARIANT_OTHER,
                "isk_30d": round(isk),
                "markup_30d": advice.markup_pct(
                    isk, units * average_price if average_price else None
                ),
                "sold_30d": units,
                "listed": listed,
                "days_left": days_left,
                "cheapest": round(cheapest) if cheapest else None,
                "jita_price": jita_price,
                "overpriced": advice.is_overpriced(cheapest, jita_price),
                "bring": bring,
                "chance": chance,
                "sell_at": sell_at,
                "loses_isk": advice.loses_isk(sell_at, jita_price),
                "wanted": wanted,
                # What Basic lists: short of the amount we want, or running
                # out, priced, and likely to sell.
                "to_bring": (wanted is not None and listed < wanted)
                or (
                    days_left is not None
                    and days_left < advice.RUNNING_LOW_DAYS
                    and jita_price is not None
                    and chance != advice.CHANCE_LOW
                ),
                "weeks": weeks,
                "volume_m3": eve_type_volume_m3(eve_type),
                "used_on": [
                    {
                        "fitting_id": fit.id,
                        "fitting_name": fit.name,
                        "ship_id": fit.ship_id,
                    }
                    for fit in sorted(
                        fits.values(), key=lambda fit: fit.name.lower()
                    )
                ],
            }
        )
    rows.sort(key=lambda row: (-row["isk_30d"], row["item_name"]))
    return rows


def _synced_at(location: EveLocation) -> str | None:
    synced = EveMarketOrderBookSync.objects.filter(
        location=location
    ).aggregate(at=Max("last_synced_at"))["at"]
    return synced.isoformat() if synced else None


def build_seeding_items(location: EveLocation) -> dict:
    types, fits_by_name = items_on_fits(location)
    fits_by_type = {
        types[name].id: fits for name, fits in fits_by_name.items()
    }
    # And the items asked for by themselves, on a fit or not.
    by_id = {eve_type.id: eve_type for eve_type in types.values()}
    for row in EveMarketItemExpectation.objects.filter(
        location=location, quantity__gt=0
    ).select_related("item"):
        by_id.setdefault(row.item_id, row.item)
    return {
        "location_name": location.solar_system_name,
        "synced_at": _synced_at(location),
        "items": build_item_rows(
            location,
            list(by_id.values()),
            fits_by_type,
        ),
    }


def seeding_items(location: EveLocation) -> dict:
    return ITEMS.get_or_compute(
        lambda: build_seeding_items(location),
        location_id=location.location_id,
    )


def rows_for_types(
    location: EveLocation, type_ids: set[int]
) -> dict[int, dict]:
    """Rows by type id, also for types no fit uses. Unknown ids are left out."""
    rows = {
        row["type_id"]: row
        for row in seeding_items(location)["items"]
        if row["type_id"] in type_ids
    }
    others = type_ids - set(rows)
    if others:
        types = list(EveType.objects.filter(id__in=others, published=True))
        if types:
            rows |= {
                row["type_id"]: row for row in build_item_rows(location, types)
            }
    return rows


def seeding_item_detail(location: EveLocation, type_id: int) -> dict | None:
    """One item opened: its row, sales over four windows, the cheapest
    prices on sale here."""
    row = rows_for_types(location, {type_id}).get(type_id)
    if row is None:
        return None
    now = timezone.now()
    windows = (VOLUME_DAYS_3, VOLUME_DAYS_7, VOLUME_DAYS_30, VOLUME_DAYS_90)
    sold = EveMarketInferredSale.objects.filter(
        location=location,
        item_id=type_id,
        inferred_at__gte=now - timedelta(days=VOLUME_DAYS_90),
    ).aggregate(
        **{
            f"sold_{days}d": windowed_quantity_sum(now - timedelta(days=days))
            for days in windows
        }
    )
    on_sale = (
        EveMarketItemOrder.objects.filter(
            location=location, item_id=type_id, is_buy_order=False
        )
        .order_by()
        .values("price")
        .annotate(units=Sum("quantity"))
        .order_by("price")[:PRICE_LEVELS]
    )
    return {
        **row,
        **sold,
        "on_sale": [
            {"price": round(level["price"]), "units": level["units"]}
            for level in on_sale
        ],
    }
