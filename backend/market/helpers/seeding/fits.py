"""Fits on contract: what sells, what nobody has up, and who sells it."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import timedelta
from statistics import median

from django.db.models import Max, Q
from django.utils import timezone
from eveuniverse.models import EveType

from app.cache import CachedRollup
from eveonline.models import EveLocation
from fittings.models import EveDoctrineFitting, EveFitting
from industry.helpers.freight_costs import eve_type_volume_m3
from market.helpers.contract_match import fitting_type_quantities_bulk
from market.helpers.contract_stock import (
    MATCH_THRESHOLD,
    outstanding_stock_q,
)
from market.helpers.entity_resolution import entity_name_by_id
from market.helpers.health_common import (
    VOLUME_DAYS_7,
    VOLUME_DAYS_30,
    VOLUME_DAYS_90,
    forge_baseline_by_type,
)
from market.helpers.seeding import advice
from market.models import EveMarketContract, EveMarketContractExpectation

SALES_WINDOW_DAYS = 365
# refresh_market_seeding replaces it every 5 minutes. An hour outlasts the half
# hour each day that the item history holds up the market queue.
CACHE_SECONDS = 60 * 60
COMPUTE_LOCK_SECONDS = 60

FITS = CachedRollup(
    key="market:seeding_fits:v3:{location_id}",
    ttl=CACHE_SECONDS,
    lock_key="market:seeding_fits:computing:{location_id}",
    lock_ttl=COMPUTE_LOCK_SECONDS,
)


def on_contract(location: EveLocation):
    """Contracts up now. ESI still says "outstanding" for a while after one
    runs out."""
    return EveMarketContract.objects.filter(
        outstanding_stock_q(),
        Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()),
        location=location,
    )


def _finished_sales(
    location: EveLocation,
) -> dict[int, list[tuple[int, float]]]:
    """(days ago, price) of each contract finished in a year, by fit."""
    now = timezone.now()
    sales = defaultdict(list)
    for fitting_id, price, completed_at in EveMarketContract.objects.filter(
        location=location,
        status="finished",
        fitting_id__isnull=False,
        completed_at__gte=now - timedelta(days=SALES_WINDOW_DAYS),
    ).values_list("fitting_id", "price", "completed_at"):
        age = (now - completed_at) / timedelta(days=1)
        sales[fitting_id].append((age, float(price)))
    return sales


def _within(sales: list[tuple[int, float]], days: int) -> list[float]:
    return [price for age, price in sales if age <= days]


def _usual_price(sales: list[tuple[int, float]]) -> int | None:
    """The middle price of the last 90 days, else of the year."""
    prices = _within(sales, VOLUME_DAYS_90) or [price for _, price in sales]
    return round(median(prices)) if prices else None


def _jita_cost(parts: dict[int, int], jita: dict[int, int]) -> int | None:
    """The whole fit at Jita prices; None when any part has no price."""
    if not parts or any(not jita.get(type_id) for type_id in parts):
        return None
    return sum(quantity * jita[type_id] for type_id, quantity in parts.items())


def _doctrines_by_fit(fitting_ids: set[int]) -> dict[int, list[str]]:
    names = defaultdict(set)
    for fitting_id, name in EveDoctrineFitting.objects.filter(
        fitting_id__in=fitting_ids
    ).values_list("fitting_id", "doctrine__name"):
        names[fitting_id].add(name)
    return {key: sorted(value) for key, value in names.items()}


def _parts(
    contents: dict[int, int], types: dict[int, EveType], ship_id: int
) -> list[dict]:
    """The hull first, then in the order of the fit."""
    return [
        {
            "type_id": type_id,
            "item_name": types[type_id].name,
            "quantity": quantity,
        }
        for type_id, quantity in sorted(
            contents.items(), key=lambda part: part[0] != ship_id
        )
    ]


def _mismatch(scores: list[float]) -> dict:
    """The contracts named after a fit with too little of it in them."""
    # Rounded down, so none reads as the match that is enough.
    low = sorted(
        math.floor(round(score * 100, 6))
        for score in scores
        if score < MATCH_THRESHOLD
    )
    return {
        "mismatched": len(low),
        "match_low": low[0] if low else None,
        "match_high": low[-1] if low else None,
    }


def _fit_row(fitting, *, wanted, prices_up, sales, jita_cost) -> dict:
    sold_30d = _within(sales, VOLUME_DAYS_30)
    sold_90d = len(_within(sales, VOLUME_DAYS_90))
    usual = _usual_price(sales)
    cheapest = min(prices_up, default=None)
    sell_at = advice.sell_price(cheapest or usual, jita_cost)
    return {
        "fitting_id": fitting.id,
        "fitting_name": fitting.name,
        "ship_id": fitting.ship_id,
        "isk_30d": round(sum(sold_30d)),
        "markup_30d": advice.markup_pct(
            sum(sold_30d), jita_cost * len(sold_30d) if jita_cost else None
        ),
        "sold_7d": len(_within(sales, VOLUME_DAYS_7)),
        "sold_30d": len(sold_30d),
        "sold_90d": sold_90d,
        "sold_365d": len(sales),
        "listed": len(prices_up),
        "days_left": advice.days_of_supply(len(prices_up), len(sold_30d)),
        "cheapest": round(cheapest) if cheapest else None,
        "usual_price": usual,
        "jita_price": jita_cost,
        "bring": advice.amount_to_bring(len(sold_30d)),
        "chance": advice.fit_chance(sold_90d),
        "sell_at": sell_at,
        "wanted": wanted,
        "missing": wanted is not None and len(prices_up) < wanted,
    }


def build_seeding_fits(location: EveLocation) -> dict:
    """Every fit we want on contract, have up, or sold this year."""
    wanted = dict(
        EveMarketContractExpectation.objects.filter(
            location=location, quantity__gt=0
        ).values_list("fitting_id", "quantity")
    )
    prices_up = defaultdict(list)
    scores = defaultdict(list)
    for fitting_id, price, score in on_contract(location).values_list(
        "fitting_id", "price", "match_score"
    ):
        prices_up[fitting_id].append(float(price))
        # None: the site hasn't read what is in it yet.
        if score is not None:
            scores[fitting_id].append(score)
    sales = _finished_sales(location)

    fittings = list(
        EveFitting.objects.filter(
            id__in=set(wanted) | set(prices_up) | set(sales)
        )
    )
    parts = fitting_type_quantities_bulk(fittings)
    type_ids = {type_id for types in parts.values() for type_id in types}
    jita = forge_baseline_by_type(sorted(type_ids))
    types = EveType.objects.in_bulk(type_ids)
    doctrines = _doctrines_by_fit({fitting.id for fitting in fittings})

    rows = []
    for fitting in fittings:
        contents = parts.get(fitting.id, {})
        row = _fit_row(
            fitting,
            wanted=wanted.get(fitting.id),
            prices_up=prices_up.get(fitting.id, []),
            sales=sales.get(fitting.id, []),
            jita_cost=_jita_cost(contents, jita),
        )
        row.update(_mismatch(scores.get(fitting.id, [])))
        row["doctrines"] = doctrines.get(fitting.id, [])
        row["volume_m3"] = sum(
            quantity * eve_type_volume_m3(types[type_id])
            for type_id, quantity in contents.items()
        )
        row["parts"] = _parts(contents, types, fitting.ship_id)
        rows.append(row)
    rows.sort(key=lambda row: (-row["isk_30d"], row["fitting_name"]))

    checked = EveMarketContract.objects.filter(location=location).aggregate(
        at=Max("last_updated")
    )["at"]
    return {
        "location_name": location.solar_system_name,
        "synced_at": checked.isoformat() if checked else None,
        "fits": rows,
    }


def seeding_fits(location: EveLocation) -> dict:
    return FITS.get_or_compute(
        lambda: build_seeding_fits(location),
        location_id=location.location_id,
    )


def rows_for_fits(
    location: EveLocation, fitting_ids: set[int]
) -> dict[int, dict]:
    return {
        row["fitting_id"]: row
        for row in seeding_fits(location)["fits"]
        if row["fitting_id"] in fitting_ids
    }


def _sellers(location: EveLocation, fitting_id: int) -> list[dict]:
    """Who has the fit up, the most contracts first. A corporation's
    contract counts as the corporation's."""
    counts = Counter(
        corporation_id or character_id
        for character_id, corporation_id in on_contract(location)
        .filter(fitting_id=fitting_id)
        .values_list("issuer_external_id", "issuer_corporation_id")
    )
    names = entity_name_by_id(list(counts))
    sellers = []
    for entity_id, contracts in counts.most_common():
        kind, name = names.get(entity_id, ("", ""))
        sellers.append(
            {
                "entity_id": entity_id,
                "entity_type": kind,
                "name": name,
                "contracts": contracts,
            }
        )
    return sellers


def seeding_fit_detail(location: EveLocation, fitting_id: int) -> dict | None:
    row = rows_for_fits(location, {fitting_id}).get(fitting_id)
    if row is None:
        return None
    return {**row, "sellers": _sellers(location, fitting_id)}
