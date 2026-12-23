"""What a pilot does to carry out a build, in stages: buy, ship, refine,
invent, react, build, ship back and sell.

Plain values, because a saved plan keeps them (`SavedBuildPlan.work`). A
stage that has nothing to do is left out. Reactions and builds that need each
other's output are stages of their own.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Tuple

from eveuniverse.models import EveType

from industry.helpers.blueprint_efficiency import is_faction_navy_hull
from industry.helpers.build_batch import (
    BatchRequest,
    item_options,
    without_used,
)
from industry.helpers.build_planner import JobPlan, get_recipe
from industry.helpers.build_profit import (
    PlannedItem,
    Shipment,
    freight_in_isk,
    freight_out_isk,
    owns_blueprint,
    plan_item,
)
from industry.helpers.compressed_ore import refined_output
from industry.helpers.cost_breakdown import jita_sell_unit_prices_by_type_id
from industry.helpers.facility_profiles import JobClass
from industry.helpers.freight_costs import eve_type_volume_m3
from industry.helpers.reported_facilities import Facility, get_facility
from industry.helpers.stored_data import stored_data
from industry.helpers.type_breakdown import ACTIVITY_REACTION
from industry.models import InventionOutcome

BUY = "buy"
SHIP = "ship"
REFINE = "refine"
INVENT = "invent"
REACT = "react"
BUILD = "build"
RETURN = "return"
SELL = "sell"
ORDER = (BUY, SHIP, REFINE, INVENT, REACT, BUILD, RETURN, SELL)
JOB_STAGES = (INVENT, REACT, BUILD)

ACTIVITY_COPYING = 5
ACTIVITY_INVENTION = 8


def _structure(facility: Facility, name: str) -> Optional[dict]:
    fit = next((fit for fit in facility.structures if fit.name == name), None)
    return fit and {
        "name": fit.name,
        "type_id": fit.type_id,
        "location_id": fit.location_id,
    }


def _buy_quantities(item: PlannedItem) -> Dict[str, int]:
    """What the item's materials are bought as, by name."""
    lines: Dict[str, int] = defaultdict(int)
    if item.supplies.ore is not None:
        for name, units in item.supplies.ore.import_lines():
            lines[name] += units
    else:
        for name, units in item.plan.leaf_materials.values():
            lines[name] += units
    if item.plan.invention is not None:
        best = item.plan.invention.best
        used = item.supplies.invention_used
        inputs = [
            (row.type_id, row.name, row.quantity) for row in best.source.inputs
        ]
        if best.decryptor.type_id is not None:
            inputs.append((best.decryptor.type_id, best.decryptor.name, 1))
        for type_id, name, each in inputs:
            lines[name] += each * best.buy_attempts - used.get(type_id, 0)
    return lines


def _from_stock(items: Iterable[PlannedItem]) -> List[dict]:
    """What the pilot already has of what the plan needs."""
    used: Dict[int, int] = defaultdict(int)
    for item in items:
        for type_id, units in item.supplies.used.items():
            used[type_id] += units
    names = dict(EveType.objects.filter(id__in=used).values_list("id", "name"))
    lines = [
        {"type_id": type_id, "name": names[type_id], "quantity": units}
        for type_id, units in used.items()
        if type_id in names
    ]
    return sorted(lines, key=lambda line: line["name"])


def _ore(items: Iterable[PlannedItem]) -> Dict[str, int]:
    """Ore to refine, by name: what is bought and what the pilot has."""
    total: Dict[str, int] = defaultdict(int)
    for item in items:
        for name, units in item.supplies.to_refine.items():
            total[name] += units
    return dict(total)


def _needed_from_ore(
    items: Iterable[PlannedItem], ore: Dict[str, int], bought: Dict[str, int]
) -> Dict[str, int]:
    """What the jobs need of what the ore gives, less what is bought."""
    used: Dict[str, int] = defaultdict(int)
    for item in items:
        for name, units in item.plan.leaf_materials.values():
            used[name] += units
    return {
        name: used[name] - bought.get(name, 0)
        for name in refined_output(ore, 1.0)
        if used[name] > bought.get(name, 0)
    }


def _lines(
    quantities: Dict[str, int], types: Dict[str, EveType]
) -> List[dict]:
    return [
        {
            "type_id": types[name].id if name in types else None,
            "name": name,
            "quantity": units,
        }
        for name, units in quantities.items()
        if units > 0
    ]


def _split(job: JobPlan) -> List[Tuple[int, int]]:
    """(jobs, runs in each) of a plan's job."""
    if job.job_count <= 1:
        return [(1, job.runs)]
    if not job.remainder_runs:
        return [(job.job_count, job.runs_per_job)]
    return [
        (job.job_count - 1, job.runs_per_job),
        (1, job.remainder_runs),
    ]


def _job_rows(job: JobPlan) -> List[dict]:
    return [
        {
            "type_id": int(job.product_type_id),
            "name": job.product_name,
            "blueprint_type_id": get_recipe(
                int(job.product_type_id)
            ).blueprint_type_id,
            "activity_id": job.activity_id,
            "jobs": count,
            "runs": runs,
            "seconds": round(job.duration_seconds * runs / job.runs),
        }
        for count, runs in _split(job)
    ]


def _merge(rows: List[dict]) -> List[dict]:
    """Equal jobs of several items as one row."""
    merged: Dict[tuple, dict] = {}
    for row in rows:
        key = (row["activity_id"], row["blueprint_type_id"], row["runs"])
        if key in merged:
            merged[key]["jobs"] += row["jobs"]
        else:
            merged[key] = dict(row)
    return list(merged.values())


def _rounds(jobs: List[JobPlan]) -> List[List[JobPlan]]:
    """The jobs in the order they can be started: each round uses only what
    the rounds before it made."""
    by_product = {int(job.product_type_id): job for job in jobs}
    depth: Dict[int, int] = {}

    def level(type_id: int) -> int:
        if type_id not in depth:
            depth[type_id] = 1 + max(
                (
                    level(int(line.type_id))
                    for line in by_product[type_id].materials
                    if int(line.type_id) in by_product
                ),
                default=-1,
            )
        return depth[type_id]

    rounds: Dict[int, List[JobPlan]] = defaultdict(list)
    for type_id, job in by_product.items():
        rounds[level(type_id)].append(job)
    return [rounds[number] for number in sorted(rounds)]


def _job_stages(
    kind: str, items: List[PlannedItem], facility: Facility
) -> List[dict]:
    rounds: Dict[int, List[JobPlan]] = defaultdict(list)
    for item in items:
        jobs = [
            job
            for job in item.plan.jobs
            if (job.activity_id == ACTIVITY_REACTION) == (kind == REACT)
        ]
        for number, some in enumerate(_rounds(jobs)):
            rounds[number] += some
    return [
        {
            "kind": kind,
            "structures": [
                structure
                for name in dict.fromkeys(job.facility_name for job in jobs)
                if (structure := _structure(facility, name))
            ],
            "jobs": _merge([row for job in jobs for row in _job_rows(job)]),
        }
        for _, jobs in sorted(rounds.items())
    ]


def _invent_stage(
    items: List[PlannedItem], facility: Facility
) -> Optional[dict]:
    copies, jobs = [], []
    for item in items:
        if item.plan.invention is None:
            continue
        best = item.plan.invention.best
        source = best.source
        copies.append(
            {
                "name": item.plan.product_name,
                "copies": math.ceil(best.copies_needed),
            }
        )
        if source.source_kind == InventionOutcome.SOURCE_T1_BLUEPRINT:
            jobs.append(
                {
                    "type_id": source.source_type_id,
                    "name": source.source_name,
                    "blueprint_type_id": source.source_type_id,
                    "activity_id": ACTIVITY_COPYING,
                    "jobs": 1,
                    "runs": best.buy_attempts,
                    "seconds": round(source.copy_seconds * best.buy_attempts),
                }
            )
        product = get_recipe(int(item.plan.product_type_id))
        jobs.append(
            {
                "type_id": product.blueprint_type_id,
                "name": f"{item.plan.product_name} Blueprint",
                "blueprint_type_id": source.source_type_id,
                "activity_id": ACTIVITY_INVENTION,
                "jobs": best.buy_attempts,
                "runs": 1,
                "seconds": round(source.invention_seconds),
            }
        )
    if not jobs:
        return None
    jobs.sort(key=lambda row: row["activity_id"])
    where = facility.job_bonuses(JobClass.SCIENCE).structure_name
    structure = _structure(facility, where)
    return {
        "kind": INVENT,
        "structures": [structure] if structure else [],
        "copies": copies,
        "jobs": jobs,
    }


def _shipment(lines: List[dict], types: Dict[str, EveType]) -> Shipment:
    prices = jita_sell_unit_prices_by_type_id(
        [line["type_id"] for line in lines if line["type_id"]]
    )
    return Shipment(
        sum(
            eve_type_volume_m3(types[line["name"]]) * line["quantity"]
            for line in lines
            if line["name"] in types
        ),
        round(
            sum(
                float(prices.get(line["type_id"]) or 0) * line["quantity"]
                for line in lines
            )
        ),
    )


def _ship_stage(
    kind: str, destination: str, load: Shipment, reward: int
) -> dict:
    return {
        "kind": kind,
        "destination": destination,
        "volume_m3": math.ceil(load.m3),
        "collateral_isk": load.value_isk,
        # Null where we don't deliver.
        "reward_isk": reward or None,
    }


def plan_work(request: BatchRequest, location: str) -> List[dict]:
    """The stages of building everything in the request at one location."""
    with stored_data():
        facility = get_facility(location)
        items, options = [], request.options
        for choice in request.items:
            item = plan_item(choice, item_options(choice, options), facility)
            items.append(item)
            options = without_used(options, {location: item.supplies.used})
        bought: Dict[str, int] = defaultdict(int)
        for item in items:
            for name, units in _buy_quantities(item).items():
                bought[name] += units
        ore = _ore(items)
        types = {
            eve_type.name: eve_type
            for eve_type in EveType.objects.filter(
                name__in={*bought, *ore}
            ).order_by("published")
        }
        lines = sorted(_lines(bought, types), key=lambda line: line["name"])
        stages = [
            {
                "kind": BUY,
                "lines": lines,
                "stock": _from_stock(items),
                # Faction hulls: copies come from an LP store, not Jita.
                "copies": [
                    {
                        "name": f"{item.eve_type.name} Blueprint",
                        "runs": item.plan.quantity,
                    }
                    for item in items
                    if is_faction_navy_hull(item.eve_type)
                    and not owns_blueprint(item.plan)
                ],
            }
        ]
        if request.options.freight and lines:
            load = _shipment(lines, types)
            stages.append(
                _ship_stage(
                    SHIP,
                    facility.system_name,
                    load,
                    freight_in_isk(facility, load),
                )
            )
        if ore:
            fit = facility.reprocessing
            structure = _structure(facility, fit.structure_name)
            stages.append(
                {
                    "kind": REFINE,
                    "structures": [structure] if structure else [],
                    "ore": _lines(ore, types),
                    "needed": _needed_from_ore(items, ore, bought),
                }
            )
        invent = _invent_stage(items, facility)
        if invent:
            stages.append(invent)
        stages += _job_stages(REACT, items, facility)
        stages += _job_stages(BUILD, items, facility)
        sold_in_jita = [
            item for item in items if item.market.system_name is None
        ]
        if sold_in_jita and request.options.freight:
            load = Shipment(
                sum(
                    eve_type_volume_m3(item.eve_type) * item.plan.quantity
                    for item in sold_in_jita
                ),
                int(
                    sum(
                        (item.market.unit_price_isk or 0) * item.plan.quantity
                        for item in sold_in_jita
                    )
                ),
            )
            stages.append(
                _ship_stage(
                    RETURN, "Jita", load, freight_out_isk(facility, load)
                )
            )
        stages.append({"kind": SELL})
    return stages
