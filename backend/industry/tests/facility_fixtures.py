"""Reported freeport structures for planner tests.

The planner costs with reported locations and their scanned fits. These are
the fits the hardcoded profiles assumed before, so tests written against
those numbers keep them.
"""

from __future__ import annotations

from typing import Iterable, List, Optional

from django.utils import timezone

from eveonline.models import EveLocation
from industry.helpers.facility_profiles import (
    AMAMAKE_SYSTEM_ID,
    ATHANOR_TYPE_ID,
    AUNER_SYSTEM_ID,
    AZBEL_TYPE_ID,
    BASGERIN_SYSTEM_ID,
    GUKARLA_SYSTEM_ID,
    HUOLA_SYSTEM_ID,
    RESBROKO_SYSTEM_ID,
    SOTIYO_TYPE_ID,
    TATARA_TYPE_ID,
)

XL_SHIP = ("Standup XL-Set Ship Manufacturing Efficiency I", 37180)
XL_THUKKER = (
    "Standup XL-Set Thukker Structure and Component Manufacturing "
    "Efficiency",
    45548,
)
XL_LAB = ("Standup XL-Set Laboratory Optimization I", 37183)
L_REACTOR_II = ("Standup L-Set Reactor Efficiency II", 46497)
L_MONITOR_I = ("Standup L-Set Reprocessing Monitor I", 46639)
L_MONITOR_II = ("Standup L-Set Reprocessing Monitor II", 46640)
L_CAP_SHIP = ("Standup L-Set Capital Ship Manufacturing Efficiency I", 37173)
L_BASIC_CAP = (
    "Standup L-Set Basic Capital Component Manufacturing Efficiency I",
    43718,
)
L_THUKKER_ADV = (
    "Standup L-Set Thukker Advanced Component Manufacturing Efficiency",
    45641,
)
M_BIO = ("Standup M-Set Biochemical Reactor Material Efficiency I", 46494)
M_COMPOSITE = (
    "Standup M-Set Composite Reactor Material Efficiency I",
    46486,
)
M_HYBRID = ("Standup M-Set Hybrid Reactor Material Efficiency I", 46490)
M_ASTEROID = ("Standup M-Set Asteroid Ore Grading Processor I", 46633)
M_ICE = ("Standup M-Set Ice Grading Processor I", 46635)
M_MOON = ("Standup M-Set Moon Ore Grading Processor I", 46637)

_next_id = [1_049_000_000_000]


def rigs(*pairs) -> List[dict]:
    return [
        {"name": name, "type_id": type_id, "slot": "rig"}
        for name, type_id in pairs
    ]


def report_structure(
    system_id: int,
    system_name: str,
    name: str,
    type_id: int,
    fitting: Iterable[dict] = (),
    *,
    location_id: Optional[int] = None,
    scanned: bool = True,
    **fields,
) -> EveLocation:
    """One reported structure with a scanned fit (or none)."""
    if location_id is None:
        _next_id[0] += 1
        location_id = _next_id[0]
    fitting = list(fitting)
    return EveLocation.objects.create(
        location_id=location_id,
        location_name=f"{system_name} - {name}",
        solar_system_id=system_id,
        solar_system_name=system_name,
        short_name=name[:32],
        is_structure=True,
        type_id=type_id,
        fitting=fitting,
        fitting_scanned_at=timezone.now() if fitting and scanned else None,
        **fields,
    )


def _sotiyo_tatara(
    system_id, system_name, sotiyo, tatara, monitor=L_MONITOR_II, **taxes
):
    report_structure(
        system_id,
        system_name,
        sotiyo,
        SOTIYO_TYPE_ID,
        rigs(XL_SHIP, XL_THUKKER, XL_LAB),
        **taxes,
    )
    report_structure(
        system_id,
        system_name,
        tatara,
        TATARA_TYPE_ID,
        rigs(L_REACTOR_II, monitor),
        **taxes,
    )


def _hydra(system_id, system_name):
    report_structure(
        system_id,
        system_name,
        "Hydra Manufacturing",
        AZBEL_TYPE_ID,
        rigs(L_CAP_SHIP, L_BASIC_CAP, L_THUKKER_ADV),
    )
    report_structure(
        system_id,
        system_name,
        "Hydra Reactions",
        ATHANOR_TYPE_ID,
        rigs(M_BIO, M_COMPOSITE, M_HYBRID),
    )
    report_structure(
        system_id,
        system_name,
        "Hydra Reprocessing",
        ATHANOR_TYPE_ID,
        rigs(M_ASTEROID, M_ICE, M_MOON),
    )


def report_freeports() -> None:
    """The six planner systems, fitted as the old hardcoded profiles."""
    _sotiyo_tatara(
        AMAMAKE_SYSTEM_ID,
        "Amamake",
        "Police Weapons Facility",
        "Reactions & Reprocessing",
    )
    _sotiyo_tatara(
        HUOLA_SYSTEM_ID, "Huola", "Industry Park", "Reactions & Reprocessing"
    )
    _sotiyo_tatara(
        BASGERIN_SYSTEM_ID,
        "Basgerin",
        "The Forgery",
        "Reactions & Reprocessing",
    )
    _sotiyo_tatara(
        AUNER_SYSTEM_ID,
        "Auner",
        "Guru Forge",
        "Guru Foundry",
        industry_facility_tax=0.01,
        reprocessing_tax=0.03,
    )
    _hydra(GUKARLA_SYSTEM_ID, "Gukarla")
    _hydra(RESBROKO_SYSTEM_ID, "Resbroko")


class ReportedFreeportsMixin:
    """setUpTestData that reports the six freeports."""

    @classmethod
    def setUpTestData(cls):  # pylint: disable=invalid-name
        super().setUpTestData()
        report_freeports()
