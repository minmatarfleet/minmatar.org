"""Thin helpers for industry planner facility API responses."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from industry.helpers.cost_indices import (
    fetch_system_cost_indices,
    fetch_system_science_indices,
)
from industry.helpers.facility_profiles import (
    LEGACY_FACILITY_SYSTEMS,
    NARROW_RIG_CATEGORY_JOBS,
    FacilityBonuses,
    JobClass,
    RigFit,
    StructureFit,
)
from industry.helpers.reported_facilities import (
    Facility,
    facility_key_for_system,
    facility_systems,
    get_facility,
    list_facilities,
)

__all__ = [
    "facility_key_for_system",
    "facility_system_name",
    "facility_detail",
    "facility_summary",
    "list_facility_summaries",
    "normalize_me_te",
    "system_industry",
]


def facility_system_name(key: str) -> str:
    """System name for a facility key, without building the facility."""
    key = (key or "").strip().lower()
    if key in LEGACY_FACILITY_SYSTEMS:
        return LEGACY_FACILITY_SYSTEMS[key][1]
    found = facility_systems().get(key)
    return found[1] if found else key


_JOB_CLASS_LABEL = {
    JobClass.SHIP_MANUFACTURING: "Ship manufacturing",
    JobClass.COMPONENT_MANUFACTURING: "Component manufacturing",
    JobClass.REACTION: "Reaction",
    JobClass.EQUIPMENT_MANUFACTURING: "Module, ammo and drone manufacturing",
    JobClass.SCIENCE: "Invention and copying",
}


def normalize_me_te(value: float) -> float:
    """
    Accept ME/TE as percent (10) or fraction (0.10).

    1 means 1%: no blueprint reaches 100% ME or TE, so only values below 1
    are read as fractions.
    """
    if value < 0:
        raise ValueError("ME/TE must be non-negative")
    if value >= 1.0:
        return value / 100.0
    return value


def _pct_label(fraction: float) -> str:
    """Format a fraction as a signed percent string (0.038 → '+3.8%')."""
    pct = fraction * 100.0
    if abs(pct - round(pct)) < 1e-9:
        body = f"{pct:.0f}"
    else:
        body = f"{pct:.1f}".rstrip("0").rstrip(".")
    if pct > 0:
        return f"+{body}%"
    return f"{body}%"


def _structure_role_effects(bonuses: FacilityBonuses) -> List[str]:
    effects: List[str] = []
    if bonuses.role_me:
        effects.append(f"Role ME {_pct_label(bonuses.role_me)}")
    if bonuses.role_te:
        effects.append(f"Role TE {_pct_label(bonuses.role_te)}")
    if bonuses.structure_isk_bonus:
        effects.append(
            f"Job install cost {_pct_label(-bonuses.structure_isk_bonus)}"
        )
    return effects


def _me_te_effects(label: str, me: float, te: float) -> List[str]:
    effects: List[str] = []
    if me:
        effects.append(f"{label} ME {_pct_label(me)}")
    if te:
        effects.append(f"{label} TE {_pct_label(te)}")
    return effects


def _job_class_effects(bonuses: FacilityBonuses) -> List[str]:
    effects = _structure_role_effects(bonuses)
    effects.extend(_me_te_effects("Rig", bonuses.rig_me, bonuses.rig_te))
    return effects


def _rig_label(name: str) -> str:
    """`Standup L-Set Reprocessing Monitor I` → `L Reprocessing Monitor I`."""
    return name.replace("Standup ", "").replace("-Set ", " ")


def _reprocess_effects(facility: Facility) -> List[str]:
    rp = facility.reprocessing
    return [
        f"Facility base yield {_pct_label(rp.facility_base_yield())}",
        f"Max-skills refine ≈ {_pct_label(rp.refine_rate())}",
        f"Reprocessing tax {_pct_label(rp.facility_tax)}"
        + (" (assumed)" if rp.facility_tax_assumed else ""),
    ]


def _own_rig_effects(rig: RigFit, bonuses: list) -> List[str]:
    """What this rig gives. A Thukker rig gives its narrow category (capital
    parts) a different bonus from the rest of the class."""
    lines: Dict[Tuple[float, float], str] = {}
    for category, me, te in bonuses:
        label = (
            category
            if rig.category or category in NARROW_RIG_CATEGORY_JOBS
            else _JOB_CLASS_LABEL[rig.job_class]
        )
        lines.setdefault((me, te), label)
    return [
        effect
        for (me, te), label in lines.items()
        for effect in _me_te_effects(label, me, te)
    ]


def _rig_effects(
    rig: RigFit, structure: StructureFit, facility: Facility
) -> List[str]:
    if rig.job_class is not None:
        # A Thukker rig covers two categories, which can run in different
        # structures: show the ones that run here.
        used = [
            row
            for row in rig.bonuses
            if facility.job_bonuses(
                rig.job_class,
                row[0] if row[0] in NARROW_RIG_CATEGORY_JOBS else None,
            ).location_id
            == structure.location_id
        ]
        if not used:
            label = rig.category or _JOB_CLASS_LABEL[rig.job_class]
            return [
                "Not used: another structure here does "
                f"{label.lower()} better"
            ]
        return _own_rig_effects(rig, used)
    if rig.aux == "lab":
        return ["Reduces laboratory research, copy, and invention job times"]
    if rig.aux == "reprocess":
        if facility.reprocessing.location_id == structure.location_id and (
            # By name: a scanned rig has no type id.
            facility.reprocessing.rig_name
            == rig.name
        ):
            return _reprocess_effects(facility)
        return ["Not used for the planner's refine yield"]
    return []


def _rig_payload(
    rig: RigFit, structure: StructureFit, facility: Facility
) -> Dict[str, Any]:
    return {
        "name": rig.name,
        "type_id": rig.type_id,
        "job_class": rig.job_class.value if rig.job_class else None,
        "tier": rig.tier,
        "effects": _rig_effects(rig, structure, facility),
    }


def _structure_role_effects_for(
    structure: StructureFit, facility: Facility
) -> List[str]:
    """Role ME/TE/ISK lines from the first job class this structure runs."""
    for job_class in JobClass:
        bonuses = facility.bonuses[job_class]
        if bonuses.location_id == structure.location_id:
            return _structure_role_effects(bonuses)
    return []


def _structures_payload(facility: Facility) -> List[Dict[str, Any]]:
    """Reported structures with type icons and scanned rigs for the UI."""
    return [
        {
            "role": structure.role,
            "name": structure.name,
            "kind": structure.kind,
            "type_id": structure.type_id,
            "location_id": structure.location_id,
            "fitting_scanned_at": structure.fitting_scanned_at,
            "effects": _structure_role_effects_for(structure, facility),
            "rigs": [
                _rig_payload(rig, structure, facility)
                for rig in structure.rigs
            ],
        }
        for structure in facility.structures
    ]


def _reprocessing_payload(facility: Facility) -> Dict[str, Any]:
    rp = facility.reprocessing
    return {
        "structure_name": rp.structure_name,
        "structure_type_id": rp.structure_type_id,
        "location_id": rp.location_id,
        "rig_name": rp.rig_name,
        "rig_type_id": rp.rig_type_id,
        "rig_tier": rp.rig_tier,
        "rig_label": _rig_label(rp.rig_name),
        "fitting_scanned_at": rp.fitting_scanned_at,
        "facility_base_yield": rp.facility_base_yield(),
        "refine_rate": rp.refine_rate(),
        "facility_tax": rp.facility_tax,
        "facility_tax_assumed": rp.facility_tax_assumed,
        "effects": _reprocess_effects(facility),
    }


def _summary(facility: Facility) -> Dict[str, Any]:
    ship = facility.bonuses[JobClass.SHIP_MANUFACTURING]
    return {
        "key": facility.key,
        "system_id": facility.system_id,
        "system_name": facility.system_name,
        "structures": _structures_payload(facility),
        "system_cost_bonus": facility.system_cost_bonus,
        "facility_tax": ship.facility_tax,
        "facility_tax_assumed": ship.facility_tax_assumed,
        "scc_surcharge": ship.scc_surcharge,
        "reprocessing": _reprocessing_payload(facility),
    }


def list_facility_summaries() -> List[Dict[str, Any]]:
    """Cheap facility list (no ESI)."""
    return [_summary(facility) for facility in list_facilities()]


def facility_summary(key: str) -> Dict[str, Any]:
    return _summary(get_facility(key))


def facility_detail(key: str) -> Dict[str, Any]:
    """Facility summary plus job-class bonuses and live ESI cost indices."""
    facility = get_facility(key)
    summary = _summary(facility)
    job_classes = []
    for job_class in JobClass:
        b = facility.bonuses[job_class]
        job_classes.append(
            {
                "job_class": job_class.value,
                "structure_name": b.structure_name,
                "structure_type_id": b.structure_type_id,
                "location_id": b.location_id,
                "rig_name": b.rig_name,
                "rig_type_id": b.rig_type_id,
                "rig_tier": b.rig_tier,
                "role_me": b.role_me,
                "role_te": b.role_te,
                "rig_me": b.rig_me,
                "rig_te": b.rig_te,
                "structure_isk_bonus": b.structure_isk_bonus,
                "effects": _job_class_effects(b),
            }
        )
    mfg, rxn = fetch_system_cost_indices(summary["system_id"])
    inv, copy = fetch_system_science_indices(summary["system_id"])
    return {
        **summary,
        "job_classes": job_classes,
        "cost_indices": {
            "manufacturing": mfg,
            "reaction": rxn,
            "invention": inv,
            "copying": copy,
        },
        "indices_from_esi": True,
    }


def system_industry(system_id: int) -> Dict[str, Any]:
    """
    System industry view: optional matching planner facility + live indexes.

    Always attempts ESI for the given system_id.
    """
    key = facility_key_for_system(system_id)
    mfg, rxn = fetch_system_cost_indices(system_id)
    facility = facility_summary(key) if key else None
    return {
        "system_id": int(system_id),
        "system_name": (
            facility["system_name"] if facility else str(system_id)
        ),
        "facility_key": key,
        "facility": facility,
        "cost_indices": {
            "manufacturing": mfg,
            "reaction": rxn,
        },
        "indices_from_esi": True,
    }
