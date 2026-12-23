"""One or several items built together: profit, parts and invention.

Each item is planned on its own (`build_profit`) and cached on its own, so
changing one amount plans that item only. Here they are added up. The one
thing they share is the freight: a lane without a route is paid in whole
trips, and several items fit in one.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from buyback.helpers.paste import parse_eve_paste
from eveonline.helpers.universe import resolve_types_by_name
from industry.helpers.build_options import BuildOptions, ItemChoice, Refiner
from industry.helpers.build_planner import get_recipe
from industry.helpers.build_profit import (
    MAX_QUANTITY,
    Shipment,
    build_profit,
    compare_inventions,
    compare_refiners,
    compare_sizes,
    freight_in_isk,
    freight_out_isk,
    is_cached,
    margin_percent,
)
from industry.helpers.reported_facilities import (
    Facility,
    get_facility,
    list_facilities,
)
from industry.helpers.stored_data import stored_data

# Each item costs a few dozen plans the first time it is looked at.
MAX_ITEMS = 10
# Lines of a pasted list that are looked up.
MAX_PASTE_ITEMS = 100

# What a helper has to add to the profit before we suggest one, as a share.
WORTH_ASKING = 0.05

COSTS = ("materials_isk", "jobs_and_tax_isk", "blueprint_isk")


def _add(values: Iterable[Optional[int]]) -> Optional[int]:
    """The sum, or None when one of them isn't known."""
    values = list(values)
    return None if None in values else sum(values)


def _load(rows: List[dict], lane: str) -> Shipment:
    return sum((Shipment(**row[lane]) for row in rows), Shipment())


def _share_freight(facility: Facility, rows: List[dict]) -> List[dict]:
    """The items' rows at one location, with their freight as one load.
    What that saves is split by what each would have paid alone."""
    alone = sum(row["freight_isk"] for row in rows)
    if len(rows) < 2 or not alone:
        return rows
    together = min(
        alone,
        freight_in_isk(facility, _load(rows, "freight_in"))
        + freight_out_isk(facility, _load(rows, "freight_out")),
    )
    shared, left = [], together
    for number, row in enumerate(rows, start=1):
        freight = (
            left
            if number == len(rows)
            else round(together * row["freight_isk"] / alone)
        )
        left -= freight
        saved = row["freight_isk"] - freight
        profit = row["profit_isk"]
        profit = None if profit is None else profit + saved
        shared.append(
            {
                **row,
                "freight_isk": freight,
                "cost_isk": row["cost_isk"] - saved,
                "profit_isk": profit,
                "margin_percent": margin_percent(profit, row["revenue_isk"]),
            }
        )
    return shared


def _location(rows: List[dict]) -> dict:
    """Several items at one location, added up."""
    profit = _add(row["profit_isk"] for row in rows)
    structures = {
        structure["name"]: structure
        for row in rows
        for structure in row["structures"]
    }
    ore: Dict[str, int] = {}
    for row in rows:
        for name, units in row["ore"].items():
            ore[name] = ore.get(name, 0) + units
    return {
        "key": rows[0]["key"],
        "system_name": rows[0]["system_name"],
        **{cost: sum(row[cost] for row in rows) for cost in COSTS},
        "cost_isk": sum(row["cost_isk"] for row in rows),
        "freight_isk": sum(row["freight_isk"] for row in rows),
        "profit_isk": profit,
        "margin_percent": margin_percent(
            profit, _add(row["revenue_isk"] for row in rows)
        ),
        "structures": list(structures.values()),
        "unpriced": list(
            dict.fromkeys(name for row in rows for name in row["unpriced"])
        ),
        "ore": ore,
        # One refiner for everything, so the items that need ore agree.
        "refine_rate": next(
            (row["refine_rate"] for row in rows if row["refine_rate"]), None
        ),
    }


def _parts(rows: List[dict]) -> List[dict]:
    """The items' parts, one row each, the largest saving first."""
    by_type: Dict[int, List[dict]] = {}
    for row in rows:
        for part in row["parts"]:
            by_type.setdefault(part["type_id"], []).append(part)
    merged = []
    for parts in by_type.values():
        saving = _add(part["saving_isk"] for part in parts)
        merged.append(
            {
                "type_id": parts[0]["type_id"],
                "name": parts[0]["name"],
                "is_reaction": parts[0]["is_reaction"],
                "quantity": sum(part["quantity"] for part in parts),
                # Two items can differ; built for one counts as built.
                "build": any(part["build"] for part in parts),
                "can_build": any(part["can_build"] for part in parts),
                "can_buy": saving is not None,
                "saving_isk": saving,
                "margin_percent": margin_percent(
                    saving, _add(part["buy_isk"] for part in parts)
                ),
            }
        )
    merged.sort(key=lambda part: (-(part["saving_isk"] or 0), part["name"]))
    return merged


def _sort_key(location: dict):
    profit = location["profit_isk"]
    return (
        -(profit if profit is not None else -location["cost_isk"]),
        location["system_name"],
    )


@dataclass(frozen=True)
class BatchRequest:
    items: Tuple[ItemChoice, ...]
    options: BuildOptions = BuildOptions()
    # The location's key; the best one when it isn't among them.
    location: str = ""
    # Compare the decryptors too. It plans every item once for each.
    with_inventions: bool = False

    def checked(self) -> BatchRequest:
        """Raises ValueError for a list we don't take."""
        _check(self.items)
        return self


def _check(items: Sequence[ItemChoice]) -> None:
    if not items:
        raise ValueError("Pick something to build")
    if len(items) > MAX_ITEMS:
        raise ValueError(f"{MAX_ITEMS} items at most")
    if len({item.type_id for item in items}) < len(items):
        raise ValueError("Each item counts once: add the quantities up")


def _tree(type_id: int) -> Set[int]:
    """Every part under an item."""
    found: Set[int] = set()
    left = [type_id]
    while left:
        recipe = get_recipe(left.pop())
        parts = {row[0] for row in recipe.materials} if recipe else set()
        left += parts - found
        found |= parts
    return found


def _own_options(choice: ItemChoice, options: BuildOptions) -> BuildOptions:
    """The options without the parts this item doesn't use, so picking one
    for another item leaves this one's answer cached."""
    if not options.build and not options.buy:
        return options
    tree = _tree(choice.type_id)
    return replace(
        options,
        build=tuple(part for part in options.build if part in tree),
        buy=tuple(part for part in options.buy if part in tree),
    )


def uncached_items(request: BatchRequest) -> int:
    """How many of the items still have to be worked out."""
    with stored_data():
        return sum(
            not is_cached(choice, _own_options(choice, request.options))
            for choice in request.items
        )


def build_batch(request: BatchRequest) -> dict:
    """Profit of the items together at every location that makes them all,
    the best first, and each item and part at the picked one.

    Raises LookupError when nothing makes one of them, ValueError for a bad
    list or quantity.
    """
    request.checked()
    with stored_data():
        options = [
            _own_options(choice, request.options) for choice in request.items
        ]
        items = [
            build_profit(choice, own)
            for choice, own in zip(request.items, options)
        ]
        facilities = {facility.key: facility for facility in list_facilities()}
        at: Dict[str, List[dict]] = {}
        for item in items:
            for row in item["locations"]:
                at.setdefault(row["key"], []).append(row)
        rows_at = {
            key: _share_freight(facilities[key], rows)
            for key, rows in at.items()
            if len(rows) == len(items) and key in facilities
        }
        locations = sorted(
            (_location(rows) for rows in rows_at.values()), key=_sort_key
        )
        picked = next(
            (
                location["key"]
                for location in locations
                if location["key"] == request.location
            ),
            locations[0]["key"] if locations else None,
        )
        rows = rows_at.get(picked) or []
        inventions = (
            [
                {
                    "type_id": item["type_id"],
                    "name": item["name"],
                    "decryptors": compare_inventions(
                        choice, own, facilities[picked]
                    ),
                }
                for choice, own, item in zip(request.items, options, items)
                if item["is_invented"]
            ]
            if picked and request.with_inventions
            else []
        )
    return {
        "items": [
            {**item, "here": rows[index] if rows else None}
            for index, item in enumerate(items)
        ],
        "location": picked,
        "locations": locations,
        "parts": _parts(rows),
        "inventions": inventions,
    }


def with_refiners(
    request: BatchRequest, location: str, refiners: Iterable[Refiner]
) -> Dict[Refiner, dict]:
    """The batch at one location with each refiner."""
    wanted = tuple(dict.fromkeys(refiners))
    if not wanted:
        return {}
    with stored_data():
        facility = get_facility(location)
        by_item = [
            compare_refiners(
                choice,
                _own_options(choice, request.options),
                facility,
                wanted,
            )
            for choice in request.items
        ]
        return {
            refiner: _location(
                _share_freight(facility, [rows[index] for rows in by_item])
            )
            for index, refiner in enumerate(wanted)
        }


def better_sizes(request: BatchRequest, location: str) -> dict:
    """`compare_sizes` for a batch of one item. With several there is no one
    amount to change."""
    if len(request.items) != 1:
        return {"sizes": [], "suggested": None}
    [choice] = request.items
    with stored_data():
        return compare_sizes(
            choice,
            _own_options(choice, request.options),
            get_facility(location),
        )


def help_worth_asking(
    request: BatchRequest, here: dict, refiner: Refiner
) -> Optional[int]:
    """What a better refiner adds to the profit at a location, or None when
    it is too little to ask someone for."""
    if here["profit_isk"] is None:
        return None
    with_help = with_refiners(request, here["key"], [refiner])[refiner]
    more = with_help["profit_isk"] - here["profit_isk"]
    worth = more > 0 and more >= WORTH_ASKING * abs(here["profit_isk"])
    return more if worth else None


def read_build_list(paste: str) -> dict:
    """The items of a pasted list that something makes, the first ten, and
    the names left out."""
    lines = parse_eve_paste(paste)[:MAX_PASTE_ITEMS]
    types = resolve_types_by_name(
        [line.name for line in lines], case_insensitive=True
    )
    items: Dict[int, dict] = {}
    left_out: List[str] = []
    with stored_data():
        for line in lines:
            eve_type = types.get(line.name)
            known = eve_type is not None and eve_type.id in items
            if known:
                quantity = items[eve_type.id]["quantity"] + line.quantity
                items[eve_type.id]["quantity"] = min(quantity, MAX_QUANTITY)
            elif (
                eve_type is None
                or len(items) >= MAX_ITEMS
                or get_recipe(eve_type.id) is None
            ):
                left_out.append(line.name)
            else:
                items[eve_type.id] = {
                    "type_id": eve_type.id,
                    "name": eve_type.name,
                    "quantity": min(line.quantity, MAX_QUANTITY),
                }
    return {"items": list(items.values()), "left_out": left_out}
