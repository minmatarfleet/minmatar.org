"""What building an item earns at each of our locations.

Answers "is this worth making, and where?" before anyone makes a plan. For
every planner facility it works out which parts are cheaper to build than to
buy, costs that plan with freight, and compares it with what the item sells
for: the lowest price at our staging market, or Jita for reactions and for
items our market doesn't trade.
"""

from __future__ import annotations

import logging
import math
from collections import defaultdict
from dataclasses import asdict, dataclass, field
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
from industry.helpers.build_planner import (
    CAPITAL_SHIP_GROUPS,
    CATEGORY_SHIP,
    BuildPlan,
    JobPlan,
    Recipe,
    get_recipe,
    plan_build,
)
from industry.helpers.compressed_ore import build_compressed_ore_plan
from industry.helpers.cost_breakdown import jita_sell_unit_prices_by_type_id
from industry.helpers.facility_profiles import get_facility_reprocessing_tax
from industry.helpers.freight_costs import (
    eve_type_volume_m3,
    find_inbound_freight_route,
)
from industry.helpers.invention_planner import (
    is_invented_product,
    plan_invented_build,
)
from industry.helpers.plan_costing import (
    cost_build_plan,
    navy_bpc_isk_for_product,
)
from industry.helpers.reported_facilities import Facility, list_facilities
from industry.helpers.reprocessing_skills import resolve_refine_rate
from industry.helpers.stored_data import read_once, stored_data
from industry.helpers.type_breakdown import ACTIVITY_REACTION
from market.helpers.pricing import baseline_location
from market.helpers.restock import restock_location
from market.models import EveMarketInferredSale
from market.models.item import EveMarketItemOrder

logger = logging.getLogger(__name__)

# Sales tax and broker fees, taken off what the item sells for.
SELLING_FEES_PERCENT = 5.0
SALES_DAYS = 28
# A bought part can leave another part's job too small to be worth it, so the
# choice is made again on the smaller plan, a few times at most.
MAX_BUY_PASSES = 4
MAX_QUANTITY = 10_000_000
# Runs a first look assumes, before the pilot says how many.
DEFAULT_RUNS = 10
DEFAULT_REACTION_RUNS = 100

CACHE_SECONDS = 5 * 60
PROFIT = CachedRollup(
    key="industry:build_profit:v1:{type_id}:{quantity}",
    ttl=CACHE_SECONDS,
    lock_key="industry:build_profit:computing:{type_id}:{quantity}",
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
class LocationProfit:
    key: str
    system_name: str
    # Everything it takes to build and deliver: the four costs added up.
    cost_isk: int
    materials_isk: int
    jobs_and_tax_isk: int
    blueprint_isk: int
    freight_isk: int
    # None when the item has no price.
    profit_isk: Optional[int]
    margin_percent: Optional[float]
    # The parts that are cheaper to build here than to buy.
    build_type_ids: List[int] = field(default_factory=list)
    structures: List[BuildStructure] = field(default_factory=list)
    # Things the plan needs that have no price, so they count as free.
    unpriced: List[str] = field(default_factory=list)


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


def _freight_in(facility: Facility, volume_m3: float, value_isk: int) -> int:
    """Jita to the facility, for a lane without a freight route."""
    baseline = baseline_location()
    if baseline is None or volume_m3 <= 0:
        return 0
    return _trip_isk(
        baseline.solar_system_id, facility.system_id, volume_m3, value_isk
    )


def _freight_out(facility: Facility, volume_m3: float, value_isk: int) -> int:
    """The finished goods, from the facility back to Jita to sell."""
    baseline = baseline_location()
    if baseline is None or volume_m3 <= 0:
        return 0
    route = _route_from(facility.system_id)
    if route is not None:
        return route_cost_isk(route, math.ceil(volume_m3), value_isk)
    return _trip_isk(
        facility.system_id, baseline.solar_system_id, volume_m3, value_isk
    )


# What to build and what to buy ----------------------------------------------


class _Delivered:
    """What one more unit costs delivered: Jita sell plus its own freight."""

    def __init__(self, facility_key: str, type_ids: Iterable[int]):
        ids = sorted({int(tid) for tid in type_ids})
        self.prices = {
            tid: float(price)
            for tid, price in jita_sell_unit_prices_by_type_id(ids).items()
            if price
        }
        self.volumes = {
            tid: eve_type_volume_m3(eve_type)
            for tid, eve_type in EveType.objects.in_bulk(ids).items()
        }
        route = find_inbound_freight_route(facility_key)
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


def parts_to_buy(plan: BuildPlan) -> Set[int]:
    """The plan's parts that cost less bought than built.

    Works up from the raw materials, so a part made from parts that are
    better bought is judged with those bought. A part no structure in the
    system can make is bought whenever it has a price.
    """
    jobs = {int(job.product_type_id): job for job in plan.jobs}
    needed: Dict[int, int] = defaultdict(int)
    for job in plan.jobs:
        for line in job.materials:
            needed[int(line.type_id)] += int(line.quantity)
    delivered = _Delivered(plan.facility_key, needed)
    unit_costs: Dict[int, float] = {}
    bought: Set[int] = set()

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
        if buy is not None and (buy <= build or not job.facility_name):
            bought.add(type_id)
            build = buy
        unit_costs[type_id] = build
        return build

    for type_id in needed:
        unit_cost(type_id)
    return bought


# One location ---------------------------------------------------------------


def _best_plan(
    eve_type: EveType,
    quantity: int,
    facility: Facility,
) -> BuildPlan:
    """The cheapest plan here: only the parts worth building are built."""
    me, te = default_blueprint_me_te_percent(eve_type)
    kwargs = {
        "quantity": quantity,
        "blueprint_me": me / 100.0,
        "blueprint_te": te / 100.0,
        "facility": facility.key,
        "build_fuel_blocks": False,
    }
    if is_invented_product(eve_type.id) and not is_faction_navy_hull(eve_type):
        plan = plan_invented_build(eve_type, **kwargs)
    else:
        plan = plan_build(eve_type, **kwargs)
    invention = plan.invention
    bought: Set[int] = set()
    for _ in range(MAX_BUY_PASSES):
        more = parts_to_buy(plan)
        if not more:
            break
        bought |= more
        plan = plan_build(
            eve_type,
            root_blueprint=plan.root_blueprint,
            manufacturing_index=plan.manufacturing_index,
            reaction_index=plan.reaction_index,
            buy_type_ids=bought,
            **kwargs,
        )
    plan.invention = invention
    return plan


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


def _ore_plan(plan: BuildPlan, facility: Facility):
    """Minerals bought as compressed ore, where something here refines it."""
    if not facility.reprocessing.structure_name:
        return None
    rate, _, _ = resolve_refine_rate(
        facility.key, character=None, use_reprocessing_implants=False
    )
    needs = {name: qty for name, qty in plan.leaf_materials.values()}
    ore = build_compressed_ore_plan(
        needs,
        refine_rate=rate,
        reprocessing_tax=get_facility_reprocessing_tax(facility.key),
    )
    # Ore without a price would count as free, so buy the minerals then.
    ore_names = {name for name, _ in ore.import_lines()} - set(needs)
    ore_ids = list(
        EveType.objects.filter(name__in=ore_names).values_list("id", flat=True)
    )
    priced = jita_sell_unit_prices_by_type_id(ore_ids)
    if sum(1 for price in priced.values() if price) < len(ore_names):
        return None
    return ore


def _navy_blueprint(eve_type: EveType, quantity: int) -> Tuple[int, bool]:
    """(cost of a navy hull's copies, whether we know that cost)."""
    if not is_faction_navy_hull(eve_type):
        return 0, True
    cost, _ = navy_bpc_isk_for_product(
        product_type_id=eve_type.id,
        bpc_type_id=None,
        quantity=quantity,
        isk_per_lp=None,
    )
    return cost, cost > 0


def _location_profit(
    eve_type: EveType,
    quantity: int,
    facility: Facility,
    market: SellMarket,
) -> Optional[LocationProfit]:
    """Profit at one location, or None when nothing there can make it."""
    plan = _best_plan(eve_type, quantity, facility)
    if not _root_job(plan).facility_name:
        return None
    blueprint_isk, blueprint_known = _navy_blueprint(eve_type, quantity)
    cost = cost_build_plan(
        plan,
        compressed_ore=_ore_plan(plan, facility),
        navy_bpc_isk=blueprint_isk,
        include_line_items=False,
    )
    freight = cost.input_freight.isk
    if not cost.input_freight.has_route:
        freight = _freight_in(
            facility,
            cost.input_freight.volume_m3,
            cost.materials_jita_sell_isk,
        )
    revenue = None
    if market.unit_price_isk:
        gross = market.unit_price_isk * quantity
        revenue = int(gross * (1 - SELLING_FEES_PERCENT / 100))
        if market.system_name is None:
            freight += _freight_out(
                facility, eve_type_volume_m3(eve_type) * quantity, int(gross)
            )

    materials = cost.materials_jita_sell_isk + cost.invention_materials_isk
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
    if not blueprint_known:
        unpriced.insert(0, f"{eve_type.name} Blueprint")
    return LocationProfit(
        key=facility.key,
        system_name=facility.system_name,
        cost_isk=total,
        materials_isk=materials,
        jobs_and_tax_isk=jobs_and_tax,
        blueprint_isk=blueprint_isk,
        freight_isk=freight,
        profit_isk=profit,
        margin_percent=(
            round(100 * profit / revenue, 1)
            if profit is not None and revenue
            else None
        ),
        build_type_ids=sorted(
            int(job.product_type_id)
            for job in plan.jobs
            if int(job.product_type_id) != int(eve_type.id)
        ),
        structures=_structures(plan, facility),
        unpriced=unpriced,
    )


# Where it sells -------------------------------------------------------------


def _recent_sales(location: EveLocation):
    return EveMarketInferredSale.objects.filter(
        location=location,
        inferred_at__gte=timezone.now() - timedelta(days=SALES_DAYS),
    )


def sell_market(eve_type: EveType, *, is_reaction: bool) -> SellMarket:
    """The staging market's lowest price, else what it sold for lately.
    Reactions, and items that market doesn't trade, sell in Jita."""
    location = None if is_reaction else restock_location()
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


def _default_quantity(eve_type: EveType, recipe: Recipe) -> int:
    if recipe.activity_id == ACTIVITY_REACTION:
        runs = DEFAULT_REACTION_RUNS
    elif eve_type.eve_group_id in CAPITAL_SHIP_GROUPS:
        runs = 1
    else:
        runs = DEFAULT_RUNS
    return runs * recipe.product_quantity


def _compute(type_id: int, quantity: Optional[int]) -> dict:
    eve_type = (
        EveType.objects.select_related("eve_group").filter(id=type_id).first()
    )
    recipe = get_recipe(type_id) if eve_type is not None else None
    if recipe is None:
        raise LookupError(f"Nothing makes type {type_id}")
    if quantity is None:
        quantity = _default_quantity(eve_type, recipe)
    is_reaction = recipe.activity_id == ACTIVITY_REACTION
    market = sell_market(eve_type, is_reaction=is_reaction)
    locations = []
    for facility in list_facilities():
        try:
            row = _location_profit(eve_type, quantity, facility, market)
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
        "quantity": quantity,
        "quantity_step": recipe.product_quantity,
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


def build_profit(type_id: int, quantity: Optional[int] = None) -> dict:
    """Profit of building ``quantity`` at every location, the best first.

    Raises LookupError when nothing makes the type, ValueError for a
    quantity out of range.
    """
    if quantity is not None and not 1 <= quantity <= MAX_QUANTITY:
        raise ValueError(f"quantity must be 1 to {MAX_QUANTITY}")

    def compute() -> dict:
        with stored_data():
            return _compute(type_id, quantity)

    # Quantity 0 in the key is the usual batch.
    return PROFIT.get_or_compute(
        compute, type_id=type_id, quantity=quantity or 0
    )
