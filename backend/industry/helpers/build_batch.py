"""One or several items built together: profit, parts and invention.

Each item is planned on its own (`build_profit`) and cached on its own, so
changing one amount plans that item only. Here they are added up. The one
thing they share is the freight: a lane without a route is paid in whole
trips, and several items fit in one.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import (
    Dict,
    Iterable,
    Iterator,
    List,
    Optional,
    Sequence,
    Set,
    Tuple,
)

from eveuniverse.models import EveType

from app.cache import CachedRollup
from buyback.helpers.ore_names import buyback_ore_family
from buyback.helpers.paste import parse_eve_paste
from eveonline.helpers.universe import resolve_types_by_name
from industry.helpers.blueprint_efficiency import (
    default_blueprint_me_te_percent,
)
from industry.helpers.build_options import (
    JITA,
    JITA_BUY,
    STAGING,
    BuildOptions,
    ItemChoice,
    Refiner,
)
from industry.helpers.build_planner import get_recipe
from industry.helpers.build_profit import (
    MAX_QUANTITY,
    Shipment,
    build_profit,
    cached_profit,
    compare_inventions,
    compare_refiners,
    compare_sizes,
    freight_in_isk,
    freight_out_isk,
    margin_percent,
    sold_elsewhere,
)
from industry.helpers.build_supplies import stock_left
from industry.helpers.invention_planner import invention_outcomes
from industry.helpers.reported_facilities import (
    Facility,
    get_facility,
    list_facilities,
)
from industry.helpers.sell_markets import SellMarket, pick_market
from industry.helpers.stored_data import stored_data
from industry.models import InventionDecryptor

# Each item costs a few dozen plans the first time it is looked at.
MAX_ITEMS = 10
# Lines of a pasted list that are looked up.
MAX_PASTE_ITEMS = 100

# What a helper has to add to the profit before we suggest one, as a share.
WORTH_ASKING = 0.05

# Recipes only change with a game update.
TREE = CachedRollup(
    key="industry:build_tree:v1:{type_id}",
    ttl=60 * 60,
    lock_key="industry:build_tree:computing:{type_id}",
    lock_ttl=60,
)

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
        "stock_isk": sum(row["stock_isk"] for row in rows),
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


def _with_days(item: dict) -> dict:
    """The item's market, and how long its batch takes to sell there."""
    market = SellMarket(**item["market"])
    return {
        **item["market"],
        "days_to_sell": market.days_to_sell(item["quantity"]),
    }


def _markets_for(items: List[dict], sell_in: str) -> List[SellMarket]:
    """Where each item sells when the pilot picks ``sell_in``."""
    return [
        pick_market(
            {
                key: SellMarket(**market)
                for key, market in item["markets"].items()
            },
            sell_in,
            is_reaction=item["is_reaction"],
        )
        for item in items
    ]


def _market_key(items: List[dict], sell_in: str) -> str:
    """The one market that stands for them all: our own when anything sells
    there."""
    keys = {market.key for market in _markets_for(items, sell_in)}
    return STAGING if STAGING in keys else keys.pop()


def _compare_markets(
    items: List[dict],
    rows: List[dict],
    facility: Facility,
    options: BuildOptions,
) -> List[dict]:
    """What the batch earns at each market when it is built at one location.
    ``rows`` are the items' own there, before they share the freight."""
    picked = _market_key(items, options.sell_in)
    usual = _market_key(items, "")
    compared = []
    for key in (STAGING, JITA, JITA_BUY):
        if key not in items[0]["markets"]:
            continue
        # The usual market is what "" gives, reactions in Jita and all.
        sell_in = "" if key == usual and options.sell_in != key else key
        markets = _markets_for(items, sell_in)
        total = _location(
            _share_freight(
                facility,
                [
                    sold_elsewhere(item, row, market, facility, options)
                    for item, row, market in zip(items, rows, markets)
                ],
            )
        )
        # Nothing of the batch is traded at our own market.
        sells = any(market.key == key for market in markets)
        days = [
            market.days_to_sell(item["quantity"])
            for item, market in zip(items, markets)
        ]
        compared.append(
            {
                "key": key,
                "system_name": items[0]["markets"][key]["system_name"],
                "picked": key == picked,
                "usual": key == usual,
                "can_sell": sells and total["profit_isk"] is not None,
                "unit_price_isk": (
                    markets[0].unit_price_isk
                    if sells and len(items) == 1
                    else None
                ),
                "days_to_sell": max(filter(None, days), default=None),
                "profit_isk": total["profit_isk"] if sells else None,
                "margin_percent": total["margin_percent"] if sells else None,
            }
        )
    return compared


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


def _read_tree(type_id: int) -> Dict[int, Optional[int]]:
    tree: Dict[int, Optional[int]] = {}
    left = [type_id]
    while left:
        part = left.pop()
        if part in tree:
            continue
        recipe = get_recipe(part)
        tree[part] = recipe.blueprint_type_id if recipe else None
        left += [row[0] for row in recipe.materials] if recipe else []
    return tree


def build_tree(type_id: int) -> Dict[int, Optional[int]]:
    """The item and everything under it, each with the blueprint or formula
    that makes it, None for what nothing makes."""

    def compute() -> Dict[int, Optional[int]]:
        with stored_data():
            return _read_tree(type_id)

    return TREE.get_or_compute(compute, type_id=type_id)


def _invention_inputs(type_id: int) -> Set[int]:
    """Datacores and relics of the item's invention, and every decryptor."""
    outcomes = invention_outcomes(type_id)
    if not outcomes:
        return set()
    found = set(InventionDecryptor.objects.values_list("type_id", flat=True))
    for outcome in outcomes:
        found.add(outcome.source_type_id)
        found.update(int(material) for material, _ in outcome.materials)
    return found


def item_options(choice: ItemChoice, options: BuildOptions) -> BuildOptions:
    """The options without the parts, blueprints and stock this item doesn't
    use. Picking a part for another item then leaves this one's answer
    cached, and a pilot who has nothing for it shares everyone's."""
    if not (
        options.build or options.buy or options.blueprints or options.stock
    ):
        return options
    # Never the item itself, which only a recipe that needs itself would use.
    tree = set(build_tree(choice.type_id)) - {choice.type_id}
    usable = tree | (
        _invention_inputs(choice.type_id) if options.stock else set()
    )
    # A blueprint like the one the planner assumes changes nothing.
    assumed = (
        default_blueprint_me_te_percent(EveType.objects.get(id=choice.type_id))
        if options.blueprints
        else ()
    )
    stock = (
        (
            key,
            tuple(
                line
                for line in lines
                if line[0] in usable
                or (options.buy_ore and buyback_ore_family(line[1]))
            ),
        )
        for key, lines in options.stock
    )
    return replace(
        options,
        build=tuple(part for part in options.build if part in tree),
        buy=tuple(part for part in options.buy if part in tree),
        blueprints=tuple(
            row
            for row in options.blueprints
            if row[0] in tree and row[1:] != assumed
        ),
        stock=tuple(place for place in stock if place[1]),
    )


def without_used(
    options: BuildOptions, used: Dict[str, Dict[int, int]]
) -> BuildOptions:
    """The options for the items after one that takes ``used`` from stock, by
    location: they can't have it too."""
    if not options.stock:
        return options
    return replace(
        options,
        stock=tuple(
            (key, stock_left(lines, used.get(key, {})))
            for key, lines in options.stock
        ),
    )


def _after(options: BuildOptions, item: dict) -> BuildOptions:
    return without_used(
        options, {row["key"]: row["stock_used"] for row in item["locations"]}
    )


def _profits(
    request: BatchRequest,
) -> Iterator[Tuple[ItemChoice, BuildOptions, dict]]:
    """Each item with its own options and what it earns everywhere."""
    options = request.options
    for choice in request.items:
        own = item_options(choice, options)
        item = build_profit(choice, own)
        yield choice, own, item
        options = _after(options, item)


def uncached_items(request: BatchRequest) -> int:
    """How many of the items still have to be worked out."""
    options = request.options
    missing = 0
    # Stock whose leftovers aren't known, because an item before uses it.
    unknown: Set[int] = set()
    with stored_data():
        for choice in request.items:
            own = item_options(choice, options)
            uses = {line[0] for _, lines in own.stock for line in lines}
            item = None if uses & unknown else cached_profit(choice, own)
            if item is None:
                missing += 1
                unknown |= uses
            else:
                options = _after(options, item)
    return missing


def build_batch(request: BatchRequest) -> dict:
    """Profit of the items together at every location that makes them all,
    the best first, and each item and part at the picked one.

    Raises LookupError when nothing makes one of them, ValueError for a bad
    list or quantity.
    """
    request.checked()
    with stored_data():
        planned = list(_profits(request))
        options = [own for _, own, _ in planned]
        items = [item for _, _, item in planned]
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
        markets = (
            _compare_markets(
                items, at[picked], facilities[picked], request.options
            )
            if picked
            else []
        )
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
            {
                **item,
                "market": _with_days(item),
                "here": rows[index] if rows else None,
            }
            for index, item in enumerate(items)
        ],
        "location": picked,
        "locations": locations,
        "markets": markets,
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
        rows: Dict[Refiner, List[dict]] = {refiner: [] for refiner in wanted}
        # A worse refiner takes more ore from stock, so each leaves the next
        # item something else. Those that leave the same are planned once.
        options = {refiner: request.options for refiner in wanted}
        for choice in request.items:
            alike: Dict[BuildOptions, List[Refiner]] = {}
            for refiner in wanted:
                own = item_options(choice, options[refiner])
                alike.setdefault(own, []).append(refiner)
            for own, group in alike.items():
                answers = compare_refiners(choice, own, facility, tuple(group))
                for refiner, row in zip(group, answers):
                    rows[refiner].append(row)
                    options[refiner] = without_used(
                        options[refiner], {location: row["stock_used"]}
                    )
        return {
            refiner: _location(_share_freight(facility, rows[refiner]))
            for refiner in wanted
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
            item_options(choice, request.options),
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
