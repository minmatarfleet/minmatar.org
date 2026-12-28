"""
Full manufacture + reaction job tree planner for alliance freeports.

Expands a product (default Typhoon) into explicit jobs with facility ME/TE,
ME-adjusted materials, TE-adjusted durations, and EIV-based installation costs.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from math import ceil
from typing import (
    Any,
    Callable,
    Dict,
    Iterable,
    List,
    Mapping,
    Optional,
    Set,
    Tuple,
)

from eveuniverse.models import (
    EveIndustryActivityDuration,
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
    EveMarketPrice,
    EveType,
)

from industry.helpers.cost_indices import fetch_system_cost_indices
from industry.helpers.facility_profiles import (
    FacilityBonuses,
    JobClass,
    get_facility_system_id,
    get_planner_facility,
)
from industry.helpers.industry_formulas import (
    JobCostBreakdown,
    batched_job_installation_cost,
    batched_material_quantity,
    estimated_item_value,
    job_duration_seconds,
    material_efficiency_total,
    split_runs,
    time_efficiency_multiplier,
)
from industry.helpers.stored_data import read_once
from industry.helpers.type_breakdown import (
    ACTIVITY_MANUFACTURING,
    ACTIVITY_REACTION,
    get_blueprint_or_reaction_type_id,
)

logger = logging.getLogger(__name__)

DEFAULT_PRODUCT_TYPE_ID = 644  # Typhoon

# Eve group / category hints for job classification
CATEGORY_SHIP = 6
CATEGORY_SUBSYSTEM = 32
# SDE rig target filters "Ships" (Ship + Subsystem) and "Equipment" /
# "Charges" / "Drones/Fighters" (Module, Implant, Deployable, Charge, Drone,
# Fighter). Freeport ship rigs cover the first set; no freeport fits a rig
# for the second.
SHIP_RIG_CATEGORIES = frozenset({CATEGORY_SHIP, CATEGORY_SUBSYSTEM})
EQUIPMENT_CATEGORIES = frozenset({7, 8, 18, 20, 22, 87})
GROUP_CONSTRUCTION_COMPONENTS = 334
# Narrow rig categories (facility_profiles.NARROW_RIG_CATEGORY_JOBS): the
# products a sized ship, capital, ammunition or drone rig speeds up.
# Ship hull classes by the game's rig target filters (static data,
# industryTargetFilters). A group in none of them, such as a titan, gets the
# XL ship rig only.
_SHIP_RIG_GROUPS = {
    "Basic small ships": (25, 31, 420),
    "Advanced small ships": (
        (324, 541, 830, 831, 834, 893, 1283, 1305, 1527, 1534)
    ),
    "Basic medium ships": (26, 28, 419, 463, 1201, 5087),
    "Advanced medium ships": (
        (358, 380, 540, 543, 832, 833, 894, 906, 963, 1202, 1972)
    ),
    "Medium ships": (4902,),
    "Basic large ships": (27, 513, 941),
    "Advanced large ships": (898, 900, 902),
    "Capital ships": (485, 547, 883, 1538, 4594, 5120),
}
SHIP_RIG_GROUP_CATEGORY = {
    group_id: category
    for category, group_ids in _SHIP_RIG_GROUPS.items()
    for group_id in group_ids
}
# Every capital hull, whatever rig speeds it up.
CAPITAL_SHIP_GROUPS = frozenset(
    {
        30,  # Titan
        485,  # Dreadnought
        513,  # Freighter
        547,  # Carrier
        659,  # Supercarrier
        883,  # Capital Industrial Ship
        902,  # Jump Freighter
        1538,  # Force Auxiliary
        4594,  # Lancer Dreadnought
    }
)
GROUP_CAPITAL_CONSTRUCTION_COMPONENTS = 873
GROUP_ADVANCED_CAPITAL_CONSTRUCTION_COMPONENTS = 913
CATEGORY_CHARGE = 8
DRONE_CATEGORIES = frozenset({18, 87})  # Drone, Fighter
GROUP_FUEL_BLOCK = 1136
# Composite / hybrid / biochemical reaction intermediates
GROUP_COMPOSITE = 429
GROUP_HYBRID_POLYMERS = 974
GROUP_BIOCHEMICAL = 712


class JobBucket(str, Enum):
    END_PRODUCT = "end_products"
    ADVANCED_COMPONENTS = "advanced_components"
    FIRST_STAGE_REACTIONS = "first_stage_reactions"
    SECOND_STAGE_REACTIONS = "second_stage_reactions"
    OTHER = "other"


@dataclass
class Recipe:
    blueprint_type_id: int
    activity_id: int
    product_type_id: int
    product_name: str
    product_quantity: int
    base_time: int
    materials: List[Tuple[int, str, int]]  # type_id, name, qty_per_run
    # The product's group and category, so a plan needn't look them up again.
    group_id: Optional[int] = None
    category_id: Optional[int] = None


@dataclass
class MaterialLine:
    type_id: int
    name: str
    quantity: int
    base_quantity_per_run: int


@dataclass
class JobPlan:
    product_type_id: int
    product_name: str
    activity_id: int
    job_class: JobClass
    bucket: JobBucket
    runs: int
    facility_name: str
    blueprint_me: float
    blueprint_te: float
    me_total: float
    te_multiplier: float
    materials: List[MaterialLine]
    duration_seconds: float
    job_cost: JobCostBreakdown
    eiv: float
    job_count: int = 1
    runs_per_job: int = 0
    remainder_runs: int = 0


@dataclass(frozen=True)
class RootBlueprint:
    """Blueprint used for the root product only (an invented or supplied copy).

    ``me``/``te`` are fractions. ``runs_per_copy`` caps each root job at the
    copy's runs, because blueprint copies can't be merged into one job.
    Every other job in the tree keeps the plan's ``blueprint_me/te``.
    """

    me: float
    te: float
    runs_per_copy: Optional[int] = None
    # The builder has it already: it costs nothing.
    owned: bool = False


# (ME, TE) fractions of a part's blueprint, by product type id.
PartBlueprints = Mapping[int, Tuple[float, float]]


@dataclass
class BuildPlan:
    product_type_id: int
    product_name: str
    quantity: int
    blueprint_me: float
    blueprint_te: float
    facility_key: str
    system_id: int
    manufacturing_index: float
    reaction_index: float
    indices_from_esi: bool = True
    jobs: List[JobPlan] = field(default_factory=list)
    leaf_materials: Dict[int, Tuple[str, int]] = field(default_factory=dict)
    # Set when the root is built from a copy, not the tree's BPOs.
    root_blueprint: Optional[RootBlueprint] = None
    # industry.helpers.invention.InventionPlan for invented T2/T3 roots.
    invention: Optional[Any] = None
    # Units of each material and part taken from the builder's stock.
    stock_used: Dict[int, int] = field(default_factory=dict)

    @property
    def total_duration_seconds(self) -> float:
        return sum(j.duration_seconds for j in self.jobs)

    @property
    def total_job_cost_isk(self) -> int:
        return sum(j.job_cost.total for j in self.jobs)

    def jobs_by_bucket(self) -> Dict[JobBucket, List[JobPlan]]:
        out: Dict[JobBucket, List[JobPlan]] = {b: [] for b in JobBucket}
        for job in self.jobs:
            out[job.bucket].append(job)
        return out

    def bucket_duration_seconds(self) -> Dict[JobBucket, float]:
        return {
            bucket: sum(j.duration_seconds for j in jobs)
            for bucket, jobs in self.jobs_by_bucket().items()
        }


@dataclass
class SkillSettings:
    industry_level: int = 5
    advanced_industry_level: int = 5
    reaction_skill_level: int = 5
    implant_te: float = 0.0


def resolve_product(name_or_id: str) -> EveType:
    """Resolve a product by type ID or exact/partial name."""
    text = name_or_id.strip()
    if text.isdigit():
        eve_type = EveType.objects.filter(id=int(text)).first()
        if eve_type is None:
            raise ValueError(f"Unknown type id {text}")
        return eve_type
    qs = EveType.objects.filter(name__iexact=text, published=True)
    if qs.count() == 1:
        return qs.get()
    qs = EveType.objects.filter(name__icontains=text, published=True)
    if qs.count() == 1:
        return qs.get()
    if qs.exists():
        names = ", ".join(qs.values_list("name", flat=True)[:8])
        raise ValueError(f"Ambiguous product {text!r}. Matches: {names}")
    raise ValueError(f"Unknown product {text!r}")


def _get_recipe(product_type_id: int) -> Optional[Recipe]:
    return read_once(
        ("recipe", product_type_id), lambda: _load_recipe(product_type_id)
    )


def _load_recipe(product_type_id: int) -> Optional[Recipe]:
    product = (
        EveType.objects.select_related("eve_group")
        .filter(id=product_type_id)
        .first()
    )
    if product is None:
        return None
    # Ensures industry activity rows are loaded from SDE when available.
    get_blueprint_or_reaction_type_id(product)

    products = list(
        EveIndustryActivityProduct.objects.filter(
            product_eve_type_id=product_type_id,
            activity_id__in=(ACTIVITY_MANUFACTURING, ACTIVITY_REACTION),
        )
    )
    if not products:
        return None

    manuf = [p for p in products if p.activity_id == ACTIVITY_MANUFACTURING]
    chosen = manuf[0] if manuf else products[0]

    duration = (
        EveIndustryActivityDuration.objects.filter(
            eve_type_id=chosen.eve_type_id,
            activity_id=chosen.activity_id,
        )
        .values_list("time", flat=True)
        .first()
    )
    if duration is None:
        duration = 0

    mats = list(
        EveIndustryActivityMaterial.objects.filter(
            eve_type_id=chosen.eve_type_id,
            activity_id=chosen.activity_id,
        ).select_related("material_eve_type")
    )
    materials = [
        (m.material_eve_type_id, m.material_eve_type.name, m.quantity)
        for m in mats
    ]
    return Recipe(
        blueprint_type_id=chosen.eve_type_id,
        activity_id=chosen.activity_id,
        product_type_id=product_type_id,
        product_name=product.name,
        product_quantity=chosen.quantity or 1,
        base_time=int(duration),
        materials=materials,
        group_id=product.eve_group_id,
        category_id=(
            product.eve_group.eve_category_id if product.eve_group else None
        ),
    )


def get_recipe(product_type_id: int) -> Optional[Recipe]:
    """The blueprint or reaction recipe that makes this type, if any."""
    return _get_recipe(product_type_id)


def _product_group_category(
    recipe: Recipe,
) -> Tuple[Optional[int], Optional[int]]:
    if recipe.group_id is not None:
        return recipe.group_id, recipe.category_id
    row = (
        EveType.objects.filter(id=recipe.product_type_id)
        .values_list("eve_group_id", "eve_group__eve_category_id")
        .first()
    )
    return row if row is not None else (None, None)


def _narrow_rig_category(
    job_class: JobClass, group_id: Optional[int], category_id: Optional[int]
) -> Optional[str]:
    """The product's narrow rig category, if a narrower rig applies to it."""
    if job_class == JobClass.SHIP_MANUFACTURING:
        # The medium T2 rigs take every subsystem, by category.
        if category_id == CATEGORY_SUBSYSTEM:
            return "Advanced medium ships"
        return SHIP_RIG_GROUP_CATEGORY.get(group_id)
    if job_class == JobClass.COMPONENT_MANUFACTURING:
        if group_id == GROUP_CAPITAL_CONSTRUCTION_COMPONENTS:
            return "Capital components"
        if group_id == GROUP_ADVANCED_CAPITAL_CONSTRUCTION_COMPONENTS:
            return "Advanced capital components"
        return None
    if job_class == JobClass.EQUIPMENT_MANUFACTURING:
        if category_id == CATEGORY_CHARGE:
            return "Ammunition"
        if category_id in DRONE_CATEGORIES:
            return "Drones and fighters"
    return None


def classify_job(
    recipe: Recipe, root_type_id: int
) -> Tuple[JobClass, Optional[str]]:
    """Which freeport rig set a job uses, from the SDE rig target filters,
    and the product's narrow rig category (capital ships and components,
    ammunition, drones and fighters), if it has one.

    Ships and subsystems use the ship rigs; modules, charges, drones and the
    rest of the Equipment filters use the equipment rigs. Any other root
    (fuel blocks, structures, components) keeps the ship profile it always
    had; every other job is component manufacturing.
    """
    if recipe.activity_id == ACTIVITY_REACTION:
        return JobClass.REACTION, None
    group_id, category_id = _product_group_category(recipe)
    if category_id in SHIP_RIG_CATEGORIES:
        job_class = JobClass.SHIP_MANUFACTURING
    elif category_id in EQUIPMENT_CATEGORIES:
        job_class = JobClass.EQUIPMENT_MANUFACTURING
    elif recipe.product_type_id == root_type_id:
        job_class = JobClass.SHIP_MANUFACTURING
    else:
        job_class = JobClass.COMPONENT_MANUFACTURING
    return job_class, _narrow_rig_category(job_class, group_id, category_id)


def classify_job_class(recipe: Recipe, root_type_id: int) -> JobClass:
    """The planner's job-class rule (see `classify_job`)."""
    return classify_job(recipe, root_type_id)[0]


def resolve_cost_indices(
    facility: str,
    *,
    manufacturing_index: Optional[float] = None,
    reaction_index: Optional[float] = None,
    system_id: Optional[int] = None,
) -> Tuple[float, float, int]:
    """
    Resolve manufacturing/reaction indices for a facility.

    Uses the facility profile's solar system and cached ESI values (unless both
    indexes are explicitly overridden).
    """
    resolved_system_id = (
        int(system_id)
        if system_id is not None
        else get_facility_system_id(facility)
    )
    if manufacturing_index is not None and reaction_index is not None:
        return (
            float(manufacturing_index),
            float(reaction_index),
            resolved_system_id,
        )

    live_mfg, live_rxn = fetch_system_cost_indices(resolved_system_id)
    return (
        (
            float(manufacturing_index)
            if manufacturing_index is not None
            else live_mfg
        ),
        float(reaction_index) if reaction_index is not None else live_rxn,
        resolved_system_id,
    )


def _adjusted_prices(type_ids: Iterable[int]) -> Dict[int, float]:
    """ESI markets/prices adjusted_price values used for job-install EIV."""
    ids = list(set(type_ids))
    if not ids:
        return {}
    return {
        type_id: float(price or 0.0)
        for type_id, price in EveMarketPrice.objects.filter(
            eve_type_id__in=ids
        ).values_list("eve_type_id", "adjusted_price")
    }


def adjusted_prices(type_ids: Iterable[int]) -> Dict[int, float]:
    """ESI adjusted prices for job-install EIV (public for invention fees)."""
    return _adjusted_prices(type_ids)


def _assign_buckets(
    jobs_meta: Dict[int, Tuple[Recipe, int, JobClass]],
    root_type_id: int,
) -> Dict[int, JobBucket]:
    """Classify each planned product into Ravworks-style buckets."""
    reaction_ids = {
        pid
        for pid, (recipe, _, _) in jobs_meta.items()
        if recipe.activity_id == ACTIVITY_REACTION
    }
    manufacturing_inputs: Set[int] = set()
    for recipe, _, _ in jobs_meta.values():
        if recipe.activity_id == ACTIVITY_MANUFACTURING:
            for mid, _, _ in recipe.materials:
                manufacturing_inputs.add(mid)

    second_stage = {pid for pid in reaction_ids if pid in manufacturing_inputs}
    first_stage = reaction_ids - second_stage

    buckets: Dict[int, JobBucket] = {}
    for pid, (recipe, _, _) in jobs_meta.items():
        if pid == root_type_id:
            buckets[pid] = JobBucket.END_PRODUCT
        elif pid in first_stage:
            buckets[pid] = JobBucket.FIRST_STAGE_REACTIONS
        elif pid in second_stage:
            buckets[pid] = JobBucket.SECOND_STAGE_REACTIONS
        elif (
            _product_group_category(recipe)[0] == GROUP_CONSTRUCTION_COMPONENTS
        ):
            buckets[pid] = JobBucket.ADVANCED_COMPONENTS
        else:
            buckets[pid] = JobBucket.OTHER
    return buckets


def _resolve_root_product(product: EveType | str | int) -> EveType:
    if isinstance(product, EveType):
        return product
    if isinstance(product, int):
        return resolve_product(str(product))
    return resolve_product(product)


def _stabilize_demand(
    *,
    root_id: int,
    quantity: int,
    blueprint_me: float,
    blueprint_te: float,
    job_bonuses: Callable[[Recipe], Tuple[JobClass, FacilityBonuses]],
    is_buildable,
    recipe_for,
    max_runs_per_job: Optional[int] = None,
    root_blueprint: Optional[RootBlueprint] = None,
    max_job_seconds: Optional[float] = None,
    skills: Optional[SkillSettings] = None,
    part_blueprints: Optional[PartBlueprints] = None,
    stock: Optional[Mapping[int, int]] = None,
) -> Tuple[Dict[int, int], Dict[int, Tuple[Recipe, int, JobClass]]]:
    """Iterate until run counts stabilize (ME can change upstream demand).

    The demand includes what is taken from ``stock``; the jobs don't."""
    demand: Dict[int, int] = defaultdict(int)
    demand[root_id] = quantity
    jobs_meta: Dict[int, Tuple[Recipe, int, JobClass]] = {}

    for _ in range(40):
        new_demand: Dict[int, int] = defaultdict(int)
        new_demand[root_id] = quantity
        next_jobs: Dict[int, Tuple[Recipe, int, JobClass]] = {}

        for type_id, needed in list(demand.items()):
            if not is_buildable(type_id):
                continue
            recipe = recipe_for(type_id)
            if recipe is None:
                continue
            if stock and type_id != root_id:
                needed -= stock.get(type_id, 0)
                if needed <= 0:
                    continue
            runs = ceil(needed / recipe.product_quantity)
            job_class, bonuses = job_bonuses(recipe)
            bp_me, bp_te, job_runs_cap = _job_blueprint(
                type_id=type_id,
                recipe=recipe,
                root_id=root_id,
                blueprint_me=blueprint_me,
                blueprint_te=blueprint_te,
                max_runs_per_job=max_runs_per_job,
                root_blueprint=root_blueprint,
                part_blueprints=part_blueprints,
            )
            job_runs_cap = _cap_job_time(
                job_runs_cap,
                recipe,
                _te_multiplier(
                    recipe, bp_te, bonuses, skills or SkillSettings()
                ),
                max_job_seconds,
            )
            me_total = material_efficiency_total(
                bp_me, bonuses.role_me, bonuses.rig_me
            )
            next_jobs[type_id] = (recipe, runs, job_class)
            for mid, _, base_qty in recipe.materials:
                new_demand[mid] += batched_material_quantity(
                    runs, base_qty, me_total, job_runs_cap
                )

        if next_jobs == jobs_meta and new_demand == demand:
            break
        jobs_meta = next_jobs
        demand = new_demand
    else:
        logger.warning("Build plan demand did not fully stabilize")

    return demand, jobs_meta


def _job_blueprint(
    *,
    type_id: int,
    recipe: Recipe,
    root_id: int,
    blueprint_me: float,
    blueprint_te: float,
    max_runs_per_job: Optional[int],
    root_blueprint: Optional[RootBlueprint],
    part_blueprints: Optional[PartBlueprints],
) -> Tuple[float, float, Optional[int]]:
    """(ME, TE, runs cap) for one job: reactions 0/0, root copy, the
    builder's own original of a part, else the plan's BPO."""
    if recipe.activity_id == ACTIVITY_REACTION:
        return 0.0, 0.0, max_runs_per_job
    if root_blueprint is not None and type_id == root_id:
        cap = (
            root_blueprint.runs_per_copy
            if root_blueprint.runs_per_copy
            else max_runs_per_job
        )
        return root_blueprint.me, root_blueprint.te, cap
    if part_blueprints and type_id in part_blueprints:
        return *part_blueprints[type_id], max_runs_per_job
    return blueprint_me, blueprint_te, max_runs_per_job


def _te_multiplier(
    recipe: Recipe,
    blueprint_te: float,
    bonuses: FacilityBonuses,
    skills: SkillSettings,
) -> float:
    return time_efficiency_multiplier(
        blueprint_te,
        bonuses.role_te,
        bonuses.rig_te,
        industry_level=skills.industry_level,
        advanced_industry_level=skills.advanced_industry_level,
        reaction_skill_level=skills.reaction_skill_level,
        implant_te=skills.implant_te,
        is_reaction=recipe.activity_id == ACTIVITY_REACTION,
    )


def _cap_job_time(
    runs_cap: Optional[int],
    recipe: Recipe,
    te_multiplier: float,
    max_job_seconds: Optional[float],
) -> Optional[int]:
    """The runs cap, lowered so no job runs longer than ``max_job_seconds``.
    One run is never split, however long it takes."""
    per_run = recipe.base_time * te_multiplier
    if not max_job_seconds or per_run <= 0:
        return runs_cap
    in_time = max(1, int(max_job_seconds // per_run))
    return min(runs_cap, in_time) if runs_cap else in_time


def _build_job_plan(
    *,
    type_id: int,
    recipe: Recipe,
    runs: int,
    job_class: JobClass,
    bucket: JobBucket,
    bonuses: FacilityBonuses,
    blueprint_me: float,
    blueprint_te: float,
    skills: SkillSettings,
    prices: Dict[int, float],
    manufacturing_index: float,
    reaction_index: float,
    max_runs_per_job: Optional[int] = None,
    root_id: int = 0,
    root_blueprint: Optional[RootBlueprint] = None,
    max_job_seconds: Optional[float] = None,
    part_blueprints: Optional[PartBlueprints] = None,
) -> JobPlan:
    is_reaction = recipe.activity_id == ACTIVITY_REACTION
    bp_me, bp_te, max_runs_per_job = _job_blueprint(
        type_id=type_id,
        recipe=recipe,
        root_id=root_id,
        blueprint_me=blueprint_me,
        blueprint_te=blueprint_te,
        max_runs_per_job=max_runs_per_job,
        root_blueprint=root_blueprint,
        part_blueprints=part_blueprints,
    )
    me_total = material_efficiency_total(
        bp_me, bonuses.role_me, bonuses.rig_me
    )
    te_mult = _te_multiplier(recipe, bp_te, bonuses, skills)
    max_runs_per_job = _cap_job_time(
        max_runs_per_job, recipe, te_mult, max_job_seconds
    )
    materials = [
        MaterialLine(
            type_id=mid,
            name=name,
            quantity=batched_material_quantity(
                runs, base_qty, me_total, max_runs_per_job
            ),
            base_quantity_per_run=base_qty,
        )
        for mid, name, base_qty in recipe.materials
    ]
    eiv = estimated_item_value(
        [
            (base_qty, prices.get(mid, 0.0))
            for mid, _, base_qty in recipe.materials
        ],
        runs,
    )
    index = reaction_index if is_reaction else manufacturing_index
    cost = batched_job_installation_cost(
        eiv,
        runs,
        max_runs_per_job,
        system_cost_index=index,
        structure_isk_bonus=bonuses.structure_isk_bonus,
        facility_tax=bonuses.facility_tax,
        scc_surcharge=bonuses.scc_surcharge,
        system_cost_bonus=bonuses.system_cost_bonus,
    )
    split = split_runs(runs, max_runs_per_job)
    return JobPlan(
        product_type_id=type_id,
        product_name=recipe.product_name,
        activity_id=recipe.activity_id,
        job_class=job_class,
        bucket=bucket,
        runs=runs,
        facility_name=bonuses.structure_name,
        blueprint_me=bp_me,
        blueprint_te=bp_te,
        me_total=me_total,
        te_multiplier=te_mult,
        materials=materials,
        duration_seconds=job_duration_seconds(recipe.base_time, runs, te_mult),
        job_cost=cost,
        eiv=eiv,
        job_count=split.job_count,
        runs_per_job=split.runs_per_job,
        remainder_runs=split.remainder,
    )


def _collect_leaf_materials(
    demand: Dict[int, int],
    is_buildable,
) -> Dict[int, Tuple[str, int]]:
    leaves = {
        type_id: qty
        for type_id, qty in demand.items()
        if qty > 0 and not is_buildable(type_id)
    }
    names = dict(
        EveType.objects.filter(id__in=leaves).values_list("id", "name")
    )
    return {
        type_id: (names.get(type_id) or str(type_id), qty)
        for type_id, qty in leaves.items()
    }


def _cached_recipe(
    type_id: int, cache: Dict[int, Optional[Recipe]]
) -> Optional[Recipe]:
    if type_id not in cache:
        cache[type_id] = _get_recipe(type_id)
    return cache[type_id]


def _skips_intermediate_fuel(
    type_id: int,
    *,
    build_fuel_blocks: bool,
    fuel_type_ids: Set[int],
    root_id: int,
) -> bool:
    # Always manufacture the root (e.g. fuel-block industry orders).
    # build_fuel_blocks=False only skips intermediate fuel-block inputs.
    return (
        not build_fuel_blocks
        and type_id in fuel_type_ids
        and type_id != root_id
    )


def _has_wanted_descendant(
    type_id: int,
    *,
    recipe_for: Callable[[int], Optional[Recipe]],
    excluded: Set[int],
    fuel_type_ids: Set[int],
    root_id: int,
    build_fuel_blocks: bool,
    cache: Dict[int, bool],
) -> bool:
    """True if some non-excluded, non-fuel recipe sits under this type."""
    if type_id in cache:
        return cache[type_id]
    visiting: Set[int] = set()

    def walk(tid: int) -> bool:
        if tid in visiting:
            return False
        visiting.add(tid)
        recipe = recipe_for(tid)
        if recipe is None:
            return False
        for mid, _, _ in recipe.materials:
            if _skips_intermediate_fuel(
                mid,
                build_fuel_blocks=build_fuel_blocks,
                fuel_type_ids=fuel_type_ids,
                root_id=root_id,
            ):
                continue
            child = recipe_for(mid)
            if child is None:
                continue
            if mid not in excluded:
                return True
            if walk(mid):
                return True
        return False

    result = walk(type_id)
    cache[type_id] = result
    return result


def _is_job_buildable(
    type_id: int,
    *,
    recipe_for: Callable[[int], Optional[Recipe]],
    excluded: Set[int],
    fuel_type_ids: Set[int],
    root_id: int,
    build_fuel_blocks: bool,
    wanted_cache: Dict[int, bool],
) -> bool:
    if _skips_intermediate_fuel(
        type_id,
        build_fuel_blocks=build_fuel_blocks,
        fuel_type_ids=fuel_type_ids,
        root_id=root_id,
    ):
        return False
    if recipe_for(type_id) is None:
        return False
    if type_id in excluded:
        return _has_wanted_descendant(
            type_id,
            recipe_for=recipe_for,
            excluded=excluded,
            fuel_type_ids=fuel_type_ids,
            root_id=root_id,
            build_fuel_blocks=build_fuel_blocks,
            cache=wanted_cache,
        )
    return True


def plan_build(
    product: EveType | str | int,
    quantity: int = 1,
    blueprint_me: float = 0.10,
    blueprint_te: float = 0.20,
    facility: str = "amamake",
    skills: Optional[SkillSettings] = None,
    manufacturing_index: Optional[float] = None,
    reaction_index: Optional[float] = None,
    system_id: Optional[int] = None,
    build_fuel_blocks: bool = True,
    exclude_type_ids: Optional[Iterable[int]] = None,
    max_runs_per_job: Optional[int] = None,
    root_blueprint: Optional[RootBlueprint] = None,
    buy_type_ids: Optional[Iterable[int]] = None,
    max_job_seconds: Optional[float] = None,
    part_blueprints: Optional[PartBlueprints] = None,
    stock: Optional[Mapping[int, int]] = None,
) -> BuildPlan:
    """
    Expand `product` into a full job tree at the given facility profile.

    blueprint_me / blueprint_te are fractions (0.10 = ME 10, 0.20 = TE 20).
    Only applied to manufacturing jobs (reactions have no BP ME/TE).

    Cost indexes default to live ESI values for the facility's system
    (Amamake / Basgerin). Pass both manufacturing_index and reaction_index
    only for offline/tests.

    Types in ``exclude_type_ids`` are treated as imported leaves (subtree not
    expanded), matching ``build_fuel_blocks=False`` for intermediate fuel-block
    groups. If a descendant of an excluded type is *not* excluded (the user
    wants to build it), ancestors are still expanded so that job stays in the
    plan.     The root product is always expanded when it has a recipe — including
    when the order itself is a fuel block.

    ``max_runs_per_job`` splits every job into blueprint-copy sized batches
    before material and install-cost rounding. Omit it for one job.

    ``root_blueprint`` builds the root from a copy (an invented or supplied
    T2/T3 BPC): its ME/TE replace ``blueprint_me/te`` for the root job only,
    and its runs cap the root's jobs. Omit it to keep one blueprint for all.

    ``buy_type_ids`` are always bought, even when something below them is
    built for another part. ``exclude_type_ids`` gives way there instead.

    ``max_job_seconds`` splits jobs that would run longer than that.

    ``part_blueprints`` are the (ME, TE) fractions of the builder's own
    originals, by product, where those differ from the plan's.

    ``stock`` is what the builder has, by type: materials and finished parts.
    It is used before anything is bought or built. The product itself never
    comes from stock.
    """
    if quantity <= 0:
        raise ValueError("quantity must be positive")

    root = _resolve_root_product(product)
    skills = skills or SkillSettings()
    # One facility for the whole plan; every job reads its bonuses.
    planner_facility = get_planner_facility(facility)
    indices_overridden = (
        manufacturing_index is not None and reaction_index is not None
    )
    manufacturing_index, reaction_index, resolved_system_id = (
        resolve_cost_indices(
            facility,
            manufacturing_index=manufacturing_index,
            reaction_index=reaction_index,
            system_id=(
                system_id
                if system_id is not None
                else planner_facility.system_id
            ),
        )
    )

    fuel_type_ids: Set[int] = read_once(
        "fuel_block_ids",
        lambda: set(
            EveType.objects.filter(eve_group_id=GROUP_FUEL_BLOCK).values_list(
                "id", flat=True
            )
        ),
    )
    excluded: Set[int] = {int(tid) for tid in (exclude_type_ids or [])}
    excluded.discard(int(root.id))
    root_id = int(root.id)

    bought: Set[int] = {int(tid) for tid in (buy_type_ids or [])}
    bought.discard(root_id)

    recipe_cache: Dict[int, Optional[Recipe]] = {}
    wanted_descendant_cache: Dict[int, bool] = {}
    job_cache: Dict[int, Tuple[JobClass, FacilityBonuses]] = {}

    def job_bonuses(recipe: Recipe) -> Tuple[JobClass, FacilityBonuses]:
        type_id = int(recipe.product_type_id)
        if type_id not in job_cache:
            job_class, category = classify_job(recipe, root_id)
            job_cache[type_id] = (
                job_class,
                planner_facility.job_bonuses(job_class, category),
            )
        return job_cache[type_id]

    def recipe_for(type_id: int) -> Optional[Recipe]:
        return _cached_recipe(type_id, recipe_cache)

    def is_buildable(type_id: int) -> bool:
        if type_id in bought:
            return False
        return _is_job_buildable(
            type_id,
            recipe_for=recipe_for,
            excluded=excluded,
            fuel_type_ids=fuel_type_ids,
            root_id=root_id,
            build_fuel_blocks=build_fuel_blocks,
            wanted_cache=wanted_descendant_cache,
        )

    demand, jobs_meta = _stabilize_demand(
        root_id=root.id,
        quantity=quantity,
        blueprint_me=blueprint_me,
        blueprint_te=blueprint_te,
        job_bonuses=job_bonuses,
        is_buildable=is_buildable,
        recipe_for=recipe_for,
        max_runs_per_job=max_runs_per_job,
        root_blueprint=root_blueprint,
        max_job_seconds=max_job_seconds,
        skills=skills,
        part_blueprints=part_blueprints,
        stock=stock,
    )
    stock_used = {
        type_id: min(units, stock[type_id])
        for type_id, units in (demand.items() if stock else ())
        if type_id != root_id and units > 0 and stock.get(type_id, 0) > 0
    }
    buckets = _assign_buckets(jobs_meta, root.id)

    all_mat_ids: List[int] = []
    for recipe, _, _ in jobs_meta.values():
        all_mat_ids.extend(mid for mid, _, _ in recipe.materials)
    prices = _adjusted_prices(all_mat_ids)

    job_plans: List[JobPlan] = [
        _build_job_plan(
            type_id=type_id,
            recipe=recipe,
            runs=runs,
            job_class=job_class,
            bucket=buckets[type_id],
            bonuses=job_bonuses(recipe)[1],
            blueprint_me=blueprint_me,
            blueprint_te=blueprint_te,
            skills=skills,
            prices=prices,
            manufacturing_index=manufacturing_index,
            reaction_index=reaction_index,
            max_runs_per_job=max_runs_per_job,
            root_id=root_id,
            root_blueprint=root_blueprint,
            max_job_seconds=max_job_seconds,
            part_blueprints=part_blueprints,
        )
        for type_id, (recipe, runs, job_class) in sorted(
            jobs_meta.items(), key=lambda item: item[1][0].product_name
        )
    ]

    return BuildPlan(
        product_type_id=root.id,
        product_name=root.name,
        quantity=quantity,
        blueprint_me=blueprint_me,
        blueprint_te=blueprint_te,
        facility_key=facility,
        system_id=resolved_system_id,
        manufacturing_index=manufacturing_index,
        reaction_index=reaction_index,
        indices_from_esi=not indices_overridden,
        jobs=job_plans,
        leaf_materials=_collect_leaf_materials(
            {
                type_id: units - stock_used.get(type_id, 0)
                for type_id, units in demand.items()
            },
            is_buildable,
        ),
        root_blueprint=root_blueprint,
        stock_used=stock_used,
    )


def plan_to_dict(plan: BuildPlan) -> Dict[str, Any]:
    """JSON-serializable representation of a build plan."""
    return {
        "product": {
            "type_id": plan.product_type_id,
            "name": plan.product_name,
            "quantity": plan.quantity,
        },
        "blueprint_me": plan.blueprint_me,
        "blueprint_te": plan.blueprint_te,
        "facility": plan.facility_key,
        "system_id": plan.system_id,
        "manufacturing_index": plan.manufacturing_index,
        "reaction_index": plan.reaction_index,
        "indices_from_esi": plan.indices_from_esi,
        "total_duration_seconds": plan.total_duration_seconds,
        "total_job_cost_isk": plan.total_job_cost_isk,
        "bucket_durations": {
            b.value: secs for b, secs in plan.bucket_duration_seconds().items()
        },
        "jobs": [
            {
                "product_type_id": j.product_type_id,
                "product_name": j.product_name,
                "activity_id": j.activity_id,
                "job_class": j.job_class.value,
                "bucket": j.bucket.value,
                "runs": j.runs,
                "job_count": j.job_count,
                "runs_per_job": j.runs_per_job,
                "remainder_runs": j.remainder_runs,
                "facility": j.facility_name,
                "blueprint_me": j.blueprint_me,
                "blueprint_te": j.blueprint_te,
                "me_total": j.me_total,
                "te_multiplier": j.te_multiplier,
                "duration_seconds": j.duration_seconds,
                "eiv": j.eiv,
                "job_cost_isk": j.job_cost.total,
                "materials": [
                    {
                        "type_id": m.type_id,
                        "name": m.name,
                        "quantity": m.quantity,
                    }
                    for m in j.materials
                ],
            }
            for j in plan.jobs
        ],
        "leaf_materials": [
            {"type_id": tid, "name": name, "quantity": qty}
            for tid, (name, qty) in sorted(
                plan.leaf_materials.items(), key=lambda x: x[1][0]
            )
        ],
    }
