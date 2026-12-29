"""Planner facilities from the reported locations and their scanned fits.

A facility is a solar system with at least one reported industry structure
(`EveLocation`). Each job class runs in the structure there that does it
best, with the bonuses its hull and scanned rigs give in the system's
security band. Rig bonuses come from `structures.capabilities`, the same
numbers the structure cards show, so the location page and the planner
always agree.

What a scan can't show lives next to it: each location's facility and
reprocessing taxes (`EveLocation.industry_facility_tax`,
`EveLocation.reprocessing_tax`, empty for the freeport defaults below) and
each system's faction warfare cost bonus (`IndustrySystemCostBonus`).

A structure without a scan gets its hull's role bonuses and no rig bonuses:
the planner never guesses a fit.

Two audiences. The planner list, card and plans name structures to whoever
opens them, so they only use public locations. Internal costing (buyback
refine, order pricing, order profit summaries) names no structure and uses
every reported location: wrap it in `internal_costing()`.

Facilities are cached per process for `PLANNER_FACILITY_CACHE_SECONDS`
(60 by default), keyed by audience and key. Saving or deleting an
`EveLocation` or an `IndustrySystemCostBonus` clears this process's cache
(`industry.signals`); other workers pick the change up when it expires.
"""

from __future__ import annotations

import contextlib
import contextvars
import functools
import time as clock
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from django.conf import settings
from django.db.models import Q

from eveonline.models import EveLocation
from industry.helpers.facility_profiles import (
    ATHANOR_TYPE_ID,
    AZBEL_TYPE_ID,
    LEGACY_FACILITY_SYSTEMS,
    RAITARU_TYPE_ID,
    SOTIYO_TYPE_ID,
    TATARA_TYPE_ID,
    NARROW_RIG_CATEGORY_JOBS,
    FacilityBonuses,
    JobClass,
    ReprocessingProfile,
    RigFit,
    StructureFit,
)
from industry.models import IndustrySystemCostBonus
from structures import capabilities as caps

# Alliance freeport corp taxes, used where a location leaves them empty.
DEFAULT_FACILITY_TAX = 0.0075
DEFAULT_REPROCESSING_TAX = 0.025

MANUFACTURING = (
    JobClass.SHIP_MANUFACTURING,
    JobClass.COMPONENT_MANUFACTURING,
    JobClass.EQUIPMENT_MANUFACTURING,
)


@dataclass(frozen=True)
class Hull:
    kind: str
    family: str  # engineering | refinery | citadel
    role_me: float = 0.0
    role_te: float = 0.0
    isk_bonus: float = 0.0
    reaction_te: float = 0.0
    # Upwell reprocessing structure modifier (Sm).
    reprocess_sm: float = 0.0


# Role bonuses from the hulls' ESI dogma (manufacturing and science jobs for
# engineering complexes; reaction time for the Tatara).
HULLS: Dict[int, Hull] = {
    RAITARU_TYPE_ID: Hull("raitaru", "engineering", 0.01, 0.15, 0.03),
    AZBEL_TYPE_ID: Hull("azbel", "engineering", 0.01, 0.20, 0.04),
    SOTIYO_TYPE_ID: Hull("sotiyo", "engineering", 0.01, 0.30, 0.05),
    ATHANOR_TYPE_ID: Hull("athanor", "refinery", reprocess_sm=0.02),
    TATARA_TYPE_ID: Hull(
        "tatara", "refinery", reaction_te=0.25, reprocess_sm=0.055
    ),
    35832: Hull("astrahus", "citadel"),
    35833: Hull("fortizar", "citadel"),
    35834: Hull("keepstar", "citadel"),
}
UNKNOWN_HULL = Hull("structure", "citadel")

# What each fitted service module lets the structure run.
SERVICE_JOBS = (
    ("Manufacturing Plant", MANUFACTURING),
    ("Shipyard", MANUFACTURING),
    ("Reactor", (JobClass.REACTION,)),
    ("Research Lab", (JobClass.SCIENCE,)),
    ("Invention Lab", (JobClass.SCIENCE,)),
)
REPROCESSING_SERVICE = "Reprocessing Facility"

# Structure-card rig categories (structures.capabilities.RIG_RULES) by the
# planner job class they speed up. The narrow ones (NARROW_RIG_CATEGORIES)
# only count when the product is in that category; the rest count for every
# job of their class.
CATEGORY_JOBS = {
    "Ships": JobClass.SHIP_MANUFACTURING,
    "Basic small ships": JobClass.SHIP_MANUFACTURING,
    "Basic medium ships": JobClass.SHIP_MANUFACTURING,
    "Basic large ships": JobClass.SHIP_MANUFACTURING,
    "Advanced small ships": JobClass.SHIP_MANUFACTURING,
    "Advanced medium ships": JobClass.SHIP_MANUFACTURING,
    "Advanced large ships": JobClass.SHIP_MANUFACTURING,
    "Capital ships": JobClass.SHIP_MANUFACTURING,
    "Structure components": JobClass.COMPONENT_MANUFACTURING,
    "Capital components": JobClass.COMPONENT_MANUFACTURING,
    "Advanced components": JobClass.COMPONENT_MANUFACTURING,
    "Advanced capital components": JobClass.COMPONENT_MANUFACTURING,
    "Modules": JobClass.EQUIPMENT_MANUFACTURING,
    "Ammunition": JobClass.EQUIPMENT_MANUFACTURING,
    "Drones and fighters": JobClass.EQUIPMENT_MANUFACTURING,
    "Research, copying and invention": JobClass.SCIENCE,
    "Invention": JobClass.SCIENCE,
    "Composite, biochemical and hybrid reactions": JobClass.REACTION,
    "Biochemical reactions": JobClass.REACTION,
    "Composite reactions": JobClass.REACTION,
    "Hybrid reactions": JobClass.REACTION,
}
NARROW_RIG_CATEGORIES = frozenset(NARROW_RIG_CATEGORY_JOBS)
# The planner refines asteroid ore: monitors cover every ore, grading
# processors only their own family.
ORE_REPROCESSING = ("Reprocessing", "Asteroid ore reprocessing")


def facility_key(system_name: str) -> str:
    """`Amamake` → `amamake`; `Old Man Star` → `old-man-star`."""
    return "-".join(system_name.lower().split())


@dataclass(frozen=True)
class _RigEffect:
    name: str
    type_id: int
    tier: str
    materials: float = 0.0
    time: float = 0.0
    cost: float = 0.0


@dataclass(frozen=True)
class _Structure:
    location: EveLocation
    hull: Hull
    band: str
    jobs: frozenset
    reprocesses: bool
    # rig category -> the rigs that speed it up
    rigs: Dict[str, Tuple[_RigEffect, ...]]
    reprocess_rig: Optional[_RigEffect]
    reprocess_points: int

    @property
    def facility_tax(self) -> float:
        tax = self.location.industry_facility_tax
        return DEFAULT_FACILITY_TAX if tax is None else float(tax)

    @property
    def facility_tax_assumed(self) -> bool:
        return self.location.industry_facility_tax is None

    @property
    def reprocessing_tax(self) -> float:
        tax = self.location.reprocessing_tax
        return DEFAULT_REPROCESSING_TAX if tax is None else float(tax)

    @property
    def reprocessing_tax_assumed(self) -> bool:
        return self.location.reprocessing_tax is None


@dataclass(frozen=True)
class Facility:
    key: str
    system_id: int
    system_name: str
    security: Optional[float]
    system_cost_bonus: float
    # Per job class, with the rigs that count for every job of that class.
    bonuses: Dict[JobClass, FacilityBonuses]
    reprocessing: ReprocessingProfile
    structures: Tuple[StructureFit, ...]
    # Per narrow rig category (capital ships and components, ammunition,
    # drones and fighters): the class's rigs plus that category's.
    category_bonuses: Dict[str, FacilityBonuses] = None  # type: ignore

    def job_bonuses(
        self, job_class: JobClass, category: Optional[str] = None
    ) -> FacilityBonuses:
        """Bonuses for one job; `category` is the product's narrow rig
        category, if it has one."""
        if category and self.category_bonuses:
            found = self.category_bonuses.get(category)
            if found is not None:
                return found
        return self.bonuses[job_class]


# Locations ------------------------------------------------------------------


def _hull(location: EveLocation) -> Hull:
    return HULLS.get(location.type_id or 0, UNKNOWN_HULL)


def is_industry_structure(location: EveLocation) -> bool:
    """A reported structure the planner can cost jobs in: its scan shows
    industry rigs or services, or it is an engineering complex or refinery
    that hasn't been scanned yet."""
    fitting = location.fitting or []
    if fitting:
        return caps.is_industry(fitting)
    return location.type_id in HULLS and _hull(location).family in (
        "engineering",
        "refinery",
    )


# Audiences -------------------------------------------------------------------

PUBLIC = "public"
INTERNAL = "internal"
_AUDIENCE = contextvars.ContextVar("planner_facility_audience", default=PUBLIC)


@contextlib.contextmanager
def internal_costing():
    """Cost with every reported structure, whoever may see it.

    For costing that never names a structure to a viewer: buyback refine,
    order pricing and order profit summaries."""
    token = _AUDIENCE.set(INTERNAL)
    try:
        yield
    finally:
        _AUDIENCE.reset(token)


def costs_internally(func):
    """Decorator: run `func` under `internal_costing()`."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        with internal_costing():
            return func(*args, **kwargs)

    return wrapper


def _audience() -> str:
    return _AUDIENCE.get()


# The fields building a facility reads.
_FACILITY_FIELDS = (
    "location_id",
    "location_name",
    "solar_system_id",
    "solar_system_name",
    "type_id",
    "fitting",
    "fitting_scanned_at",
    "industry_facility_tax",
    "reprocessing_tax",
)
_KEY_FIELDS = (
    "location_id",
    "solar_system_id",
    "solar_system_name",
    "type_id",
    "fitting",
)


def _locations():
    """Locations the current audience may cost with. The manager already
    leaves soft-deleted rows out. Anyone can open the planner, so outside
    `internal_costing()` it only names structures anyone may see on the
    structure browser."""
    rows = EveLocation.objects.all()
    if _audience() == PUBLIC:
        rows = rows.filter(audience=EveLocation.AUDIENCE_PUBLIC)
    return rows


def _system_locations(system_id: int) -> List[EveLocation]:
    return [
        location
        for location in _locations()
        .filter(solar_system_id=system_id)
        .only(*_FACILITY_FIELDS)
        .order_by("location_name")
        if is_industry_structure(location)
    ]


# Cache -----------------------------------------------------------------------

_CACHE: Dict[tuple, Tuple[float, object]] = {}
_CACHE_MAX_ENTRIES = 512


def _cache_seconds() -> float:
    return float(settings.PLANNER_FACILITY_CACHE_SECONDS)


def _cached(key: tuple, build: Callable[[], object]):
    ttl = _cache_seconds()
    if ttl <= 0:
        return build()
    now = clock.monotonic()
    hit = _CACHE.get(key)
    if hit is not None and hit[0] > now:
        return hit[1]
    value = build()
    if len(_CACHE) >= _CACHE_MAX_ENTRIES:
        _CACHE.clear()
    _CACHE[key] = (now + ttl, value)
    return value


def _remember(key: tuple, value) -> None:
    ttl = _cache_seconds()
    if ttl > 0 and len(_CACHE) < _CACHE_MAX_ENTRIES:
        _CACHE[key] = (clock.monotonic() + ttl, value)


def clear_facility_cache(**_kwargs) -> None:
    """Forget every cached facility (signal receiver; kwargs ignored)."""
    _CACHE.clear()


def _securities(system_ids: Iterable[int]) -> Dict[int, float]:
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveSolarSystem

    return dict(
        EveSolarSystem.objects.filter(id__in=set(system_ids)).values_list(
            "id", "security_status"
        )
    )


def system_cost_bonuses(system_ids: Iterable[int]) -> Dict[int, float]:
    """{system_id: FW cost bonus} for the systems that have one."""
    ids = set(system_ids)
    if not ids:
        return {}
    return dict(
        IndustrySystemCostBonus.objects.filter(
            solar_system_id__in=ids
        ).values_list("solar_system_id", "system_cost_bonus")
    )


# Rigs -----------------------------------------------------------------------


def _rig_effects(
    module: dict, security: Optional[float]
) -> Tuple[Dict[str, _RigEffect], Optional[_RigEffect], int]:
    """One rig's effect per rig category, and its reprocessing points."""
    name = module.get("name", "")
    rule = caps.rig_rule(name)
    if rule is None:
        return {}, None, 0
    tier = caps.rig_tier(name)
    type_id = int(module.get("type_id") or 0)
    by_category: Dict[str, _RigEffect] = {}
    reprocess = None
    points = 0
    for row in caps.rig_bonuses(name, security):
        category = row["category"]
        if row.get("yield_bonus") is not None:
            if category in ORE_REPROCESSING:
                points = caps.REPROCESS_POINTS.get(tier, 1)
                reprocess = _RigEffect(name, type_id, tier)
            continue
        # Thukker rigs give capital parts a bigger bonus; that row is a
        # narrow category, so it only counts when building capital parts.
        if category not in CATEGORY_JOBS or category in by_category:
            continue
        by_category[category] = _RigEffect(
            name,
            type_id,
            tier,
            materials=(row.get("materials") or 0.0) / 100.0,
            time=(row.get("time") or 0.0) / 100.0,
            cost=(row.get("cost") or 0.0) / 100.0,
        )
    return by_category, reprocess, points


def _rig_jobs(categories: Iterable[str]) -> set:
    return {CATEGORY_JOBS[c] for c in categories if c in CATEGORY_JOBS}


def _runs(
    location: EveLocation, hull: Hull, rig_jobs: Iterable[JobClass]
) -> Tuple[frozenset, bool]:
    """Job classes the structure runs, and whether it reprocesses.

    The scanned services decide. A scan without services (or no scan) falls
    back to what the hull is for and what its rigs speed up."""
    services = [
        module.get("name", "")
        for module in (location.fitting or [])
        if module.get("slot") == "service"
    ]
    if services:
        jobs = {
            job
            for words, classes in SERVICE_JOBS
            if any(words in service for service in services)
            for job in classes
        }
        reprocesses = any(REPROCESSING_SERVICE in s for s in services)
        return frozenset(jobs), reprocesses
    jobs = set(rig_jobs)
    if hull.family == "engineering":
        jobs.update(MANUFACTURING)
        jobs.add(JobClass.SCIENCE)
    reprocesses = hull.family == "refinery"
    if hull.family == "refinery":
        jobs.add(JobClass.REACTION)
    return frozenset(jobs), reprocesses


def _structure(location: EveLocation, security: Optional[float]) -> _Structure:
    hull = _hull(location)
    rigs: Dict[str, List[_RigEffect]] = {}
    reprocess_rig = None
    reprocess_points = 0
    for module in location.fitting or []:
        if module.get("slot") != "rig":
            continue
        by_category, reprocess, points = _rig_effects(module, security)
        for category, effect in by_category.items():
            rigs.setdefault(category, []).append(effect)
        if points > reprocess_points:
            reprocess_rig, reprocess_points = reprocess, points
    jobs, reprocesses = _runs(location, hull, _rig_jobs(rigs))
    return _Structure(
        location=location,
        hull=hull,
        band=caps.security_band(security),
        jobs=jobs,
        reprocesses=reprocesses,
        rigs={c: tuple(effects) for c, effects in rigs.items()},
        reprocess_rig=reprocess_rig,
        reprocess_points=reprocess_points,
    )


# Bonuses --------------------------------------------------------------------


def _counted_categories(job: JobClass, category: Optional[str]) -> set:
    """The rig categories that speed up a job: its class's broad ones, plus
    the product's narrow one."""
    counted = {
        c
        for c, j in CATEGORY_JOBS.items()
        if j == job and c not in NARROW_RIG_CATEGORIES
    }
    if category == "Medium ships":
        counted.update(("Basic medium ships", "Advanced medium ships"))
    elif category in NARROW_RIG_CATEGORIES:
        counted.add(category)
    return counted


def _job_bonuses(
    structure: _Structure,
    job: JobClass,
    system_cost_bonus: float,
    category: Optional[str] = None,
) -> FacilityBonuses:
    hull = structure.hull
    counted = _counted_categories(job, category)
    effects = tuple(
        effect
        for c, rigs in structure.rigs.items()
        if c in counted
        for effect in rigs
    )
    materials = max((e.materials for e in effects), default=0.0)
    time = max((e.time for e in effects), default=0.0)
    cost = max((e.cost for e in effects), default=0.0)
    shown = max(effects, key=lambda e: (e.materials, e.time), default=None)
    if job == JobClass.REACTION:
        role_me, role_te, isk = 0.0, hull.reaction_te, 0.0
    elif job == JobClass.SCIENCE:
        role_me, role_te = 0.0, hull.role_te
        # Hull and lab rig cost bonuses stack multiplicatively.
        isk = 1.0 - (1.0 - hull.isk_bonus) * (1.0 - cost)
    else:
        role_me, role_te, isk = hull.role_me, hull.role_te, hull.isk_bonus
    location = structure.location
    return FacilityBonuses(
        structure_name=location.location_name,
        role_me=role_me,
        role_te=role_te,
        rig_me=materials,
        rig_te=time,
        structure_isk_bonus=isk,
        facility_tax=structure.facility_tax,
        facility_tax_assumed=structure.facility_tax_assumed,
        system_cost_bonus=system_cost_bonus,
        structure_kind=hull.kind,
        structure_type_id=location.type_id or 0,
        rig_name=shown.name if shown else "",
        rig_type_id=shown.type_id if shown else 0,
        rig_tier=shown.tier if shown else "",
        location_id=location.location_id,
        fitting_scanned_at=location.fitting_scanned_at,
    )


def _no_structure(system_cost_bonus: float) -> FacilityBonuses:
    return FacilityBonuses(
        structure_name="",
        role_me=0.0,
        role_te=0.0,
        rig_me=0.0,
        rig_te=0.0,
        structure_isk_bonus=0.0,
        facility_tax=DEFAULT_FACILITY_TAX,
        facility_tax_assumed=True,
        system_cost_bonus=system_cost_bonus,
        structure_kind="",
    )


def _best_job_bonuses(
    structures: List[_Structure],
    job: JobClass,
    system_cost_bonus: float,
    category: Optional[str] = None,
) -> FacilityBonuses:
    options = [
        _job_bonuses(s, job, system_cost_bonus, category)
        for s in structures
        if job in s.jobs
    ]
    return max(
        options,
        key=lambda b: (
            b.effective_me,
            b.effective_te,
            b.structure_isk_bonus,
            -b.facility_tax,
        ),
        default=_no_structure(system_cost_bonus),
    )


def _best_bonuses(
    structures: List[_Structure], system_cost_bonus: float
) -> Dict[JobClass, FacilityBonuses]:
    return {
        job: _best_job_bonuses(structures, job, system_cost_bonus)
        for job in JobClass
    }


def _best_category_bonuses(
    structures: List[_Structure], system_cost_bonus: float
) -> Dict[str, FacilityBonuses]:
    return {
        category: _best_job_bonuses(
            structures, job, system_cost_bonus, category
        )
        for category, job in NARROW_RIG_CATEGORY_JOBS.items()
    }


def _reprocessing(structure: _Structure) -> ReprocessingProfile:
    location = structure.location
    rig = structure.reprocess_rig
    return ReprocessingProfile(
        structure_name=location.location_name,
        rig_name=rig.name if rig else "",
        base_yield_percent=50.0,
        rig_modifier=float(structure.reprocess_points),
        # The security bonus only applies with a rig fitted.
        security_modifier=(
            caps.REPROCESS_SECURITY[structure.band] if rig else 0.0
        ),
        structure_modifier=structure.hull.reprocess_sm,
        facility_tax=structure.reprocessing_tax,
        facility_tax_assumed=structure.reprocessing_tax_assumed,
        structure_kind=structure.hull.kind,
        structure_type_id=location.type_id or 0,
        rig_type_id=rig.type_id if rig else 0,
        rig_tier=rig.tier if rig else "",
        location_id=location.location_id,
        fitting_scanned_at=location.fitting_scanned_at,
    )


def _best_reprocessing(structures: List[_Structure]) -> ReprocessingProfile:
    options = [_reprocessing(s) for s in structures if s.reprocesses]
    return max(
        options,
        key=lambda p: (p.facility_base_yield(), -p.facility_tax),
        default=ReprocessingProfile(
            structure_name="",
            rig_name="",
            facility_tax=DEFAULT_REPROCESSING_TAX,
            facility_tax_assumed=True,
            structure_kind="",
        ),
    )


def _rig_fit(module: dict, security: Optional[float]) -> RigFit:
    name = module.get("name", "")
    by_category, reprocess, _ = _rig_effects(module, security)
    rule = caps.rig_rule(name)
    jobs = _rig_jobs(by_category)
    job = next(
        (j for j in JobClass if j in jobs and j != JobClass.SCIENCE), None
    )
    # A rig that only speeds up narrow categories (a capital component rig)
    # is shown with the bonuses for that category.
    narrow = [c for c in by_category if c in NARROW_RIG_CATEGORIES]
    category = narrow[0] if narrow and len(narrow) == len(by_category) else ""
    if reprocess or (rule and rule.kind == "reprocess"):
        aux = "reprocess"
    elif JobClass.SCIENCE in jobs:
        aux = "lab"
    else:
        aux = ""
    return RigFit(
        name=name,
        type_id=int(module.get("type_id") or 0),
        job_class=job,
        aux=aux,
        tier=caps.rig_tier(name),
        category=category,
        bonuses=tuple(
            (category_name, effect.materials, effect.time)
            for category_name, effect in by_category.items()
        ),
    )


def _structure_fit(structure: _Structure, security) -> StructureFit:
    location = structure.location
    role = {"engineering": "ship", "refinery": "reaction"}.get(
        structure.hull.family, "structure"
    )
    return StructureFit(
        role=role,
        name=location.location_name,
        kind=structure.hull.kind,
        type_id=location.type_id or 0,
        rigs=tuple(
            _rig_fit(module, security)
            for module in location.fitting or []
            if module.get("slot") == "rig"
        ),
        location_id=location.location_id,
        fitting_scanned_at=location.fitting_scanned_at,
    )


# Facilities -----------------------------------------------------------------


def _build(
    key: str,
    system_id: int,
    system_name: str,
    locations: List[EveLocation],
    *,
    security: Optional[float],
    bonus: float,
) -> Facility:
    structures = [_structure(location, security) for location in locations]
    return Facility(
        key=key,
        system_id=system_id,
        system_name=system_name,
        security=security,
        system_cost_bonus=bonus,
        bonuses=_best_bonuses(structures, bonus),
        reprocessing=_best_reprocessing(structures),
        structures=tuple(_structure_fit(s, security) for s in structures),
        category_bonuses=_best_category_bonuses(structures, bonus),
    )


def _scan_industry_systems() -> Dict[str, Tuple[int, str]]:
    systems: Dict[str, Tuple[int, str]] = {}
    for location in _locations().only(*_KEY_FIELDS):
        if is_industry_structure(location):
            systems[facility_key(location.solar_system_name)] = (
                int(location.solar_system_id),
                location.solar_system_name,
            )
    return systems


def _industry_systems() -> Dict[str, Tuple[int, str]]:
    """{key: (system_id, system_name)} for systems with an industry
    structure (cached)."""
    return dict(_cached(("systems", _audience()), _scan_industry_systems))


def _resolve(name: str) -> Optional[Tuple[str, int, str]]:
    """Key -> system, cached; a miss costs one small query (no scan of
    every location)."""
    key = facility_key(name or "")
    if not key:
        return None
    if key in LEGACY_FACILITY_SYSTEMS:
        system_id, system_name = LEGACY_FACILITY_SYSTEMS[key]
        return key, system_id, system_name
    cache_key = ("resolve", _audience(), key)
    hit = _CACHE.get(cache_key)
    if hit is not None and hit[0] > clock.monotonic():
        return hit[1]  # type: ignore[return-value]
    resolved = _resolve_uncached(key)
    if resolved is not None:
        _remember(cache_key, resolved)
    return resolved


def _resolve_uncached(key: str) -> Optional[Tuple[str, int, str]]:
    # Keys join the name's words with "-"; system names can hold "-" too.
    rows = _locations().filter(
        Q(solar_system_name__iexact=key)
        | Q(solar_system_name__iexact=key.replace("-", " "))
    )
    for location in rows.only(*_KEY_FIELDS):
        if facility_key(
            location.solar_system_name
        ) == key and is_industry_structure(location):
            return (
                key,
                int(location.solar_system_id),
                (location.solar_system_name),
            )
    return None


def facility_exists(name: str) -> bool:
    return _resolve(name) is not None


def facility_system_id(name: str) -> int:
    """The facility's solar system, without building its bonuses."""
    resolved = _resolve(name)
    if resolved is None:
        raise ValueError(f"Unknown facility {name!r}")
    return resolved[1]


def get_facility(name: str) -> Facility:
    """The facility for a key, built once per audience and cache period."""
    resolved = _resolve(name)
    if resolved is None:
        raise ValueError(f"Unknown facility {name!r}")
    key, system_id, system_name = resolved

    def build() -> Facility:
        return _build(
            key,
            system_id,
            system_name,
            _system_locations(system_id),
            security=_securities([system_id]).get(system_id),
            bonus=system_cost_bonuses([system_id]).get(system_id, 0.0),
        )

    return _cached(("facility", _audience(), key), build)  # type: ignore


def facility_systems() -> Dict[str, Tuple[int, str]]:
    """{key: (system_id, system_name)} the planner offers, by name."""
    return dict(
        sorted(_industry_systems().items(), key=lambda item: item[1][1])
    )


def list_facilities() -> List[Facility]:
    """Every system with a reported industry structure, by name.

    One scan of the locations, then one query each for security and FW
    bonuses, however many systems there are. Each facility is cached for
    `get_facility` too."""
    return list(_cached(("list", _audience()), _list_facilities))


def _list_facilities() -> Tuple[Facility, ...]:
    by_system: Dict[int, List[EveLocation]] = {}
    for location in (
        _locations().only(*_FACILITY_FIELDS).order_by("location_name")
    ):
        if is_industry_structure(location):
            by_system.setdefault(int(location.solar_system_id), []).append(
                location
            )
    securities = _securities(by_system)
    bonuses = system_cost_bonuses(by_system)
    facilities = [
        _build(
            facility_key(locations[0].solar_system_name),
            system_id,
            locations[0].solar_system_name,
            locations,
            security=securities.get(system_id),
            bonus=bonuses.get(system_id, 0.0),
        )
        for system_id, locations in by_system.items()
    ]
    audience = _audience()
    for facility in facilities:
        _remember(("facility", audience, facility.key), facility)
    return tuple(sorted(facilities, key=lambda facility: facility.system_name))


def facility_key_for_system(system_id: int) -> Optional[str]:
    """The planner key for a solar system, or None when it has none."""
    for key, (sid, _) in LEGACY_FACILITY_SYSTEMS.items():
        if int(sid) == int(system_id):
            return key
    for key, (sid, _) in _industry_systems().items():
        if sid == int(system_id):
            return key
    return None


def facility_keys_for_systems(system_ids: Iterable[int]) -> Dict[int, str]:
    """{system_id: planner key} for a batch of systems (one query)."""
    wanted = {int(sid) for sid in system_ids}
    out = {
        sid: key
        for key, (sid, _) in LEGACY_FACILITY_SYSTEMS.items()
        if sid in wanted
    }
    for key, (sid, _) in _industry_systems().items():
        if sid in wanted:
            out.setdefault(sid, key)
    return out


def location_costs(
    location: EveLocation, system_cost_bonus: float = 0.0
) -> dict:
    """Facility tax and the FW discount on the system index, for a
    structure card. The tax is only shown for industry structures, and only
    when someone set it: an empty tax is unknown, so the card shows none
    (the planner still costs with the default, labelled assumed)."""
    tax = None
    if (
        is_industry_structure(location)
        and location.industry_facility_tax is not None
    ):
        tax = float(location.industry_facility_tax)
    return {"facility_tax": tax, "index_discount": system_cost_bonus}
