"""Which ships each variant of a doctrine has, and where each is flown.

Nobody sorts the ships by hand: a fit's hull and what it does in the doctrine
say which variants it is in. docs/fittings.md, "Navy and Open", has the rules.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from eveuniverse.models import EveType, EveTypeDogmaAttribute

from eveonline.models import EveLocation
from fittings.fleet_role import FleetRole
from fittings.helpers.fleet_roles import doctrine_role
from fittings.models import ACADEMY_ROLE, EveDoctrine, EveDoctrineFitting
from fittings.variant import DoctrineVariant

NAVY = DoctrineVariant.NAVY
OPEN = DoctrineVariant.OPEN

# Tech 2 and tech 3 hulls and capitals have ship groups of their own, so a
# hull in one of these is tech 1, navy or pirate.
GATE_GROUPS = (
    "Frigate",
    "Destroyer",
    "Cruiser",
    "Combat Battlecruiser",
    "Attack Battlecruiser",
    "Battleship",
)
# The hulls a tech 1 logistics pilot flies. A battleship with remote repairers
# is no stand-in for a logistics ship: it stays in both variants.
TECH_1_LOGI_GROUPS = ("Frigate", "Cruiser")
TECH_2_LOGI_GROUPS = ("Logistics Frigate", "Logistics")

NAVY_NAME = re.compile(r"\b(Navy|Fleet) |\b(Navy|Fleet) Issue$")
META_LEVEL_ID = 633
META_LEVEL_PIRATE = 8
# Pirate hulls whose meta level the SDE leaves at 0.
PIRATE_HULLS = ("Mamba", "Mekubal", "Tholos", "Anhinga", "Akoman")


@dataclass(frozen=True)
class Hull:
    passes_gate: bool = False
    tech_1_logi_size: bool = False
    tech_2_logi: bool = False


def _hull(name: str, group: str, meta_level: float) -> Hull:
    pirate = name in PIRATE_HULLS or meta_level >= META_LEVEL_PIRATE
    return Hull(
        passes_gate=group in GATE_GROUPS
        and (bool(NAVY_NAME.search(name)) or not pirate),
        tech_1_logi_size=group in TECH_1_LOGI_GROUPS,
        tech_2_logi=group in TECH_2_LOGI_GROUPS,
    )


def hulls_for(ship_ids: Iterable[int]) -> dict[int, Hull]:
    """{hull type id: what the rules need to know about it}."""
    ship_ids = set(ship_ids)
    if not ship_ids:
        return {}
    meta_levels = dict(
        EveTypeDogmaAttribute.objects.filter(
            eve_type_id__in=ship_ids, eve_dogma_attribute_id=META_LEVEL_ID
        ).values_list("eve_type_id", "value")
    )
    return {
        type_id: _hull(name, group or "", meta_levels.get(type_id) or 0)
        for type_id, name, group in EveType.objects.filter(
            id__in=ship_ids
        ).values_list("id", "name", "eve_group__name")
    }


def _is_tech_1_logi(placement: EveDoctrineFitting, hull: Hull) -> bool:
    """A tech 1 logistics ship members bring. The Academy's own doesn't
    count: its pilots fly it in either variant."""
    return (
        placement.role != ACADEMY_ROLE
        and hull.passes_gate
        and hull.tech_1_logi_size
        and doctrine_role(placement) == FleetRole.REMOTE_REPAIR
    )


def fitting_variants(
    placements: Iterable[EveDoctrineFitting], hulls: dict[int, Hull]
) -> dict[int, list[DoctrineVariant]]:
    """{placement id: the variants it is in}, for a doctrine with both.

    Takes the whole doctrine: Open only leaves out tech 1 logistics when the
    doctrine has tech 2 logistics to bring instead."""
    placements = list(placements)
    tech_2_logi = any(
        hulls.get(placement.fitting.ship_id, Hull()).tech_2_logi
        for placement in placements
    )
    found = {}
    for placement in placements:
        hull = hulls.get(placement.fitting.ship_id, Hull())
        variants = found[placement.pk] = []
        if hull.passes_gate:
            variants.append(NAVY)
        if not (tech_2_logi and _is_tech_1_logi(placement, hull)):
            variants.append(OPEN)
    return found


def placements_in_variant(
    placements: Iterable[EveDoctrineFitting], variant: str
) -> list[EveDoctrineFitting]:
    """The placements a fleet flying this variant picks from. A blank variant
    is a fleet without one: every ship."""
    placements = list(placements)
    if not variant:
        return placements
    variants = fitting_variants(
        placements, hulls_for(p.fitting.ship_id for p in placements)
    )
    return [p for p in placements if variant in variants[p.pk]]


def suggested_variant(location: EveLocation) -> DoctrineVariant:
    """What the editor starts a staging on when someone adds a Navy variant:
    the navy gates are around the home staging."""
    return NAVY if location.staging_active else OPEN


def default_variant(
    doctrine: EveDoctrine, location: EveLocation | None
) -> DoctrineVariant:
    """What a fleet from here starts on: the editors' choice, else Open."""
    chosen = (doctrine.default_variants or {}).get(
        str(location.pk) if location else ""
    )
    return DoctrineVariant(chosen) if chosen else OPEN


def variant_for_fleet(
    doctrine: EveDoctrine | None,
    location: EveLocation | None,
    chosen: str | None,
) -> str:
    """What a fleet keeps: the FC's choice or the staging's default. Blank
    for a doctrine without a Navy variant."""
    if doctrine is None or not doctrine.navy_variant:
        return ""
    return str(chosen or default_variant(doctrine, location))
