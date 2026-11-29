"""Classify EveTypes for buyback acceptance and rate selection."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from eveuniverse.models import EveType

# Stable SDE IDs
CATEGORY_ASTEROID = 25
CATEGORY_PLANETARY_RESOURCES = 42  # P0
CATEGORY_PLANETARY_COMMODITIES = 43  # P1–P4

GROUP_ICE = 465
GROUP_KANGITE = 5086
GROUP_P1 = 1042  # Basic Commodities - Tier 1
GROUP_P2 = 1034
GROUP_P3 = 1040
GROUP_P4 = 1041
GROUP_SALVAGED_MATERIALS = 754
GROUP_ANCIENT_SALVAGE = 966

SALVAGE_GROUPS = frozenset({GROUP_SALVAGED_MATERIALS, GROUP_ANCIENT_SALVAGE})

_PI_GROUP_TO_CATEGORY = {
    GROUP_P1: "p1",
    GROUP_P2: "p2",
    GROUP_P3: "p3",
    GROUP_P4: "p4",
}


class BuybackCategory(str, Enum):
    ORE = "ore"
    P1 = "p1"
    P2 = "p2"
    P3 = "p3"
    P4 = "p4"
    SALVAGE = "salvage"
    ICE = "ice"
    EXCLUDED = "excluded"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Classification:
    category: BuybackCategory
    reject_reason: Optional[str] = None


def classify_eve_type(eve_type: EveType) -> Classification:
    """Map an EveType to a buyback category (ore / ice / P1–P4 / salvage).

    Ice is priced on its own Jita buy, like PI and salvage. Whether an ice
    type is bought at all is the accepted-items allowlist, the same as
    every other category.
    """
    group = getattr(eve_type, "eve_group", None)
    group_id = getattr(group, "id", None)
    category_id = getattr(group, "eve_category_id", None)
    if category_id is None and group is not None:
        cat = getattr(group, "eve_category", None)
        category_id = getattr(cat, "id", None)

    if group_id == GROUP_ICE:
        return Classification(BuybackCategory.ICE)
    if group_id == GROUP_KANGITE:
        return Classification(
            BuybackCategory.EXCLUDED,
            reject_reason="Kangite / Bulwark ores are not accepted",
        )

    if category_id == CATEGORY_ASTEROID:
        return Classification(BuybackCategory.ORE)

    pi_value = _PI_GROUP_TO_CATEGORY.get(group_id)
    if pi_value is not None:
        return Classification(BuybackCategory(pi_value))
    if category_id == CATEGORY_PLANETARY_COMMODITIES:
        return Classification(
            BuybackCategory.UNKNOWN,
            reject_reason="Unrecognized planetary commodity tier",
        )
    if category_id == CATEGORY_PLANETARY_RESOURCES:
        return Classification(
            BuybackCategory.UNKNOWN,
            reject_reason="Raw planetary resources (P0) are not accepted",
        )

    if group_id in SALVAGE_GROUPS:
        return Classification(BuybackCategory.SALVAGE)

    return Classification(
        BuybackCategory.UNKNOWN,
        reject_reason="Item type is not accepted for buyback",
    )
