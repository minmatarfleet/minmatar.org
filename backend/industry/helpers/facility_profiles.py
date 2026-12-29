"""
Industry planner facilities: the bonuses a build is costed with.

A facility is a solar system. Its structures are the reported locations
(`EveLocation`) there, and their bonuses come from each structure's hull and
its scanned rigs (`industry.helpers.reported_facilities`). Nothing here is
typed in by hand any more: a structure without a scan has no rig bonuses.

Facility keys are the system name in lower case (`amamake`, `huola`, ...),
so keys saved before facilities came from the reported locations still work.

Reprocessing uses the EVE University Upwell formula (percent terms, then /100):
  yield = (50 + Rm) * (1 + Sec) * (1 + Sm) * skill/implant factors
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Tuple


class JobClass(str, Enum):
    SHIP_MANUFACTURING = "ship_manufacturing"
    COMPONENT_MANUFACTURING = "component_manufacturing"
    REACTION = "reaction"
    # Modules, charges, drones, fighters, implants, deployables: the SDE
    # Equipment / Charges / Drones rig filters.
    EQUIPMENT_MANUFACTURING = "equipment_manufacturing"
    # Invention and blueprint copying (laboratory rigs).
    SCIENCE = "science"


# Rig categories (structures.capabilities.RIG_RULES) that only speed up some
# products of a job class. A rig in one of these counts only when the
# product is in that category (`build_planner.classify_job`); the other
# categories count for every job of their class.
NARROW_RIG_CATEGORY_JOBS: Dict[str, JobClass] = {
    "Basic small ships": JobClass.SHIP_MANUFACTURING,
    "Basic medium ships": JobClass.SHIP_MANUFACTURING,
    "Basic large ships": JobClass.SHIP_MANUFACTURING,
    "Advanced small ships": JobClass.SHIP_MANUFACTURING,
    "Advanced medium ships": JobClass.SHIP_MANUFACTURING,
    "Advanced large ships": JobClass.SHIP_MANUFACTURING,
    # A product, not a rig: hulls both medium rig sizes cover.
    "Medium ships": JobClass.SHIP_MANUFACTURING,
    "Capital ships": JobClass.SHIP_MANUFACTURING,
    "Capital components": JobClass.COMPONENT_MANUFACTURING,
    "Advanced capital components": JobClass.COMPONENT_MANUFACTURING,
    "Ammunition": JobClass.EQUIPMENT_MANUFACTURING,
    "Drones and fighters": JobClass.EQUIPMENT_MANUFACTURING,
}


@dataclass(frozen=True)
class FacilityBonuses:
    """Effective ME/TE fractions (0.038 = 3.8%) and ISK cost reduction."""

    structure_name: str
    role_me: float
    role_te: float
    rig_me: float
    rig_te: float
    structure_isk_bonus: float
    facility_tax: float = 0.0
    # True when the structure has no tax set and facility_tax is the
    # freeport default.
    facility_tax_assumed: bool = False
    scc_surcharge: float = 0.04
    # Multiplicative bonus on system-index gross cost (e.g. -0.5 for FW -50%).
    # Does not apply to facility tax or SCC surcharge.
    system_cost_bonus: float = 0.0
    # Structure hull + the rig the bonus comes from (UI / API only; the
    # numeric bonuses above are what the planner actually costs with).
    structure_kind: str = "sotiyo"
    structure_type_id: int = 0
    rig_name: str = ""
    rig_type_id: int = 0
    rig_tier: str = ""
    # The reported location the job runs in (None: no reported structure
    # in the system can run it).
    location_id: Optional[int] = None
    fitting_scanned_at: Optional[datetime] = None

    @property
    def effective_me(self) -> float:
        """Combined structure+rig ME when blueprint ME is 0 (for display)."""
        return 1.0 - (1.0 - self.role_me) * (1.0 - self.rig_me)

    @property
    def effective_te(self) -> float:
        """Combined structure+rig TE when blueprint TE is 0 (for display)."""
        return 1.0 - (1.0 - self.role_te) * (1.0 - self.rig_te)


@dataclass(frozen=True)
class ReprocessingProfile:
    """
    Upwell reprocessing yield inputs (EVE University formula).

    Rm: 0 none, 1 T1 rig, 3 T2 rig
    Sec: 0 HS, 0.06 LS, 0.12 NS/WH (only when a rig is fitted)
    Sm: 0 other, 0.02 Athanor, 0.055 Tatara

    facility_tax is charged on estimated output value (ISK fee / output value).
    """

    structure_name: str
    rig_name: str
    base_yield_percent: float = 50.0
    rig_modifier: float = 0.0
    security_modifier: float = 0.0
    structure_modifier: float = 0.0
    # Corp reprocessing tax on output value (e.g. 2.5%).
    facility_tax: float = 0.0
    # True when the structure has no tax set and facility_tax is the default.
    facility_tax_assumed: bool = False
    # Structure hull + the rig the yield comes from (UI / API only).
    structure_kind: str = "tatara"
    structure_type_id: int = 0
    rig_type_id: int = 0
    rig_tier: str = ""
    location_id: Optional[int] = None
    fitting_scanned_at: Optional[datetime] = None

    def facility_base_yield(self) -> float:
        """Structure + rig yield as a fraction (before character skills)."""
        return (
            (self.base_yield_percent + self.rig_modifier)
            * (1.0 + self.security_modifier)
            * (1.0 + self.structure_modifier)
        ) / 100.0

    def refine_rate(
        self,
        *,
        reprocessing_level: int = 5,
        reprocessing_efficiency_level: int = 5,
        ore_processing_level: int = 5,
        implant: float = 0.0,
    ) -> float:
        """
        Full reprocessing yield fraction including default max skills.

        Defaults match alliance industry assumptions (skills V, no implant).
        """
        return (
            self.facility_base_yield()
            * (1.0 + reprocessing_level * 0.03)
            * (1.0 + reprocessing_efficiency_level * 0.02)
            * (1.0 + ore_processing_level * 0.02)
            * (1.0 + implant)
        )

    def tax_isk(self, output_value: float) -> int:
        """Corp reprocessing tax on estimated output value."""
        if output_value <= 0 or self.facility_tax <= 0:
            return 0
        return math.floor(output_value * self.facility_tax)


@dataclass(frozen=True)
class RigFit:
    """A fitted Standup rig, for the planner facility card (display only)."""

    name: str
    type_id: int
    # Job class this rig accelerates (drives the ME/TE effect label). None for
    # auxiliary rigs:
    #   aux="lab" (research), aux="reprocess" (reprocessing yield).
    job_class: Optional[JobClass] = None
    aux: str = ""
    tier: str = ""
    # The narrow rig category, when the rig only speeds up those products
    # (e.g. "Capital components").
    category: str = ""
    # What this rig alone gives here: (rig category, ME, TE) as fractions.
    bonuses: Tuple[Tuple[str, float, float], ...] = ()


@dataclass(frozen=True)
class StructureFit:
    """A reported structure with its scanned rigs (display)."""

    role: str  # "ship" | "reaction" | "structure"
    name: str  # matches the FacilityBonuses / ReprocessingProfile it backs
    kind: str  # "sotiyo" | "azbel" | "raitaru" | "athanor" | "tatara" | ...
    type_id: int
    rigs: Tuple[RigFit, ...] = ()
    location_id: Optional[int] = None
    fitting_scanned_at: Optional[datetime] = None


# --- EVE type IDs: industry structure hulls ---
RAITARU_TYPE_ID = 35825
AZBEL_TYPE_ID = 35826
SOTIYO_TYPE_ID = 35827
ATHANOR_TYPE_ID = 35835
TATARA_TYPE_ID = 35836

# The systems the planner shipped with. Their keys stay valid even when no
# reported structure there has a scan, so saved plans and order pricing keep
# resolving.
AMAMAKE_SYSTEM_ID = 30002537
AMAMAKE_SYSTEM_NAME = "Amamake"
HUOLA_SYSTEM_ID = 30003067
HUOLA_SYSTEM_NAME = "Huola"
BASGERIN_SYSTEM_ID = 30002666
BASGERIN_SYSTEM_NAME = "Basgerin"
AUNER_SYSTEM_ID = 30002059
AUNER_SYSTEM_NAME = "Auner"
GUKARLA_SYSTEM_ID = 30002102
GUKARLA_SYSTEM_NAME = "Gukarla"
RESBROKO_SYSTEM_ID = 30002056
RESBROKO_SYSTEM_NAME = "Resbroko"

LEGACY_FACILITY_SYSTEMS: Dict[str, Tuple[int, str]] = {
    "amamake": (AMAMAKE_SYSTEM_ID, AMAMAKE_SYSTEM_NAME),
    "auner": (AUNER_SYSTEM_ID, AUNER_SYSTEM_NAME),
    "basgerin": (BASGERIN_SYSTEM_ID, BASGERIN_SYSTEM_NAME),
    "gukarla": (GUKARLA_SYSTEM_ID, GUKARLA_SYSTEM_NAME),
    "huola": (HUOLA_SYSTEM_ID, HUOLA_SYSTEM_NAME),
    "resbroko": (RESBROKO_SYSTEM_ID, RESBROKO_SYSTEM_NAME),
}


def _facility(name: str):
    # pylint: disable=import-outside-toplevel
    from industry.helpers.reported_facilities import get_facility

    return get_facility(name)


def get_planner_facility(name: str):
    """The cached `reported_facilities.Facility` for a key: build it once
    and read every bonus from it (raises ValueError if unknown)."""
    return _facility(name)


def facility_exists(name: str) -> bool:
    """A facility key the planner can cost with."""
    # pylint: disable=import-outside-toplevel
    from industry.helpers.reported_facilities import facility_exists as exists

    return exists(name)


def get_facility_profile(name: str) -> Dict[JobClass, FacilityBonuses]:
    """Job-class bonuses for a facility key (raises ValueError if unknown)."""
    return _facility(name).bonuses


def get_facility_structures(name: str) -> List[StructureFit]:
    """Reported structures and their scanned rigs (display / API)."""
    return list(_facility(name).structures)


def get_facility_system_id(name: str) -> int:
    """Solar system id for live cost-index lookups for this facility."""
    # pylint: disable=import-outside-toplevel
    from industry.helpers.reported_facilities import facility_system_id

    return facility_system_id(name)


def get_facility_reprocessing(name: str) -> ReprocessingProfile:
    """Reprocessing profile from the best reported refinery in the system."""
    return _facility(name).reprocessing


def get_facility_refine_rate(
    name: str,
    *,
    reprocessing_level: int = 5,
    reprocessing_efficiency_level: int = 5,
    ore_processing_level: int = 5,
    implant: float = 0.0,
) -> float:
    """Refine yield fraction from facility structure/rigs + character skills."""
    return get_facility_reprocessing(name).refine_rate(
        reprocessing_level=reprocessing_level,
        reprocessing_efficiency_level=reprocessing_efficiency_level,
        ore_processing_level=ore_processing_level,
        implant=implant,
    )


def get_facility_reprocessing_tax(name: str) -> float:
    """Corp reprocessing tax fraction on estimated output value."""
    return get_facility_reprocessing(name).facility_tax
