"""What haulers should bring to a staging market, and how much of it.

Amounts are kept low on purpose, so nobody is left holding stock (#3759):
"bring" is what sold in the slowest of the last 12 weeks, and never more
than takes the listed stock to two of those weeks.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from django.db.models import (
    Case,
    F,
    IntegerField,
    Min,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
    When,
)
from django.utils import timezone

from app.cache import CachedRollup
from eveonline.helpers.universe import resolve_types_by_name
from eveonline.models import EveLocation
from eveuniverse.models import EveType
from fittings.eft import item_quantities
from fittings.models import EveFitting
from market.helpers.contract_stock import outstanding_stock_q
from market.helpers.public_markets import public_market_ids
from market.helpers.contracts import finished_contract_volume_by_fitting
from market.helpers.health_common import (
    VOLUME_DAYS_7,
    VOLUME_DAYS_30,
    forge_baseline_by_type,
)
from market.helpers.item_classification import (
    ITEM_TYPE_OTHER,
    classify_items,
)
from market.models import (
    EveMarketContract,
    EveMarketContractExpectation,
    EveMarketFittingExpectation,
    EveMarketInferredSale,
)
from market.models.inferred_sale import EveMarketOrderBookSync
from market.models.item import STRUCTURAL_CATEGORIES, EveMarketItemOrder

# Inferred sales are kept for 90 days, so 12 weeks is the most we can ask.
SALES_WEEKS = 12
RUNS_OUT_WITHIN_DAYS = 7
MAX_SLOW_WEEKS_LISTED = 2

CACHE_SECONDS = 5 * 60
COMPUTE_LOCK_SECONDS = 60

ITEMS = CachedRollup(
    key="market:restock_items:v1:{location_id}",
    ttl=CACHE_SECONDS,
    lock_key="market:restock_items:computing:{location_id}",
    lock_ttl=COMPUTE_LOCK_SECONDS,
)
CONTRACTS = CachedRollup(
    key="market:restock_contracts:v1:{location_id}",
    ttl=CACHE_SECONDS,
    lock_key="market:restock_contracts:computing:{location_id}",
    lock_ttl=COMPUTE_LOCK_SECONDS,
)


def restock_location(location_id: int | None = None) -> EveLocation | None:
    """The market to restock: the one asked for, or the first active one.
    Never the deployment staging: these pages are public and name it."""
    locations = EveLocation.objects.filter(market_active=True).exclude(
        deployment_active=True, staging_active=False
    )
    if location_id is not None:
        locations = locations.filter(location_id=location_id)
    locations = locations.filter(
        location_id__in=public_market_ids(
            locations.values_list("location_id", flat=True)
        )
    )
    return locations.order_by("-staging_active", "location_id").first()


def amount_to_bring(slow_week: int, listed: int) -> int:
    """A slow week's sales, less whatever would pass two of those weeks."""
    room = MAX_SLOW_WEEKS_LISTED * slow_week - listed
    return max(0, min(slow_week, room))


def days_until_empty(listed: int, sold_7d: int) -> int | None:
    """Whole days the listed stock lasts at this week's pace."""
    if sold_7d <= 0:
        return None
    return listed * VOLUME_DAYS_7 // sold_7d


def weekly_sums(now: datetime) -> dict[str, Sum]:
    """Units sold in each of the last 12 weeks, this week first."""
    weeks = {}
    for week in range(SALES_WEEKS):
        window = {"inferred_at__gte": now - timedelta(weeks=week + 1)}
        if week:
            window["inferred_at__lt"] = now - timedelta(weeks=week)
        weeks[f"week_{week}"] = Sum(
            Case(
                When(**window, then=F("quantity")),
                default=0,
                output_field=IntegerField(),
            )
        )
    return weeks


def weekly_sales(
    location: EveLocation, type_ids: list[int], now: datetime
) -> dict[int, list[int]]:
    """Units sold in each of the last 12 weeks by type, this week first."""
    # The first bound a sale is newer than is its week. One CASE per sale:
    # a SUM(CASE) per week tests every sale against every week's bounds.
    week = Case(
        *(
            When(inferred_at__gte=now - timedelta(weeks=n + 1), then=Value(n))
            for n in range(SALES_WEEKS)
        ),
        output_field=IntegerField(),
    )
    rows = (
        EveMarketInferredSale.objects.filter(
            location=location,
            item_id__in=type_ids,
            inferred_at__gte=now - timedelta(weeks=SALES_WEEKS),
        )
        .order_by()
        .values("item_id", week=week)
        .annotate(units=Sum("quantity"))
    )
    sales: dict[int, list[int]] = {}
    for row in rows:
        weeks = sales.setdefault(row["item_id"], [0] * SALES_WEEKS)
        weeks[row["week"]] = row["units"]
    return sales


def listed_stock(
    location: EveLocation, type_ids: list[int]
) -> dict[int, tuple[int, float]]:
    """Units on sell orders and the cheapest price, by type."""
    return {
        row["item_id"]: (row["units"] or 0, float(row["cheapest"]))
        for row in EveMarketItemOrder.objects.filter(
            location=location, is_buy_order=False, item_id__in=type_ids
        )
        .values("item_id")
        .annotate(units=Sum("quantity"), cheapest=Min("price"))
    }


def items_on_fits(
    location: EveLocation,
) -> tuple[dict[str, EveType], dict[str, dict[int, EveFitting]]]:
    """The items to keep on sell orders here, and the fits that use each.

    A fit wanted as a module set needs everything on it; one wanted on
    contract only what it burns through (charges, drones, paste).
    """
    whole = defaultdict(dict)
    for row in EveMarketFittingExpectation.objects.filter(
        location=location
    ).select_related("fitting"):
        for name in row.get_item_quantities():
            whole[name][row.fitting_id] = row.fitting
    consumed = defaultdict(dict)
    for row in EveMarketContractExpectation.objects.filter(
        location=location
    ).select_related("fitting"):
        for name in item_quantities(row.fitting.eft_format):
            consumed[name][row.fitting_id] = row.fitting

    types, fits = {}, {}
    for name, eve_type in resolve_types_by_name({*whole, *consumed}).items():
        if eve_type is None:
            continue
        category = eve_type.eve_group.eve_category.name
        used_on = dict(whole.get(name, {}))
        if category not in STRUCTURAL_CATEGORIES:
            used_on |= consumed.get(name, {})
        if used_on:
            types[name], fits[name] = eve_type, used_on
    return types, fits


def build_restock_items(location: EveLocation) -> dict:
    """Every item our fits use, the most valuable restocks first."""
    types, fits_by_name = items_on_fits(location)
    type_ids = [eve_type.id for eve_type in types.values()]
    weekly = weekly_sales(location, type_ids, timezone.now())
    stock = listed_stock(location, type_ids)
    jita = forge_baseline_by_type(type_ids)
    classified = classify_items(type_ids)

    rows = []
    for name, eve_type in types.items():
        weeks = weekly.get(eve_type.id) or [0] * SALES_WEEKS
        slow_week = min(weeks)
        sold_7d = weeks[0]
        listed, cheapest = stock.get(eve_type.id, (0, None))
        days_left = days_until_empty(listed, sold_7d)
        runs_out = days_left is not None and days_left < RUNS_OUT_WITHIN_DAYS
        bring = amount_to_bring(slow_week, listed) if runs_out else 0
        jita_price = jita.get(eve_type.id) or 0
        item = classified.get(eve_type.id)
        rows.append(
            {
                "type_id": eve_type.id,
                "item_name": name,
                "item_type": item.item_type if item else ITEM_TYPE_OTHER,
                "bring": bring,
                "slow_week": slow_week,
                "busy_week": max(weeks),
                "sold_7d": sold_7d,
                "listed": listed,
                "days_left": days_left,
                "times_jita": (
                    round(cheapest / jita_price, 1)
                    if cheapest is not None and jita_price > 0
                    else None
                ),
                "sells_for": round(bring * (cheapest or jita_price)),
                "used_on": sorted(
                    {fit.name for fit in fits_by_name[name].values()},
                    key=str.lower,
                ),
            }
        )
    # By Jita value: one overpriced listing must not push an item up the list.
    rows.sort(
        key=lambda row: (
            row["bring"] == 0,
            -row["bring"] * (jita.get(row["type_id"]) or 0),
            row["item_name"],
        )
    )

    synced_at = (
        EveMarketOrderBookSync.objects.filter(location=location)
        .values_list("last_synced_at", flat=True)
        .first()
    )
    return {
        "location_id": location.location_id,
        "location_name": location.solar_system_name,
        "synced_at": synced_at.isoformat() if synced_at else None,
        "items": rows,
    }


def build_restock_contracts(location: EveLocation) -> dict:
    """The fits we want on contract that nobody has up, best sellers first."""
    has_stock = (
        EveMarketContract.objects.filter(
            outstanding_stock_q(),
            # ESI still says "outstanding" for a while after one runs out.
            Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()),
            location=location,
            fitting_id=OuterRef("fitting_id"),
        )
        .order_by()
        .values("id")[:1]
    )
    missing = list(
        EveMarketContractExpectation.objects.filter(
            location=location, quantity__gt=0
        )
        .annotate(contract=Subquery(has_stock))
        .filter(contract__isnull=True)
        .select_related("fitting")
    )
    sold = finished_contract_volume_by_fitting(
        location=location,
        fitting_ids=[row.fitting_id for row in missing],
        days=VOLUME_DAYS_30,
    )
    rows = {
        row.fitting_id: {
            "fitting_id": row.fitting_id,
            "fitting_name": row.fitting.name,
            "ship_id": row.fitting.ship_id,
            "sold_30d": sold.get(row.fitting_id, 0),
        }
        for row in missing
    }
    return {
        "location_id": location.location_id,
        "location_name": location.solar_system_name,
        "fits": sorted(
            rows.values(),
            key=lambda row: (-row["sold_30d"], row["fitting_name"]),
        ),
    }


def restock_items(location: EveLocation) -> dict:
    return ITEMS.get_or_compute(
        lambda: build_restock_items(location),
        location_id=location.location_id,
    )


def restock_contracts(location: EveLocation) -> dict:
    return CONTRACTS.get_or_compute(
        lambda: build_restock_contracts(location),
        location_id=location.location_id,
    )
