"""What a build plan takes from the pilot's own stock, and what is left to
buy for it: ore they have is refined first, and what they have of the rest
isn't bought. What they have costs nothing; refining it still pays tax."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Dict, Iterable, Optional

from industry.helpers.build_options import StockLine
from industry.helpers.build_planner import BuildPlan
from industry.helpers.compressed_ore import (
    CompressedOrePlan,
    build_compressed_ore_plan,
    reprocess_output,
)
from industry.helpers.cost_breakdown import jita_sell_unit_prices_by_type_id
from industry.helpers.plan_stock import (
    apply_stock_to_compressed_ore_plan,
    credit_reprocessed_ore_stock,
)


@dataclass
class Supplies:
    # What is bought, as ore; None buys the plan's materials as they are.
    ore: Optional[CompressedOrePlan] = None
    # Everything to refine by name, the pilot's own ore too.
    to_refine: Dict[str, int] = field(default_factory=dict)
    # Units taken from stock, by type id.
    used: Dict[int, int] = field(default_factory=dict)
    # The part of that which is datacores, decryptors and relics.
    invention_used: Dict[int, int] = field(default_factory=dict)
    # What the used materials cost in Jita.
    used_isk: float = 0.0
    # The part of that for `invention_used`.
    invention_isk: float = 0.0


def _ore_to_refine(ore: CompressedOrePlan) -> Dict[str, int]:
    return {
        **ore.belt_ore_compressed,
        **ore.moon_ore_compressed,
        **ore.ice_compressed,
    }


def ore_supplies(
    plan: BuildPlan,
    stock: Iterable[StockLine],
    *,
    refine_rate: float,
    tax: float,
) -> Supplies:
    """The plan's minerals as ore, less the ore in stock."""
    leaf = dict(plan.leaf_materials)
    ids = {name: type_id for type_id, name, _ in stock}
    by_type = {type_id: units for type_id, _, units in stock}
    by_name = {name: units for _, name, units in stock}

    def as_ore() -> CompressedOrePlan:
        return build_compressed_ore_plan(
            dict(leaf.values()), refine_rate=refine_rate, reprocessing_tax=tax
        )

    full = as_ore()
    refined = credit_reprocessed_ore_stock(
        leaf,
        by_type,
        by_name,
        name_to_type_id=ids,
        refine_rate_for=lambda _name: refine_rate,
        # What is bought anyway is matched one to one below.
        listed=_ore_to_refine(full),
    )
    if refined:
        full = as_ore()
    left = deepcopy(full)
    taken = apply_stock_to_compressed_ore_plan(
        left, by_name, name_to_type_id=ids
    )
    to_refine = _ore_to_refine(full)
    # The tax is on everything refined, not only on what is bought.
    left.reprocessing_tax = tax
    left.refines_own_ore = bool(to_refine or refined)
    for row in refined:
        to_refine[row.name] = to_refine.get(row.name, 0) + row.used
        for name, units in reprocess_output(
            row.name, row.used, refine_rate
        ).items():
            left.expected_minerals[name] = (
                left.expected_minerals.get(name, 0) + units
            )
    used: Dict[int, int] = {}
    for row in (*refined, *taken):
        used[row.type_id] = used.get(row.type_id, 0) + row.used
    return Supplies(ore=left, to_refine=to_refine, used=used)


def stock_left(
    stock: Iterable[StockLine], used: Dict[int, int]
) -> tuple[StockLine, ...]:
    """The stock without what a plan uses of it."""
    return tuple(
        (type_id, name, units - used.get(type_id, 0))
        for type_id, name, units in stock
        if units > used.get(type_id, 0)
    )


def add_plan_stock(
    supplies: Supplies, plan: BuildPlan, stock: Iterable[StockLine]
) -> Supplies:
    """Counts the plan's own use of the stock and its invention's, and what
    all of it is worth."""
    for type_id, units in plan.stock_used.items():
        supplies.used[type_id] = supplies.used.get(type_id, 0) + units
    prices = jita_sell_unit_prices_by_type_id(list(supplies.used))
    supplies.used_isk = sum(
        units * float(prices.get(type_id) or 0)
        for type_id, units in supplies.used.items()
    )
    if plan.invention is None or not stock:
        return supplies
    best = plan.invention.best
    has = {row[0]: row[2] for row in stock_left(stock, supplies.used)}
    inputs = [
        (row.type_id, row.quantity, row.unit_price)
        for row in best.source.inputs
    ]
    if best.decryptor.type_id is not None:
        inputs.append((best.decryptor.type_id, 1, best.decryptor.unit_price))
    for type_id, each, price in inputs:
        units = min(has.get(type_id, 0), each * best.buy_attempts)
        if units:
            supplies.used[type_id] = supplies.used.get(type_id, 0) + units
            supplies.invention_used[type_id] = units
            # The plan's cost counts the attempts it takes on average.
            supplies.invention_isk += price * min(
                units, each * best.expected_attempts
            )
    supplies.used_isk += supplies.invention_isk
    return supplies
