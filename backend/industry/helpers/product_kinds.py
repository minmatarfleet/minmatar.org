"""Where a product sits on the Supply Chain pages, and how it can move.

The tab and kind come from the EVE group, not from the strategy: we build
many of the "imported" items ourselves.
"""

from __future__ import annotations

from eveuniverse.models import EveType

from industry.helpers.build_planner import (
    CAPITAL_SHIP_GROUPS,
    CATEGORY_SHIP,
    GROUP_ADVANCED_CAPITAL_CONSTRUCTION_COMPONENTS,
    GROUP_BIOCHEMICAL,
    GROUP_CAPITAL_CONSTRUCTION_COMPONENTS,
    GROUP_COMPOSITE,
    GROUP_CONSTRUCTION_COMPONENTS,
    GROUP_FUEL_BLOCK,
    GROUP_HYBRID_POLYMERS,
)

SHIPS = "ships"
COMPONENTS = "components"
MATERIALS = "materials"

MARKET = "market"
CONTRACTS = "contracts"
ORDERS = "orders"
BUILDS = "builds"
BUYBACK = "buyback"

# In the order the bars and the color key show them.
WAYS = {
    SHIPS: (MARKET, CONTRACTS, ORDERS),
    COMPONENTS: (MARKET, CONTRACTS, BUILDS),
    MATERIALS: (MARKET, BUYBACK),
}

OTHER = "other"

CATEGORY_ASTEROID = 25
CATEGORY_PLANETARY_RESOURCES = 42
CATEGORY_PLANETARY_COMMODITIES = 43
GROUP_MINERAL = 18
GROUP_ICE_PRODUCT = 423
GROUP_ICE = 465

_REACTION_GROUPS = frozenset(
    {
        428,  # Intermediate Materials
        GROUP_COMPOSITE,
        GROUP_BIOCHEMICAL,
        GROUP_HYBRID_POLYMERS,
        4096,  # Molecular-Forged Materials
    }
)

_COMPONENT_KINDS = {
    GROUP_CAPITAL_CONSTRUCTION_COMPONENTS: "capital_part",
    GROUP_CONSTRUCTION_COMPONENTS: "core_part",
    GROUP_ADVANCED_CAPITAL_CONSTRUCTION_COMPONENTS: "core_part",
    GROUP_FUEL_BLOCK: "fuel_block",
    **{group_id: "reaction" for group_id in _REACTION_GROUPS},
}

# Tech II and III hulls count with the size they fly as.
_SHIP_KINDS = {
    "frigate": (
        "Frigate",
        "Assault Frigate",
        "Covert Ops",
        "Electronic Attack Ship",
        "Expedition Frigate",
        "Interceptor",
        "Logistics Frigate",
        "Stealth Bomber",
    ),
    "destroyer": (
        "Destroyer",
        "Command Destroyer",
        "Interdictor",
        "Tactical Destroyer",
    ),
    "cruiser": (
        "Cruiser",
        "Combat Recon Ship",
        "Flag Cruiser",
        "Force Recon Ship",
        "Heavy Assault Cruiser",
        "Heavy Interdiction Cruiser",
        "Logistics",
        "Strategic Cruiser",
    ),
    "battlecruiser": (
        "Combat Battlecruiser",
        "Attack Battlecruiser",
        "Command Ship",
    ),
    "battleship": ("Battleship", "Black Ops", "Marauder"),
}
_SHIP_KIND_BY_GROUP = {
    group: kind for kind, groups in _SHIP_KINDS.items() for group in groups
}


def product_tab_and_kind(eve_type: EveType) -> tuple[str, str]:
    """(tab, kind) of a product. Needs ``eve_type.eve_group`` loaded."""
    group = eve_type.eve_group
    if group.eve_category_id == CATEGORY_SHIP:
        if group.id in CAPITAL_SHIP_GROUPS:
            return SHIPS, "capital"
        return SHIPS, _SHIP_KIND_BY_GROUP.get(group.name, OTHER)
    if group.id == GROUP_MINERAL:
        return MATERIALS, "mineral"
    if group.id == GROUP_ICE_PRODUCT:
        return MATERIALS, "ice"
    if group.eve_category_id in (
        CATEGORY_PLANETARY_RESOURCES,
        CATEGORY_PLANETARY_COMMODITIES,
    ):
        return MATERIALS, "planetary"
    if group.eve_category_id == CATEGORY_ASTEROID:
        return MATERIALS, OTHER
    if group.name.startswith("Rig "):
        return COMPONENTS, "rig"
    return COMPONENTS, _COMPONENT_KINDS.get(group.id, OTHER)
