"""Where a fit is for sale, on contract and in parts on the market, and from
how much: the Purchase tab (GET /api/fittings/{id}/supply)."""

from __future__ import annotations

from collections import Counter, defaultdict

from eveuniverse.models import EveType

from eveonline.models import EveLocation
from fittings.eft import parse_eft_items, purchase_items
from fittings.helpers.doctrine_places import place_name
from fittings.models import EveFitting
from market.helpers.contract_access import can_see_contracts
from market.helpers.contract_match import fitting_type_quantities_bulk
from market.helpers.contract_stock import outstanding_stock_q, still_up_q
from market.helpers.health_common import (
    fitting_baseline_isk,
    forge_baseline_by_type,
)
from market.models import EveMarketContract, EveMarketItemOrder
from structures.stagings import stagings_for

# A contract asking more than this many times what the fit costs in Jita isn't
# an offer anyone should take, so it doesn't count as for sale. In January
# 2027 real ones asked up to 1.7 times the usual price, the others 4 to 120.
FAR_TOO_EXPENSIVE = 3

DRONE_CATEGORIES = (18, 87)  # drones and fighters


def _cost(book: list[tuple[int, float]], need: int) -> float:
    """What ``need`` units cost, cheapest orders first."""
    cost = 0.0
    for quantity, price in book:
        taken = min(quantity, need)
        cost += taken * price
        need -= taken
        if not need:
            break
    return cost


def _ship_parts(fitting: EveFitting) -> Counter:
    """The hull, modules and drones of one ship. No cargo or ammo."""
    parts = purchase_items(fitting.eft_format)
    stacks = [i for i in parse_eft_items(fitting.eft_format) if i.stacked]
    drones = set(
        EveType.objects.filter(
            name__in={item.name for item in stacks},
            eve_group__eve_category_id__in=DRONE_CATEGORIES,
        ).values_list("name", flat=True)
    )
    for item in stacks:
        if item.name in drones:
            parts[item.name] += item.quantity
    return parts


def _offer(count: int, lowest: float | None) -> dict:
    return {"for_sale": count, "lowest_price": lowest if count else None}


def _on_market(
    fitting: EveFitting, location_ids: list[int]
) -> dict[int, dict]:
    """How many complete ships the sell orders in each market could build. A
    market we don't track is left out: we can't tell."""
    parts = _ship_parts(fitting)
    tracked = list(
        EveLocation.objects.filter(
            location_id__in=location_ids, market_active=True
        ).values_list("location_id", flat=True)
    )
    if not parts or not tracked:
        return {}
    type_ids = dict(
        EveType.objects.filter(name__in=parts).values_list("name", "id")
    )
    books: dict[tuple[int, int], list] = defaultdict(list)
    for location_id, type_id, quantity, price in (
        EveMarketItemOrder.objects.filter(
            location_id__in=tracked,
            item_id__in=type_ids.values(),
            is_buy_order=False,
        )
        .order_by("price")
        .values_list("location_id", "item_id", "quantity", "price")
    ):
        books[location_id, type_id].append((quantity, float(price)))

    result = {}
    for location_id in tracked:
        # A name we don't know has no orders, so that part is missing.
        needed = [
            (books.get((location_id, type_ids.get(name)), []), need)
            for name, need in parts.items()
        ]
        result[location_id] = _offer(
            min(sum(q for q, _ in book) // need for book, need in needed),
            round(sum(_cost(book, need) for book, need in needed), 2),
        )
    return result


def _highest_fair_price(fitting: EveFitting) -> float | None:
    """None when the hull or a module has no Jita price: then we can't tell.
    Cargo without one is small change."""
    hull_and_modules = purchase_items(fitting.eft_format)
    contents = fitting_type_quantities_bulk([fitting])[fitting.pk]
    jita = forge_baseline_by_type(list(contents))
    priced = EveType.objects.filter(
        pk__in=[type_id for type_id, price in jita.items() if price > 0],
        name__in=hull_and_modules,
    ).count()
    if not hull_and_modules or priced < len(hull_and_modules):
        return None
    return fitting_baseline_isk(contents, jita) * FAR_TOO_EXPENSIVE


def _on_contract(
    fitting: EveFitting, location_ids: list[int]
) -> dict[int, dict]:
    """The contracts worth taking, by place. One asking nothing is a
    hand-over, and one far too expensive isn't an offer."""
    prices = defaultdict(list)
    for location_id, price in EveMarketContract.objects.filter(
        outstanding_stock_q(),
        still_up_q(),
        fitting=fitting,
        location_id__in=location_ids,
        price__gt=0,
    ).values_list("location_id", "price"):
        prices[location_id].append(float(price))
    most = _highest_fair_price(fitting) if prices else None
    result = {}
    for location_id in location_ids:
        fair = [p for p in prices[location_id] if not most or p <= most]
        result[location_id] = _offer(len(fair), min(fair, default=None))
    return result


def fitting_supply(fitting: EveFitting, user) -> list[dict]:
    """The home staging, then the deployments this viewer may know about
    (structures.stagings), with what is for sale in each. Contracts are None
    for a viewer who may not see them."""
    stagings = stagings_for(user)
    places = [
        *([("home", stagings.home)] if stagings.home else []),
        *(("deployed", row) for row in stagings.deployments),
    ]
    location_ids = [row["location_id"] for _, row in places]
    market = _on_market(fitting, location_ids)
    contracts = (
        _on_contract(fitting, location_ids) if can_see_contracts(user) else {}
    )
    return [
        {
            "location_id": place["location_id"],
            "name": place_name(place["name"]) or place["name"],
            "kind": kind,
            "contracts": contracts.get(place["location_id"]),
            "market": market.get(place["location_id"]),
        }
        for kind, place in places
    ]
