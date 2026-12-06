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
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

from django.db.models import Q

from eveonline.models import EveLocation
from industry.helpers.facility_profiles import (
    ATHANOR_TYPE_ID,
    AZBEL_TYPE_ID,
    LEGACY_FACILITY_SYSTEMS,
    RAITARU_TYPE_ID,
    SOTIYO_TYPE_ID,
    TATARA_TYPE_ID,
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
# planner job class they speed up.
CATEGORY_JOBS = {
    "Ships": JobClass.SHIP_MANUFACTURING,
    # The planner has one ship class: a capital ship rig counts for it, as it
    # did for the Hydra Azbels, so a sub-capital build there is optimistic.
    "Capital ships": JobClass.SHIP_MANUFACTURING,
    "Structure components": JobClass.COMPONENT_MANUFACTURING,
    "Capital components": JobClass.COMPONENT_MANUFACTURING,
    "Advanced components": JobClass.COMPONENT_MANUFACTURING,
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
    # job class -> best (materials, time, cost) rigs
    rigs: Dict[JobClass, Tuple[_RigEffect, ...]]
    reprocess_rig: Optional[_RigEffect]
    reprocess_points: int

    @property
    def facility_tax(self) -> float:
        tax = self.location.industry_facility_tax
        return DEFAULT_FACILITY_TAX if tax is None else float(tax)

    @property
    def reprocessing_tax(self) -> float:
        tax = self.location.reprocessing_tax
        return DEFAULT_REPROCESSING_TAX if tax is None else float(tax)


@dataclass(frozen=True)
class Facility:
    key: str
    system_id: int
    system_name: str
    security: Optional[float]
    system_cost_bonus: float
    bonuses: Dict[JobClass, FacilityBonuses]
    reprocessing: ReprocessingProfile
    structures: Tuple[StructureFit, ...]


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


def _public_locations():
    # Anyone can open the planner, so it only names structures anyone may
    # see on the structure browser.
    return EveLocation.objects.filter(audience=EveLocation.AUDIENCE_PUBLIC)


def _system_locations(system_id: int) -> List[EveLocation]:
    return [
        location
        for location in _public_locations()
        .filter(solar_system_id=system_id)
        .order_by("location_name")
        if is_industry_structure(location)
    ]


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
) -> Tuple[Dict[JobClass, _RigEffect], Optional[_RigEffect], int]:
    """One rig's effect per job class, and its reprocessing points."""
    name = module.get("name", "")
    rule = caps.rig_rule(name)
    if rule is None:
        return {}, None, 0
    tier = caps.rig_tier(name)
    type_id = int(module.get("type_id") or 0)
    by_job: Dict[JobClass, _RigEffect] = {}
    reprocess = None
    points = 0
    for row in caps.rig_bonuses(name, security):
        category = row["category"]
        if row.get("yield_bonus") is not None:
            if category in ORE_REPROCESSING:
                points = caps.REPROCESS_POINTS.get(tier, 1)
                reprocess = _RigEffect(name, type_id, tier)
            continue
        if rule.kind == "thukker" and category.startswith(
            ("Capital", "Advanced capital")
        ):
            # The planner costs components with the Thukker rigs' normal
            # bonus, not the bigger capital-part one.
            continue
        job = CATEGORY_JOBS.get(category)
        if job is None or job in by_job:
            continue
        by_job[job] = _RigEffect(
            name,
            type_id,
            tier,
            materials=(row.get("materials") or 0.0) / 100.0,
            time=(row.get("time") or 0.0) / 100.0,
            cost=(row.get("cost") or 0.0) / 100.0,
        )
    return by_job, reprocess, points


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
    rigs: Dict[JobClass, List[_RigEffect]] = {}
    reprocess_rig = None
    reprocess_points = 0
    for module in location.fitting or []:
        if module.get("slot") != "rig":
            continue
        by_job, reprocess, points = _rig_effects(module, security)
        for job, effect in by_job.items():
            rigs.setdefault(job, []).append(effect)
        if points > reprocess_points:
            reprocess_rig, reprocess_points = reprocess, points
    jobs, reprocesses = _runs(location, hull, rigs)
    return _Structure(
        location=location,
        hull=hull,
        band=caps.security_band(security),
        jobs=jobs,
        reprocesses=reprocesses,
        rigs={job: tuple(effects) for job, effects in rigs.items()},
        reprocess_rig=reprocess_rig,
        reprocess_points=reprocess_points,
    )


# Bonuses --------------------------------------------------------------------


def _job_bonuses(
    structure: _Structure, job: JobClass, system_cost_bonus: float
) -> FacilityBonuses:
    hull = structure.hull
    effects = structure.rigs.get(job, ())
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
        system_cost_bonus=system_cost_bonus,
        structure_kind="",
    )


def _best_bonuses(
    structures: List[_Structure], system_cost_bonus: float
) -> Dict[JobClass, FacilityBonuses]:
    out = {}
    for job in JobClass:
        options = [
            _job_bonuses(s, job, system_cost_bonus)
            for s in structures
            if job in s.jobs
        ]
        out[job] = max(
            options,
            key=lambda b: (
                b.effective_me,
                b.effective_te,
                b.structure_isk_bonus,
                -b.facility_tax,
            ),
            default=_no_structure(system_cost_bonus),
        )
    return out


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
            structure_kind="",
        ),
    )


def _rig_fit(module: dict, security: Optional[float]) -> RigFit:
    name = module.get("name", "")
    by_job, reprocess, _ = _rig_effects(module, security)
    rule = caps.rig_rule(name)
    job = next(
        (j for j in JobClass if j in by_job and j != JobClass.SCIENCE), None
    )
    if reprocess or (rule and rule.kind == "reprocess"):
        aux = "reprocess"
    elif JobClass.SCIENCE in by_job:
        aux = "lab"
    else:
        aux = ""
    return RigFit(
        name=name,
        type_id=int(module.get("type_id") or 0),
        job_class=job,
        aux=aux,
        tier=caps.rig_tier(name),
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
    )


def _industry_systems() -> Dict[str, Tuple[int, str]]:
    """{key: (system_id, system_name)} for systems with an industry
    structure."""
    systems: Dict[str, Tuple[int, str]] = {}
    for location in _public_locations().only(
        "location_id",
        "solar_system_id",
        "solar_system_name",
        "type_id",
        "fitting",
    ):
        if is_industry_structure(location):
            systems[facility_key(location.solar_system_name)] = (
                int(location.solar_system_id),
                location.solar_system_name,
            )
    return systems


def _resolve(name: str) -> Optional[Tuple[str, int, str]]:
    """Key -> system with one small query (no scan of every location)."""
    key = facility_key(name or "")
    if not key:
        return None
    if key in LEGACY_FACILITY_SYSTEMS:
        system_id, system_name = LEGACY_FACILITY_SYSTEMS[key]
        return key, system_id, system_name
    # Keys join the name's words with "-"; system names can hold "-" too.
    rows = _public_locations().filter(
        Q(solar_system_name__iexact=key)
        | Q(solar_system_name__iexact=key.replace("-", " "))
    )
    for location in rows.only(
        "location_id",
        "solar_system_id",
        "solar_system_name",
        "type_id",
        "fitting",
    ):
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
    resolved = _resolve(name)
    if resolved is None:
        raise ValueError(f"Unknown facility {name!r}")
    key, system_id, system_name = resolved
    return _build(
        key,
        system_id,
        system_name,
        _system_locations(system_id),
        security=_securities([system_id]).get(system_id),
        bonus=system_cost_bonuses([system_id]).get(system_id, 0.0),
    )


def facility_systems() -> Dict[str, Tuple[int, str]]:
    """{key: (system_id, system_name)} the planner offers, by name."""
    return dict(
        sorted(_industry_systems().items(), key=lambda item: item[1][1])
    )


def list_facilities() -> List[Facility]:
    """Every system with a reported industry structure, by name.

    One scan of the public locations, then one query each for security and
    FW bonuses, however many systems there are."""
    by_system: Dict[int, List[EveLocation]] = {}
    for location in _public_locations().order_by("location_name"):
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
    return sorted(facilities, key=lambda facility: facility.system_name)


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
    structure card. The tax is only shown for industry structures."""
    tax = None
    if is_industry_structure(location):
        tax = (
            DEFAULT_FACILITY_TAX
            if location.industry_facility_tax is None
            else float(location.industry_facility_tax)
        )
    return {"facility_tax": tax, "index_discount": system_cost_bonus}
