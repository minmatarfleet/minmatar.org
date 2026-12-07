"""Price every reaction formula at each alliance refinery (hourly snapshot).

Ported from the ISK guide's research script (reactions_calc.py + rx_swing.py):

- Formulas: eveuniverse activity 11 (reaction) blueprints with a run of an
  hour or more (CCP's 6-minute "Test Reaction" entries are left out) and a
  published product.
- Refineries: public reported locations fitted with a reactor rig. The hull
  is the location's type; an unscanned type (Auner) follows its rig size,
  since only a Tatara takes L-Set reactor rigs and only an Athanor M-Set.
- time/run = base × (1 − 4% × Reactions V) × hull (Tatara 0.75) × each rig
  that covers the product's group (security-band bonus from
  ``structures.capabilities``).
- materials are rounded per job: a slot runs one job of as many runs as fit
  in a day, each input max(runs, ceil(round(qty × runs × rig ME, 2))).
- job fee = EIV × (reaction index × (1 + FW bonus) + 4% SCC + facility
  tax), EIV from ESI adjusted prices of the base inputs.
- revenue = output × Jita sell × (1 − 4%) on sell orders, × Jita buy ×
  (1 − 4%) sold at once. Inputs are bought at Jita sell.
- Jita prices come from the shared pricing pipeline (docs/market-pricing.md):
  the live Jita book (``baseline_book``), falling back to Forge history.
  Volume and the 90-day swing come from Forge daily history, which this
  rebuild keeps fresh for every reaction type with
  ``enqueue_history_for_types``.
- 90-day swing: each day's net per slot-day from that day's average trade
  prices (today's input rounding and job fee), carrying the last price over
  days without trades.
"""

from __future__ import annotations

import logging
import math
import statistics
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Tuple

from django.utils import timezone
from eveuniverse.models import (
    EveIndustryActivityDuration,
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
    EveMarketPrice,
    EveSolarSystem,
    EveType,
)

from eveonline.helpers.db_sync import replace_with_bulk_create
from eveonline.models import EveLocation
from industry.helpers.cost_breakdown import jita_sell_unit_prices_by_type_id
from industry.helpers.facility_profiles import ATHANOR_TYPE_ID, TATARA_TYPE_ID
from industry.helpers.industry_formulas import job_installation_cost
from industry.helpers.reported_facilities import (
    DEFAULT_FACILITY_TAX,
    HULLS,
    system_cost_bonuses,
)
from industry.models import IndustryReactionSnapshot, IndustrySystemCostIndex
from market.helpers.pricing import (
    baseline_book,
    baseline_region_id,
    enqueue_history_for_types,
    get_history_averages_by_type_id,
    get_volume_by_type_id,
)
from market.models.history import EveMarketItemHistory
from structures import capabilities as caps

logger = logging.getLogger(__name__)

REACTION_ACTIVITY_ID = 11
# Shorter formulas are CCP's 6-minute test reactions.
MIN_FORMULA_SECONDS = 3600
REACTIONS_SKILL_LEVEL = 5
REACTIONS_SKILL_BONUS = 0.04
JOB_SECONDS = 24 * 3600
SCC_SURCHARGE = 0.04
# Sales tax plus broker fee on a sell order; sales tax on an instant sale.
SELL_ORDER_FEE = 0.04
INSTANT_SELL_FEE = 0.04
VOLUME_DAYS = 30
SWING_DAYS = 90
# Refetch a reaction type's Forge history when its latest day is older.
HISTORY_MAX_AGE_DAYS = 2

# Product groups by what players call them.
GROUP_KEYS: Dict[int, str] = {
    428: "intermediate",
    429: "composite",
    712: "booster",
    974: "polymer",
    4096: "neurolink",
    4932: "mineral",
}
# Reactor rig categories (structures.capabilities) -> the product groups
# they speed up (CCP's engineering_rig_affected_group_ids). None: every one.
RIG_CATEGORY_GROUPS: Dict[str, Optional[frozenset]] = {
    "Composite, biochemical and hybrid reactions": None,
    "Biochemical reactions": frozenset({712, 4096}),
    "Composite reactions": frozenset({428, 429, 4932}),
    "Hybrid reactions": frozenset({974}),
}
HULL_KEYS = {TATARA_TYPE_ID: "tatara", ATHANOR_TYPE_ID: "athanor"}


@dataclass(frozen=True)
class Formula:
    blueprint_id: int
    product_id: int
    name: str
    group_id: int
    out_qty: int
    base_time: int
    inputs: Tuple[Tuple[int, int], ...]


@dataclass(frozen=True)
class RigEffect:
    groups: Optional[frozenset]
    materials: float  # fraction, 0.024 = 2.4%
    time: float


@dataclass(frozen=True)
class Refinery:
    location: EveLocation
    structure: str
    security: Optional[float]
    rigs: Tuple[RigEffect, ...]
    cost_index: float
    system_cost_bonus: float
    facility_tax: float

    @property
    def time_multiplier(self) -> float:
        return 1.0 - HULLS[_hull_type_id(self.structure)].reaction_te

    def rig_multipliers(self, group_id: int) -> Tuple[float, float]:
        """(time, materials) multipliers for a product group."""
        time, materials = 1.0, 1.0
        for rig in self.rigs:
            if rig.groups is None or group_id in rig.groups:
                time *= 1.0 - rig.time
                materials *= 1.0 - rig.materials
        return time, materials


def _hull_type_id(structure: str) -> int:
    return next(tid for tid, key in HULL_KEYS.items() if key == structure)


# Formulas --------------------------------------------------------------------


def load_formulas() -> List[Formula]:
    """Every reaction formula eveuniverse holds, with a published product."""
    durations = dict(
        EveIndustryActivityDuration.objects.filter(
            activity_id=REACTION_ACTIVITY_ID, time__gte=MIN_FORMULA_SECONDS
        ).values_list("eve_type_id", "time")
    )
    products = {
        bp: (product, qty)
        for bp, product, qty in EveIndustryActivityProduct.objects.filter(
            activity_id=REACTION_ACTIVITY_ID, eve_type_id__in=durations
        ).values_list("eve_type_id", "product_eve_type_id", "quantity")
    }
    inputs: Dict[int, List[Tuple[int, int]]] = {}
    for bp, material, qty in EveIndustryActivityMaterial.objects.filter(
        activity_id=REACTION_ACTIVITY_ID, eve_type_id__in=durations
    ).values_list("eve_type_id", "material_eve_type_id", "quantity"):
        inputs.setdefault(bp, []).append((int(material), int(qty)))
    types = {
        tid: (name, group_id)
        for tid, name, group_id in EveType.objects.filter(
            id__in=[p for p, _ in products.values()], published=True
        ).values_list("id", "name", "eve_group_id")
    }
    formulas = []
    for bp, (product, qty) in products.items():
        if product not in types or not inputs.get(bp):
            continue
        name, group_id = types[product]
        formulas.append(
            Formula(
                blueprint_id=int(bp),
                product_id=int(product),
                name=name,
                group_id=int(group_id or 0),
                out_qty=int(qty),
                base_time=int(durations[bp]),
                inputs=tuple(sorted(inputs[bp])),
            )
        )
    return sorted(formulas, key=lambda f: f.name)


# Refineries ------------------------------------------------------------------


def _is_reactor_rig(name: str) -> bool:
    rule = caps.rig_rule(name)
    return rule is not None and rule.kind == "reactor"


def _reactor_rigs(location: EveLocation) -> List[str]:
    return [
        module.get("name", "")
        for module in location.fitting or []
        if module.get("slot") == "rig"
        and _is_reactor_rig(module.get("name", ""))
    ]


def _structure_key(location: EveLocation, rig_names: List[str]) -> str:
    if location.type_id in HULL_KEYS:
        return HULL_KEYS[location.type_id]
    # Only a Tatara takes L-Set reactor rigs; only an Athanor M-Set.
    if any("L-Set" in name for name in rig_names):
        return "tatara"
    return "athanor"


def _rig_effects(
    rig_names: Iterable[str], security: Optional[float]
) -> Tuple[RigEffect, ...]:
    effects = []
    for name in rig_names:
        for row in caps.rig_bonuses(name, security):
            category = row["category"]
            if category not in RIG_CATEGORY_GROUPS:
                continue
            effects.append(
                RigEffect(
                    groups=RIG_CATEGORY_GROUPS[category],
                    materials=(row.get("materials") or 0.0) / 100.0,
                    time=(row.get("time") or 0.0) / 100.0,
                )
            )
    return tuple(effects)


def load_refineries() -> List[Refinery]:
    """Public reported locations with a reactor rig fitted."""
    locations = [
        (location, _reactor_rigs(location))
        for location in EveLocation.objects.filter(
            audience=EveLocation.AUDIENCE_PUBLIC
        ).order_by("location_name")
    ]
    locations = [(loc, rigs) for loc, rigs in locations if rigs]
    system_ids = {loc.solar_system_id for loc, _ in locations}
    securities = dict(
        EveSolarSystem.objects.filter(id__in=system_ids).values_list(
            "id", "security_status"
        )
    )
    indices = dict(
        IndustrySystemCostIndex.objects.filter(
            solar_system_id__in=system_ids
        ).values_list("solar_system_id", "reaction")
    )
    bonuses = system_cost_bonuses(system_ids)
    refineries = []
    for location, rig_names in locations:
        security = securities.get(location.solar_system_id)
        tax = location.industry_facility_tax
        refineries.append(
            Refinery(
                location=location,
                structure=_structure_key(location, rig_names),
                security=security,
                rigs=_rig_effects(rig_names, security),
                cost_index=float(indices.get(location.solar_system_id, 0.0)),
                system_cost_bonus=float(
                    bonuses.get(location.solar_system_id, 0.0)
                ),
                facility_tax=(
                    DEFAULT_FACILITY_TAX if tax is None else float(tax)
                ),
            )
        )
    return refineries


# Prices ----------------------------------------------------------------------


@dataclass(frozen=True)
class Market:
    sell: Dict[int, float]
    buy: Dict[int, float]
    adjusted: Dict[int, float]
    daily_volume: Dict[int, float]
    # {type_id: [average price per day]} over the swing window, or None
    # where a type has no trade at or before the window's first day.
    series: Dict[int, Optional[List[float]]]
    history_to: Optional[date]


def _daily_series(
    type_ids: List[int], today: date
) -> Tuple[Dict[int, Optional[List[float]]], Optional[date]]:
    # Read a month before the window so its first days carry a price over.
    start = today - timedelta(days=SWING_DAYS + 30)
    by_type: Dict[int, Dict[date, float]] = {tid: {} for tid in type_ids}
    for item_id, day, average in EveMarketItemHistory.objects.filter(
        region_id=baseline_region_id(),
        item_id__in=type_ids,
        date__gte=start,
    ).values_list("item_id", "date", "average"):
        if average is not None:
            by_type[int(item_id)][day] = float(average)
    latest = max((max(h) for h in by_type.values() if h), default=None)
    if latest is None:
        return {tid: None for tid in type_ids}, None
    days = [
        latest - timedelta(days=SWING_DAYS - 1 - i) for i in range(SWING_DAYS)
    ]
    series: Dict[int, Optional[List[float]]] = {}
    for tid, history in by_type.items():
        last = None
        for day in sorted(history):
            if day < days[0]:
                last = history[day]
        values: List[Optional[float]] = []
        for day in days:
            if day in history:
                last = history[day]
            values.append(last)
        series[tid] = None if any(v is None for v in values) else values
    return series, latest


def load_market(type_ids: Iterable[int]) -> Market:
    ids = sorted({int(t) for t in type_ids})
    today = timezone.now().date()
    enqueue_history_for_types(
        ids, stale_before=today - timedelta(days=HISTORY_MAX_AGE_DAYS)
    )
    sell = {
        tid: float(price)
        for tid, price in jita_sell_unit_prices_by_type_id(ids).items()
    }
    book = baseline_book(ids)
    buy = {
        tid: float(row.buy)
        for tid, row in book.items()
        if row.buy is not None and row.buy > 0
    }
    missing_buy = [tid for tid in ids if tid not in buy]
    for tid, price in get_history_averages_by_type_id(missing_buy).items():
        buy[tid] = float(price)
    adjusted = {
        int(tid): float(price)
        for tid, price in EveMarketPrice.objects.filter(
            eve_type_id__in=ids, adjusted_price__isnull=False
        ).values_list("eve_type_id", "adjusted_price")
    }
    volume = {
        tid: total / VOLUME_DAYS
        for tid, total in get_volume_by_type_id(ids, days=VOLUME_DAYS).items()
    }
    series, history_to = _daily_series(ids, today)
    return Market(sell, buy, adjusted, volume, series, history_to)


# Figures ---------------------------------------------------------------------


def _percentile(values: List[float], p: float) -> float:
    xs = sorted(values)
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def _swing(
    formula: Formula,
    market: Market,
    material_multiplier: float,
    job_fee_run: float,
    runs_per_day: float,
) -> Optional[dict]:
    product = market.series.get(formula.product_id)
    inputs = [(qty, market.series.get(tid)) for tid, qty in formula.inputs]
    if product is None or any(s is None for _, s in inputs):
        return None
    nets = []
    for k in range(SWING_DAYS):
        run = (
            formula.out_qty * product[k] * (1 - SELL_ORDER_FEE)
            - material_multiplier * sum(q * s[k] for q, s in inputs)
            - job_fee_run
        )
        nets.append(run * runs_per_day)
    return {
        "profit_days": sum(1 for x in nets if x > 0),
        "days": SWING_DAYS,
        "p10": round(_percentile(nets, 0.1)),
        "median": round(statistics.median(nets)),
        "p90": round(_percentile(nets, 0.9)),
    }


def formula_row(
    formula: Formula, refinery: Refinery, market: Market
) -> Optional[dict]:
    """One formula's figures at one refinery, or None when a price is missing."""
    ids = [formula.product_id] + [tid for tid, _ in formula.inputs]
    if any(market.sell.get(tid, 0) <= 0 for tid in ids):
        return None
    rig_time, rig_materials = refinery.rig_multipliers(formula.group_id)
    time_run = (
        formula.base_time
        * (1 - REACTIONS_SKILL_BONUS * REACTIONS_SKILL_LEVEL)
        * refinery.time_multiplier
        * rig_time
    )
    runs = max(1, int(JOB_SECONDS // time_run))
    job_input_cost = 0.0
    for tid, qty in formula.inputs:
        need = max(runs, math.ceil(round(qty * runs * rig_materials, 2)))
        job_input_cost += need * market.sell[tid]
    input_run = job_input_cost / runs
    eiv_run = sum(
        qty * market.adjusted.get(tid, 0.0) for tid, qty in formula.inputs
    )
    job_fee_run = float(
        job_installation_cost(
            eiv_run,
            system_cost_index=refinery.cost_index,
            facility_tax=refinery.facility_tax,
            scc_surcharge=SCC_SURCHARGE,
            system_cost_bonus=refinery.system_cost_bonus,
        ).total
    )
    sell = market.sell[formula.product_id]
    buy = market.buy.get(formula.product_id, 0.0)
    revenue_sell = formula.out_qty * sell * (1 - SELL_ORDER_FEE)
    revenue_instant = formula.out_qty * buy * (1 - INSTANT_SELL_FEE)
    runs_day = 86400 / time_run
    net_run = revenue_sell - input_run - job_fee_run
    net_run_instant = revenue_instant - input_run - job_fee_run
    base_now = sum(qty * market.sell[tid] for tid, qty in formula.inputs)
    material_multiplier = input_run / base_now if base_now else 1.0
    return {
        "type_id": formula.product_id,
        "name": formula.name,
        "group": GROUP_KEYS.get(formula.group_id, "other"),
        "blueprint_id": formula.blueprint_id,
        "out_qty": formula.out_qty,
        "time_per_run_seconds": round(time_run),
        "runs_per_day_per_slot": round(runs_day, 3),
        "job_runs": runs,
        "input_cost_per_run": round(input_run),
        "job_fee_per_run": round(job_fee_run),
        "revenue_per_run_sell": round(revenue_sell),
        "revenue_per_run_instant": round(revenue_instant),
        "net_per_slot_day": round(net_run * runs_day),
        "net_per_slot_day_instant": round(net_run_instant * runs_day),
        "input_capital_per_slot": round(job_input_cost + job_fee_run * runs),
        "jita_sell": sell,
        "jita_buy": buy,
        "market_runs_per_day": round(
            market.daily_volume.get(formula.product_id, 0.0) / formula.out_qty,
            2,
        ),
        "swing": _swing(
            formula, market, material_multiplier, job_fee_run, runs_day
        ),
    }


def rebuild_reaction_snapshots() -> int:
    """Replace every refinery's snapshot. Returns how many were written."""
    formulas = load_formulas()
    refineries = load_refineries()
    if not refineries:
        # No public refinery has a reactor rig any more: drop the old ones.
        replace_with_bulk_create(
            delete_queryset=IndustryReactionSnapshot.objects.all(),
            instances=[],
        )
        logger.info("Reaction snapshot cleared: no refineries")
        return 0
    if not formulas:
        logger.info("Reaction snapshot skipped: no reaction formulas")
        return 0
    market = load_market(
        {f.product_id for f in formulas}
        | {tid for f in formulas for tid, _ in f.inputs}
    )
    now = timezone.now()
    snapshots = []
    for refinery in refineries:
        location = refinery.location
        rows = [
            row
            for row in (formula_row(f, refinery, market) for f in formulas)
            if row is not None
        ]
        snapshots.append(
            IndustryReactionSnapshot(
                location_id=location.location_id,
                name=location.short_name or location.location_name,
                solar_system_id=location.solar_system_id,
                solar_system_name=location.solar_system_name,
                structure=refinery.structure,
                cost_index=refinery.cost_index,
                system_cost_bonus=refinery.system_cost_bonus,
                facility_tax=refinery.facility_tax,
                history_to=market.history_to,
                rows=rows,
                generated_at=now,
            )
        )
    replace_with_bulk_create(
        delete_queryset=IndustryReactionSnapshot.objects.all(),
        instances=snapshots,
    )
    logger.info(
        "Rebuilt reaction snapshots: %s refineries, %s formulas",
        len(snapshots),
        len(formulas),
    )
    return len(snapshots)
