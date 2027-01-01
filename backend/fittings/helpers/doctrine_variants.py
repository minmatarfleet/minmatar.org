"""Which ships each variant of a doctrine has, and where each is flown.

Editors set each variant's ships. A Navy list starts as the doctrine's own
without the hulls a Navy gate refuses. docs/fittings.md, "Navy and Open".
"""

from __future__ import annotations

import re
from typing import Iterable

from eveuniverse.models import EveType, EveTypeDogmaAttribute

from eveonline.models import EveLocation
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting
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
NAVY_NAME = re.compile(r"\b(Navy|Fleet) |\b(Navy|Fleet) Issue$")
META_LEVEL_ID = 633
META_LEVEL_PIRATE = 8
# Pirate hulls whose meta level the SDE leaves at 0.
PIRATE_HULLS = ("Mamba", "Mekubal", "Tholos", "Anhinga", "Akoman")


def _passes_gate(name: str, group: str, meta_level: float) -> bool:
    pirate = name in PIRATE_HULLS or meta_level >= META_LEVEL_PIRATE
    return group in GATE_GROUPS and (
        bool(NAVY_NAME.search(name)) or not pirate
    )


def hulls_through_navy_gate(ship_ids: Iterable[int]) -> set[int]:
    """Those a Navy gate lets in: tech 1 and navy, no capitals. A hull the
    universe data lacks isn't one."""
    ship_ids = set(ship_ids)
    if not ship_ids:
        return set()
    meta_levels = dict(
        EveTypeDogmaAttribute.objects.filter(
            eve_type_id__in=ship_ids, eve_dogma_attribute_id=META_LEVEL_ID
        ).values_list("eve_type_id", "value")
    )
    return {
        type_id
        for type_id, name, group in EveType.objects.filter(
            id__in=ship_ids
        ).values_list("id", "name", "eve_group__name")
        if _passes_gate(name, group or "", meta_levels.get(type_id) or 0)
    }


def starting_navy_composition(composition: dict) -> dict:
    """What a new Navy list starts as: ``{role: fitting ids}``."""
    ship_ids = dict(
        EveFitting.all_objects.filter(
            pk__in={i for ids in composition.values() for i in ids}
        ).values_list("pk", "ship_id")
    )
    allowed = hulls_through_navy_gate(ship_ids.values())
    return {
        role: [i for i in ids if ship_ids.get(i) in allowed]
        for role, ids in composition.items()
    }


def variants_of(placement: EveDoctrineFitting) -> list[DoctrineVariant]:
    """For a doctrine with a Navy variant."""
    if placement.variant:
        return [DoctrineVariant(placement.variant)]
    return [NAVY, OPEN]


def placements_in_variant(
    placements: Iterable[EveDoctrineFitting], variant: str
) -> list[EveDoctrineFitting]:
    """The placements a fleet flying this variant picks from. A fleet without
    one flies the doctrine's own list, which is Open's."""
    return [p for p in placements if (variant or OPEN) in variants_of(p)]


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
