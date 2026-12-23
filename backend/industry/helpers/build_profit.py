"""What building an item earns at each of our locations.

Answers "is this worth making, and where?" before anyone makes a plan. For
every planner facility it works out which parts are cheaper to build than to
buy, costs that plan with freight, and compares it with what the item sells
for: the lowest price at our staging market, or Jita for reactions and for
items our market doesn't trade. `build_batch` adds several items up.
"""

from __future__ import annotations

import logging
import math
from collections import defaultdict
from dataclasses import asdict, dataclass, field, replace
from datetime import timedelta
from typing import Dict, Iterable, List, Optional, Set, Tuple

from django.db.models import DecimalField, F, Min, Sum
from django.utils import timezone
from eveuniverse.models import EveType

from app.cache import CachedRollup
from eveonline.models import EveLocation
from freight.helpers.freeform import (
    STANDARD,
    FreightQuoteError,
    bank_systems,
    freeform_price,
    isotope_price,
    jump_path,
)
from freight.models import EveFreightRoute, FreightPricingSettings
from freight.helpers.pricing import route_cost_isk
from industry.helpers.blueprint_efficiency import (
    default_blueprint_me_te_percent,
    is_faction_navy_hull,
)
from industry.helpers.build_options import (
    JITA,
    BuildOptions,
    ItemChoice,
    Refiner,
    choice_key,
)
from industry.helpers.build_planner import (
    CAPITAL_SHIP_GROUPS,
    CATEGORY_SHIP,
    BuildPlan,
    JobPlan,
    Recipe,
    RootBlueprint,
    get_recipe,
    plan_build,
)
from industry.helpers.build_supplies import (
    Supplies,
    add_plan_stock,
    ore_supplies,
    stock_left,
)
from industry.helpers.cost_breakdown import jita_sell_unit_prices_by_type_id
from industry.helpers.facility_profiles import (
    get_facility_refine_rate,
    get_facility_reprocessing_tax,
)
from industry.helpers.freight_costs import (
    eve_type_volume_m3,
    find_inbound_freight_route,
)
from industry.helpers.invention import AUTO, NONE, InventionChoice
from industry.helpers.invention_planner import (
    InventionRequest,
    is_invented_product,
    plan_invented_build,
    quote_invention,
)
from industry.helpers.plan_costing import (
    cost_build_plan,
    navy_bpc_isk_for_product,
)
from industry.helpers.reported_facilities import Facility, list_facilities
from industry.helpers.stored_data import read_once, stored_data
from industry.helpers.type_breakdown import ACTIVITY_REACTION
from industry.models import InventionDecryptor
from market.helpers.pricing import baseline_location
from market.helpers.restock import restock_location
from market.models import EveMarketInferredSale
from market.models.item import EveMarketItemOrder

logger = logging.getLogger(__name__)

# Sales tax and broker fees, taken off what the item sells for.
SELLING_FEES_PERCENT = 5.0
SALES_DAYS = 28
MONTH_DAYS = 30
# A bought part can leave another part's job too small to be worth it, so the
# choice is made again on the smaller plan, a few times at most.
MAX_BUY_PASSES = 4
MAX_QUANTITY = 10_000_000
# Runs a first look assumes, before the pilot says how many.
DEFAULT_RUNS = 10
DEFAULT_REACTION_RUNS = 100

CACHE_SECONDS = 5 * 60
PROFIT = CachedRollup(
    key="industry:build_profit:v3:{choice}",
    ttl=CACHE_SECONDS,
    lock_key="industry:build_profit:computing:{choice}",
    lock_ttl=60,
)
INVENTIONS = CachedRollup(
    key="industry:build_inventions:v2:{choice}",
    ttl=CACHE_SECONDS,
    lock_key="industry:build_inventions:computing:{choice}",
    lock_ttl=60,
)
REFINERS = CachedRollup(
    key="industry:build_refiners:v1:{choice}",
    ttl=CACHE_SECONDS,
    lock_key="industry:build_refiners:computing:{choice}",
    lock_ttl=60,
)
SIZES = CachedRollup(
    key="industry:build_sizes:v1:{choice}",
    ttl=CACHE_SECONDS,
    lock_key="industry:build_sizes:computing:{choice}",
    lock_ttl=60,
)


@dataclass(frozen=True)
class SellMarket:
    """Where the item is sold, and how fast it goes."""

    # The staging market's system, or None when it is sold in Jita.
    system_name: Optional[str]
    unit_price_isk: Optional[float]
    # Units sold there in the last SALES_DAYS. None in Jita.
    sold: Optional[int] = None


@dataclass(frozen=True)
class BuildStructure:
    name: str
    type_id: int
    location_id: Optional[int]


@dataclass(frozen=True)
class PartChoice:
    """A part of the plan, built or bought."""

    type_id: int
    name: str
    is_reaction: bool
    # Units the rest of the plan uses.
    quantity: int
    build: bool
    # False when nothing at the location makes it.
    can_build: bool
    # What building all of them saves over buying them delivered; below zero,
    # buying is cheaper. None when the part has no price.
    saving_isk: Optional[int]
    buy_isk: Optional[int]


@dataclass(frozen=True)
class CopyInvention:
    """How the item's blueprint copies are invented."""

    # The tech 1 blueprint or relic it is invented from.
    source_type_id: int
    # None: no decryptor.
    decryptor_type_id: Optional[int]
    decryptor_name: str
    chance: float
    runs_per_copy: int


@dataclass(frozen=True)
class Shipment:
    m3: float = 0.0
    value_isk: int = 0

    def __add__(self, other: "Shipment") -> "Shipment":
        return Shipment(self.m3 + other.m3, self.value_isk + other.value_isk)


@dataclass(frozen=True)
class LocationProfit:
    key: str
    system_name: str
    # Everything it takes to build and deliver: the four costs added up.
    cost_isk: int
    materials_isk: int
    jobs_and_tax_isk: int
    blueprint_isk: int
    freight_isk: int
    # What it sells for, less fees. None when the item has no price.
    revenue_isk: Optional[int]
    profit_isk: Optional[int]
    margin_percent: Optional[float]
    # The blueprint or copy the item is built from, in percent.
    blueprint_me: int
    blueprint_te: int
    # What is hauled there, and back to Jita when it sells there.
    freight_in: Shipment
    freight_out: Shipment
    # None when nothing is invented.
    invention: Optional[CopyInvention] = None
    # The parts that are built; the rest is bought.
    build_type_ids: List[int] = field(default_factory=list)
    parts: List[PartChoice] = field(default_factory=list)
    structures: List[BuildStructure] = field(default_factory=list)
    # Things the plan needs that have no price, so they count as free.
    unpriced: List[str] = field(default_factory=list)
    # Compressed ore to refine, by name, and the yield. None: no ore.
    ore: Dict[str, int] = field(default_factory=dict)
    refine_rate: Optional[float] = None
    # Parts and reactions made and not used, at their Jita price.
    wasted_isk: int = 0
    # What the pilot already has of the materials, at what it costs in Jita.
    # Not part of cost_isk.
    stock_isk: int = 0
    # Units of that, by type id.
    stock_used: Dict[int, int] = field(default_factory=dict)
    # Built from a blueprint or copies the pilot has.
    own_blueprint: bool = False


# Freight --------------------------------------------------------------------


def _route_from(system_id: int) -> Optional[EveFreightRoute]:
    """The public route from a system to the price baseline (Jita)."""
    baseline = baseline_location()
    if baseline is None:
        return None
    return (
        EveFreightRoute.objects.available()
        .visible_to(None)
        .filter(
            origin_location__solar_system_id=system_id,
            destination_location__solar_system_id=baseline.solar_system_id,
        )
        .first()
    )


def _trip_isk(
    origin_system_id: int,
    destination_system_id: int,
    volume_m3: float,
    collateral_isk: int,
) -> int:
    """The freight calculator's price between two systems with no route of
    their own: whole jump freighter trips. 0 when we don't deliver there."""
    systems = read_once("freight_systems", bank_systems)
    origin = systems.get(origin_system_id)
    destination = systems.get(destination_system_id)
    if origin is None or destination is None or origin == destination:
        return 0
    settings = read_once("freight_settings", FreightPricingSettings.load)
    price = read_once("isotope_price", isotope_price)
    try:
        path = jump_path(
            origin, destination, settings, price=price, systems=systems
        )
    except FreightQuoteError:
        return 0
    _, parts = freeform_price(
        path,
        volume_m3,
        collateral_isk,
        service=STANDARD,
        settings=settings,
        price=price,
    )
    trips = math.ceil(volume_m3 / settings.capacity_m3)
    return int(parts["volume_cost"] * trips + parts["collateral"])


def freight_in_isk(facility: Facility, load: Shipment) -> int:
    """Jita to the facility: its freight route, else whole trips."""
    baseline = baseline_location()
    if baseline is None or load.m3 <= 0:
        return 0
    route = find_inbound_freight_route(facility.key)
    if route is not None:
        return route_cost_isk(route, math.ceil(load.m3), load.value_isk)
    return _trip_isk(
        baseline.solar_system_id, facility.system_id, load.m3, load.value_isk
    )


def freight_out_isk(facility: Facility, load: Shipment) -> int:
    """The finished goods, from the facility back to Jita to sell."""
    baseline = baseline_location()
    if baseline is None or load.m3 <= 0:
        return 0
    route = _route_from(facility.system_id)
    if route is not None:
        return route_cost_isk(route, math.ceil(load.m3), load.value_isk)
    return _trip_isk(
        facility.system_id, baseline.solar_system_id, load.m3, load.value_isk
    )


# What to build and what to buy ----------------------------------------------


class _Delivered:
    """What one more unit costs delivered: Jita sell plus its own freight."""

    def __init__(
        self,
        facility_key: str,
        type_ids: Iterable[int],
        options: BuildOptions,
    ):
        ids = sorted({int(tid) for tid in type_ids})
        self.prices = {
            tid: float(price) * options.material_factor
            for tid, price in jita_sell_unit_prices_by_type_id(ids).items()
            if price
        }
        self.volumes = {
            tid: eve_type_volume_m3(eve_type)
            for tid, eve_type in EveType.objects.in_bulk(ids).items()
        }
        route = (
            find_inbound_freight_route(facility_key)
            if options.freight
            else None
        )
        self.per_m3 = 0.0
        self.collateral = 0.0
        if route is not None:
            self.collateral = float(route.collateral_modifier)
            if route.route_type == EveFreightRoute.RouteType.RATE:
                self.per_m3 = float(route.isk_per_m3)

    def unit_isk(self, type_id: int) -> Optional[float]:
        price = self.prices.get(type_id)
        if price is None:
            return None
        return (
            price * (1 + self.collateral)
            + self.volumes.get(type_id, 0.0) * self.per_m3
        )


def _install_isk(job: JobPlan) -> float:
    cost = job.job_cost
    return cost.gross_cost + cost.facility_tax_isk + cost.scc_tax_isk


@dataclass(frozen=True)
class _PartCost:
    """A part's price each, both ways."""

    job: JobPlan
    buy_isk: Optional[float]
    build_isk: float
    buy: bool

    @property
    def unit_isk(self) -> float:
        return self.buy_isk if self.buy else self.build_isk


def _needed(plan: BuildPlan) -> Dict[int, int]:
    """Units of everything the plan's jobs use, less what is in stock."""
    needed: Dict[int, int] = defaultdict(int)
    for job in plan.jobs:
        for line in job.materials:
            needed[int(line.type_id)] += int(line.quantity)
    for type_id, units in plan.stock_used.items():
        needed[type_id] -= units
    return needed


def _part_costs(
    plan: BuildPlan, options: BuildOptions
) -> Tuple[Dict[int, _PartCost], Dict[int, float]]:
    """The plan's parts, each built or bought, and what one of every thing
    the plan uses costs.

    Works up from the raw materials, so a part made from parts that are
    better bought is judged with those bought. The pilot's own choice wins
    over the cheaper one. A part no structure in the system can make is
    bought whenever it has a price.
    """
    jobs = {int(job.product_type_id): job for job in plan.jobs}
    needed = _needed(plan)
    delivered = _Delivered(plan.facility_key, needed, options)
    unit_costs: Dict[int, float] = {}
    parts: Dict[int, _PartCost] = {}

    def unit_cost(type_id: int) -> float:
        if type_id in unit_costs:
            return unit_costs[type_id]
        buy = delivered.unit_isk(type_id)
        job = jobs.get(type_id)
        if job is None:
            unit_costs[type_id] = buy or 0.0
            return unit_costs[type_id]
        inputs = sum(
            line.quantity * unit_cost(int(line.type_id))
            for line in job.materials
        )
        build = (inputs + _install_isk(job)) / max(needed[type_id], 1)
        if type_id in options.buy:
            cheaper = True
        elif type_id in options.build:
            cheaper = False
        else:
            cheaper = buy is not None and buy <= build
        parts[type_id] = _PartCost(
            job=job,
            buy_isk=buy,
            build_isk=build,
            buy=buy is not None and (cheaper or not job.facility_name),
        )
        unit_costs[type_id] = parts[type_id].unit_isk
        return unit_costs[type_id]

    for type_id in needed:
        unit_cost(type_id)
    return parts, unit_costs


def _part_choices(
    plan: BuildPlan, parts: Dict[int, _PartCost]
) -> List[PartChoice]:
    """The parts this plan still needs, the largest saving first."""
    needed = _needed(plan)
    built = {int(job.product_type_id) for job in plan.jobs}
    rows = [
        PartChoice(
            type_id=type_id,
            name=part.job.product_name,
            is_reaction=part.job.activity_id == ACTIVITY_REACTION,
            quantity=needed[type_id],
            build=type_id in built,
            can_build=bool(part.job.facility_name),
            saving_isk=(
                round((part.buy_isk - part.build_isk) * needed[type_id])
                if part.buy_isk is not None
                else None
            ),
            buy_isk=(
                round(part.buy_isk * needed[type_id])
                if part.buy_isk is not None
                else None
            ),
        )
        for type_id, part in parts.items()
        if needed.get(type_id)
    ]
    rows.sort(key=lambda row: (-(row.saving_isk or 0), row.name))
    return rows


# One location ---------------------------------------------------------------


def _buy_the_rest(
    plan: BuildPlan, options: BuildOptions, replan
) -> Tuple[BuildPlan, Dict[int, _PartCost], Dict[int, float]]:
    """Buys what costs less bought, judged again on each smaller plan."""
    parts: Dict[int, _PartCost] = {}
    unit_costs: Dict[int, float] = {}
    bought: Set[int] = set()
    for _ in range(MAX_BUY_PASSES):
        judged, costs = _part_costs(plan, options)
        parts.update(judged)
        unit_costs.update(costs)
        more = {type_id for type_id, part in judged.items() if part.buy}
        if not more:
            break
        bought |= more
        plan = replan(plan, bought)
    return plan, parts, unit_costs


def _same_copy(one: InventionChoice, other: InventionChoice) -> bool:
    return (
        one.best.source.source_type_id == other.best.source.source_type_id
        and one.best.decryptor.type_id == other.best.decryptor.type_id
    )


def _best_plan(
    eve_type: EveType,
    choice: ItemChoice,
    facility: Facility,
    options: BuildOptions,
) -> Tuple[BuildPlan, Dict[int, _PartCost]]:
    """The cheapest plan here: only the parts worth building are built."""
    me, te = default_blueprint_me_te_percent(eve_type)
    kwargs = {
        "quantity": choice.quantity,
        "blueprint_me": me / 100.0,
        "blueprint_te": te / 100.0,
        "facility": facility.key,
        "build_fuel_blocks": False,
        "max_job_seconds": options.max_job_seconds,
        "part_blueprints": {
            type_id: (part_me / 100.0, part_te / 100.0)
            for type_id, part_me, part_te in options.blueprints
        },
        "stock": {
            type_id: units
            for type_id, _, units in options.stock_at(facility.key)
        },
    }

    def replan(plan: BuildPlan, bought: Set[int]) -> BuildPlan:
        smaller = plan_build(
            eve_type,
            root_blueprint=plan.root_blueprint,
            manufacturing_index=plan.manufacturing_index,
            reaction_index=plan.reaction_index,
            buy_type_ids=bought,
            **kwargs,
        )
        smaller.invention = plan.invention
        return smaller

    if choice.own_blueprint:
        blueprint = RootBlueprint(
            me=(choice.me or 0) / 100.0,
            te=(choice.te or 0) / 100.0,
            runs_per_copy=choice.copy_runs,
            owned=choice.owned,
        )
        plan = plan_build(eve_type, root_blueprint=blueprint, **kwargs)
    elif is_invented_product(eve_type.id) and not is_faction_navy_hull(
        eve_type
    ):
        plan = plan_invented_build(
            eve_type,
            request=InventionRequest(
                decryptor=choice.decryptor, skills=choice.invention_skills
            ),
            **kwargs,
        )
    else:
        plan = plan_build(eve_type, **kwargs)
    plan, parts, unit_costs = _buy_the_rest(plan, options, replan)

    if plan.invention is not None and choice.decryptor == AUTO:
        # The first quote took every part at its Jita price. Building them
        # can change which copy is the cheapest.
        quoted = quote_invention(
            eve_type,
            choice.quantity,
            facility.key,
            InventionRequest(skills=choice.invention_skills),
            material_isk=unit_costs,
        )
        if not _same_copy(quoted, plan.invention):
            plan = plan_invented_build(
                eve_type,
                request=InventionRequest(
                    decryptor=str(quoted.best.decryptor.type_id or NONE),
                    source_type_id=quoted.best.source.source_type_id,
                    skills=choice.invention_skills,
                ),
                **kwargs,
            )
            plan, parts, _ = _buy_the_rest(plan, options, replan)
    return plan, parts


def _root_job(plan: BuildPlan) -> JobPlan:
    return next(
        job
        for job in plan.jobs
        if int(job.product_type_id) == int(plan.product_type_id)
    )


def _structures(plan: BuildPlan, facility: Facility) -> List[BuildStructure]:
    """Where the plan's jobs run, the item's own job first."""
    names = [_root_job(plan).facility_name]
    names += sorted({job.facility_name for job in plan.jobs} - {names[0], ""})
    by_name = {fit.name: fit for fit in facility.structures}
    return [
        BuildStructure(
            name=name,
            type_id=by_name[name].type_id,
            location_id=by_name[name].location_id,
        )
        for name in names
        if name in by_name
    ]


def refine_rate(facility: Facility, refiner: Refiner) -> float:
    """The share of the ore's minerals a refiner gets at a location."""
    return get_facility_refine_rate(
        facility.key,
        reprocessing_level=refiner.reprocessing,
        reprocessing_efficiency_level=refiner.efficiency,
        ore_processing_level=refiner.ore,
        implant=refiner.implant,
    )


def _supplies(
    plan: BuildPlan, facility: Facility, options: BuildOptions
) -> Supplies:
    """What is bought, refined and taken from the pilot's stock."""
    stock = options.stock_at(facility.key)
    supplies = _as_ore(plan, facility, options) or Supplies()
    return add_plan_stock(supplies, plan, stock)


def _as_ore(
    plan: BuildPlan, facility: Facility, options: BuildOptions
) -> Optional[Supplies]:
    """Minerals bought as compressed ore, where something here refines it."""
    if not options.buy_ore or not facility.reprocessing.structure_name:
        return None
    tax = (
        get_facility_reprocessing_tax(facility.key)
        if options.refining_tax_percent is None
        else options.refining_tax_percent / 100
    )
    supplies = ore_supplies(
        plan,
        stock_left(options.stock_at(facility.key), plan.stock_used),
        refine_rate=refine_rate(facility, options.refiner),
        tax=tax,
    )
    # Ore without a price would count as free, so buy the minerals then.
    materials = {name for name, _ in plan.leaf_materials.values()}
    ore_names = {name for name, _ in supplies.ore.import_lines()} - materials
    ore_ids = list(
        EveType.objects.filter(name__in=ore_names).values_list("id", flat=True)
    )
    priced = jita_sell_unit_prices_by_type_id(ore_ids)
    if sum(1 for price in priced.values() if price) < len(ore_names):
        return None
    return supplies


@dataclass(frozen=True)
class PlannedItem:
    """An item's jobs and materials at one location."""

    eve_type: EveType
    market: SellMarket
    plan: BuildPlan
    supplies: Supplies


def plan_item(
    choice: ItemChoice, options: BuildOptions, facility: Facility
) -> PlannedItem:
    """The plan behind the item's row at a location."""
    item = _load_item(choice, options)
    plan, _ = _best_plan(item.eve_type, item.choice, facility, options)
    return PlannedItem(
        eve_type=item.eve_type,
        market=item.market,
        plan=plan,
        supplies=_supplies(plan, facility, options),
    )


def owns_blueprint(plan: BuildPlan) -> bool:
    return plan.root_blueprint is not None and plan.root_blueprint.owned


def _navy_blueprint(eve_type: EveType, plan: BuildPlan) -> Tuple[int, bool]:
    """(cost of a navy hull's copies, whether we know that cost)."""
    if owns_blueprint(plan) or not is_faction_navy_hull(eve_type):
        return 0, True
    cost, _ = navy_bpc_isk_for_product(
        product_type_id=eve_type.id,
        bpc_type_id=None,
        quantity=plan.quantity,
        isk_per_lp=None,
    )
    return cost, cost > 0


def _unpriced_invention(plan: BuildPlan) -> List[str]:
    if plan.invention is None:
        return []
    best = plan.invention.best
    names = [row.name for row in best.source.inputs if not row.unit_price]
    if best.decryptor.type_id and not best.decryptor.unit_price:
        names.append(best.decryptor.name)
    return names


def _copy_invention(plan: BuildPlan) -> Optional[CopyInvention]:
    if plan.invention is None:
        return None
    best = plan.invention.best
    return CopyInvention(
        source_type_id=best.source.source_type_id,
        decryptor_type_id=best.decryptor.type_id,
        decryptor_name=best.decryptor.name,
        chance=best.chance,
        runs_per_copy=best.runs_per_copy,
    )


def _wasted_isk(plan: BuildPlan) -> int:
    """What the plan's jobs make beyond what it uses: a run makes a fixed
    amount, and a reaction's is large."""
    needed = _needed(plan)
    left_over = {}
    for job in plan.jobs:
        type_id = int(job.product_type_id)
        if type_id != int(plan.product_type_id):
            made = job.runs * get_recipe(type_id).product_quantity
            left_over[type_id] = made - needed[type_id]
    prices = jita_sell_unit_prices_by_type_id(list(left_over))
    return round(
        sum(
            max(units, 0) * float(prices.get(type_id) or 0)
            for type_id, units in left_over.items()
        )
    )


def location_profit(
    eve_type: EveType,
    choice: ItemChoice,
    facility: Facility,
    market: SellMarket,
    options: BuildOptions,
) -> Optional[LocationProfit]:
    """Profit at one location, or None when nothing there can make it."""
    plan, part_costs = _best_plan(eve_type, choice, facility, options)
    if not _root_job(plan).facility_name:
        return None
    return _plan_profit(eve_type, plan, part_costs, facility, market, options)


def _plan_profit(
    eve_type: EveType,
    plan: BuildPlan,
    part_costs: Dict[int, _PartCost],
    facility: Facility,
    market: SellMarket,
    options: BuildOptions,
) -> LocationProfit:
    quantity = plan.quantity
    root = _root_job(plan)
    supplies = _supplies(plan, facility, options)
    blueprint_isk, blueprint_known = _navy_blueprint(eve_type, plan)
    cost = cost_build_plan(
        plan,
        compressed_ore=supplies.ore,
        navy_bpc_isk=blueprint_isk,
        include_line_items=False,
    )
    freight_in = freight_out = Shipment()
    if options.freight:
        freight_in = Shipment(
            cost.input_freight.volume_m3, cost.materials_jita_sell_isk
        )
    revenue = None
    if market.unit_price_isk:
        gross = market.unit_price_isk * quantity
        revenue = int(gross * (1 - SELLING_FEES_PERCENT / 100))
        if market.system_name is None and options.freight:
            freight_out = Shipment(
                eve_type_volume_m3(eve_type) * quantity, int(gross)
            )
    freight = freight_in_isk(facility, freight_in) + freight_out_isk(
        facility, freight_out
    )

    materials = round(
        (
            cost.materials_jita_sell_isk
            + cost.invention_materials_isk
            - supplies.invention_isk
        )
        * options.material_factor
    )
    jobs_and_tax = (
        cost.total_job_costs_isk
        + cost.taxes_isk
        + cost.invention_job_costs_isk
    )
    total = materials + jobs_and_tax + blueprint_isk + freight
    profit = revenue - total if revenue is not None else None

    priced = jita_sell_unit_prices_by_type_id(list(plan.leaf_materials))
    unpriced = sorted(
        name
        for type_id, (name, _) in plan.leaf_materials.items()
        if not priced.get(type_id)
    )
    unpriced += _unpriced_invention(plan)
    if not blueprint_known:
        unpriced.insert(0, f"{eve_type.name} Blueprint")
    ore = supplies.to_refine
    return LocationProfit(
        key=facility.key,
        system_name=facility.system_name,
        cost_isk=total,
        materials_isk=materials,
        jobs_and_tax_isk=jobs_and_tax,
        blueprint_isk=blueprint_isk,
        freight_isk=freight,
        revenue_isk=revenue,
        profit_isk=profit,
        margin_percent=margin_percent(profit, revenue),
        blueprint_me=round(root.blueprint_me * 100),
        blueprint_te=round(root.blueprint_te * 100),
        freight_in=freight_in,
        freight_out=freight_out,
        invention=_copy_invention(plan),
        build_type_ids=sorted(
            int(job.product_type_id)
            for job in plan.jobs
            if int(job.product_type_id) != int(eve_type.id)
        ),
        parts=_part_choices(plan, part_costs),
        structures=_structures(plan, facility),
        unpriced=unpriced,
        ore=ore,
        refine_rate=(refine_rate(facility, options.refiner) if ore else None),
        wasted_isk=_wasted_isk(plan),
        stock_isk=round(supplies.used_isk * options.material_factor),
        stock_used=supplies.used,
        own_blueprint=owns_blueprint(plan),
    )


def margin_percent(
    profit: Optional[int], revenue: Optional[int]
) -> Optional[float]:
    if profit is None or not revenue:
        return None
    return round(100 * profit / revenue, 1)


# Where it sells -------------------------------------------------------------


def _recent_sales(location: EveLocation):
    return EveMarketInferredSale.objects.filter(
        location=location,
        inferred_at__gte=timezone.now() - timedelta(days=SALES_DAYS),
    )


def sell_market(eve_type: EveType, *, in_jita: bool) -> SellMarket:
    """The staging market's lowest price, else what it sold for lately.
    Items that market doesn't trade sell in Jita."""
    location = None if in_jita else restock_location()
    if location is not None:
        sales = _recent_sales(location).filter(item=eve_type)
        totals = sales.aggregate(
            units=Sum("quantity"),
            isk=Sum(
                F("quantity") * F("price"),
                output_field=DecimalField(max_digits=40, decimal_places=2),
            ),
        )
        sold = int(totals["units"] or 0)
        price = EveMarketItemOrder.objects.filter(
            location=location, item=eve_type, is_buy_order=False
        ).aggregate(lowest=Min("price"))["lowest"]
        if price is None and sold:
            price = totals["isk"] / sold
        if price:
            return SellMarket(
                system_name=location.solar_system_name,
                unit_price_isk=float(price),
                sold=sold,
            )
    price = jita_sell_unit_prices_by_type_id([eve_type.id]).get(eve_type.id)
    return SellMarket(
        system_name=None, unit_price_isk=float(price) if price else None
    )


# The answer -----------------------------------------------------------------


def default_quantity(eve_type: EveType, recipe: Recipe) -> int:
    if recipe.activity_id == ACTIVITY_REACTION:
        runs = DEFAULT_REACTION_RUNS
    elif eve_type.eve_group_id in CAPITAL_SHIP_GROUPS:
        runs = 1
    else:
        runs = DEFAULT_RUNS
    return runs * recipe.product_quantity


@dataclass(frozen=True)
class _Item:
    eve_type: EveType
    recipe: Recipe
    # With the quantity filled in.
    choice: ItemChoice
    market: SellMarket


def _load_item(choice: ItemChoice, options: BuildOptions) -> _Item:
    """Raises LookupError when nothing makes the type."""
    eve_type = (
        EveType.objects.select_related("eve_group")
        .filter(id=choice.type_id)
        .first()
    )
    recipe = get_recipe(choice.type_id) if eve_type is not None else None
    if recipe is None:
        raise LookupError(f"Nothing makes type {choice.type_id}")
    if (
        choice.decryptor not in (AUTO, NONE)
        and not InventionDecryptor.objects.filter(
            type_id=int(choice.decryptor)
        ).exists()
    ):
        raise ValueError(f"Unknown decryptor {choice.decryptor}")
    if choice.quantity is None:
        choice = replace(choice, quantity=default_quantity(eve_type, recipe))
    is_reaction = recipe.activity_id == ACTIVITY_REACTION
    return _Item(
        eve_type,
        recipe,
        choice,
        sell_market(eve_type, in_jita=is_reaction or options.sell_in == JITA),
    )


def _month_quantity(quantity: int, step: int, market: SellMarket):
    """What sells in a month, in whole runs, when the batch is more."""
    if not market.sold:
        return None
    runs = max(1, int(market.sold * MONTH_DAYS / SALES_DAYS / step))
    return runs * step if runs * step < quantity else None


def _compute(choice: ItemChoice, options: BuildOptions) -> dict:
    item = _load_item(choice, options)
    eve_type, recipe, market = item.eve_type, item.recipe, item.market
    quantity = item.choice.quantity
    locations = []
    for facility in list_facilities():
        try:
            row = location_profit(
                eve_type, item.choice, facility, market, options
            )
        except ValueError:
            # No cost index for the system yet: leave the location out.
            logger.warning(
                "No build profit for %s at %s",
                eve_type.id,
                facility.key,
                exc_info=True,
            )
            continue
        if row is not None:
            locations.append(row)
    locations.sort(
        key=lambda row: (
            -(row.profit_isk if row.profit_isk is not None else -row.cost_isk),
            row.system_name,
        )
    )
    return {
        "type_id": eve_type.id,
        "name": eve_type.name,
        "is_ship": eve_type.eve_group.eve_category_id == CATEGORY_SHIP,
        "is_reaction": recipe.activity_id == ACTIVITY_REACTION,
        "is_invented": (
            is_invented_product(eve_type.id)
            and not is_faction_navy_hull(eve_type)
        ),
        "quantity": quantity,
        "quantity_step": recipe.product_quantity,
        "month_quantity": _month_quantity(
            quantity, recipe.product_quantity, market
        ),
        "market": {
            **asdict(market),
            "fees_percent": SELLING_FEES_PERCENT,
            "days_to_sell": (
                math.ceil(quantity * SALES_DAYS / market.sold)
                if market.sold
                else None
            ),
        },
        "locations": [asdict(row) for row in locations],
    }


def build_profit(
    choice: ItemChoice, options: BuildOptions = BuildOptions()
) -> dict:
    """Profit of building one item at every location, the best first.

    Raises LookupError when nothing makes the type, ValueError for a
    quantity out of range.
    """
    if choice.quantity is not None and not (
        1 <= choice.quantity <= MAX_QUANTITY
    ):
        raise ValueError(f"quantity must be 1 to {MAX_QUANTITY}")

    def compute() -> dict:
        with stored_data():
            return _compute(choice, options)

    return PROFIT.get_or_compute(compute, choice=choice_key(choice, options))


def cached_profit(choice: ItemChoice, options: BuildOptions) -> Optional[dict]:
    return PROFIT.get(choice=choice_key(choice, options))


# Ways to invent -------------------------------------------------------------


def _decryptor_ids() -> List[int]:
    """The decryptors with a price; one without would count as free."""
    ids = list(InventionDecryptor.objects.values_list("type_id", flat=True))
    prices = jita_sell_unit_prices_by_type_id(ids)
    return [type_id for type_id in ids if prices.get(type_id)]


def _invented(choice: ItemChoice) -> ItemChoice:
    """The item from invented copies, whatever the pilot has."""
    return replace(
        choice, decryptor=AUTO, me=None, te=None, owned=False, copy_runs=None
    )


def _compute_inventions(
    choice: ItemChoice, options: BuildOptions, facility: Facility
) -> List[dict]:
    item = _load_item(choice, options)
    rows = []
    for decryptor in (NONE, *_decryptor_ids()):
        row = location_profit(
            item.eve_type,
            replace(_invented(item.choice), decryptor=str(decryptor)),
            facility,
            item.market,
            options,
        )
        if row is not None and row.invention is not None:
            rows.append(row)
    rows.sort(
        key=lambda row: (
            -(row.profit_isk if row.profit_isk is not None else -row.cost_isk)
        )
    )
    return [
        {
            **asdict(row.invention),
            "profit_isk": row.profit_isk,
            "margin_percent": row.margin_percent,
        }
        for row in rows
    ]


def compare_inventions(
    choice: ItemChoice, options: BuildOptions, facility: Facility
) -> List[dict]:
    """The profit at one location with each decryptor, the best first."""

    def compute() -> List[dict]:
        with stored_data():
            return _compute_inventions(choice, options, facility)

    return INVENTIONS.get_or_compute(
        compute,
        choice=choice_key(
            _invented(choice),
            options,
            facility.key,
        ),
    )


# Who refines ---------------------------------------------------------------


def compare_refiners(
    choice: ItemChoice,
    options: BuildOptions,
    facility: Facility,
    refiners: Tuple[Refiner, ...],
) -> List[dict]:
    """The item's row at one location with each refiner, in their order.
    Skills change only the ore, so the item is planned once."""

    def compute() -> List[dict]:
        with stored_data():
            item = _load_item(choice, options)
            plan, parts = _best_plan(
                item.eve_type, item.choice, facility, options
            )
            return [
                asdict(
                    _plan_profit(
                        item.eve_type,
                        plan,
                        parts,
                        facility,
                        item.market,
                        replace(options, refiner=refiner),
                    )
                )
                for refiner in refiners
            ]

    return REFINERS.get_or_compute(
        compute,
        choice=choice_key(
            choice,
            replace(options, refiner=Refiner()),
            facility.key,
            refiners,
        ),
    )


# How many ------------------------------------------------------------------

# A better batch is at most this much more than the pilot asked for.
SIZE_REACH = 1.25
# The sizes up to there that are worked out: each costs a few plans.
MAX_NEAR_SIZES = 8
# One smaller and one larger batch show where the profit goes.
SMALLER, LARGER = 0.8, 1.6
# What a unit has to earn more before a pilot is told, as a share.
WORTH_CHANGING = 0.02


def _near_runs(runs: int, limit: int) -> List[int]:
    """The run counts over ``runs`` to try, spread evenly up to ``limit``.
    ``runs`` are full ones: filling the last run comes first."""
    count = min(MAX_NEAR_SIZES, limit - runs)
    return [
        runs + round((limit - runs) * step / count)
        for step in range(1, count + 1)
    ]


def _compute_sizes(
    choice: ItemChoice, options: BuildOptions, facility: Facility
) -> dict:
    item = _load_item(choice, options)
    step = item.recipe.product_quantity
    runs = math.ceil(item.choice.quantity / step)
    limit = int(item.choice.quantity * SIZE_REACH / step)
    if item.market.system_name is not None:
        # Never more than a month of sales.
        month = int((item.market.sold or 0) * MONTH_DAYS / SALES_DAYS / step)
        limit = min(limit, month)
    most = MAX_QUANTITY // step
    if item.choice.copies:
        # The pilot's own copies make no more than this.
        most = min(most, item.choice.copies * item.choice.copy_runs)
    limit = min(limit, most)
    full = item.choice.quantity // step
    near = _near_runs(full, limit) if limit > full else []
    if not near or not item.market.unit_price_isk:
        return {"sizes": [], "suggested": None}

    def size(quantity: int) -> Optional[dict]:
        row = location_profit(
            item.eve_type,
            replace(item.choice, quantity=quantity),
            facility,
            item.market,
            options,
        )
        return row and {
            "quantity": quantity,
            "wasted_isk": row.wasted_isk,
            "each_isk": round(row.profit_isk / quantity),
            "profit_isk": row.profit_isk,
            "margin_percent": row.margin_percent,
        }

    own = size(item.choice.quantity)
    if own is None:
        return {"sizes": [], "suggested": None}
    rows = sorted(
        (size(count * step) for count in near),
        key=lambda row: -row["each_isk"],
    )
    better = next(
        (
            row
            for row in rows
            if row["wasted_isk"] < own["wasted_isk"]
            and row["profit_isk"] > 0
            and row["each_isk"] - own["each_isk"]
            >= WORTH_CHANGING * abs(own["each_isk"])
            and row["each_isk"] > own["each_isk"]
        ),
        None,
    )
    if better is None:
        return {"sizes": [], "suggested": None}
    others = [row for row in rows if row is not better][:1]
    around = {
        max(1, round(runs * SMALLER)) * step,
        min(round(runs * LARGER), most) * step,
    } - {row["quantity"] for row in (own, better, *others)}
    shown = [own, better, *others, *(size(quantity) for quantity in around)]
    return {
        "sizes": sorted(shown, key=lambda row: row["quantity"]),
        "suggested": better["quantity"],
    }


def compare_sizes(
    choice: ItemChoice, options: BuildOptions, facility: Facility
) -> dict:
    """The batch up to a quarter larger that wastes less and earns the most
    each (``suggested``, None without one), and sizes to compare it with."""

    def compute() -> dict:
        with stored_data():
            return _compute_sizes(choice, options, facility)

    return SIZES.get_or_compute(
        compute, choice=choice_key(choice, options, facility.key)
    )
