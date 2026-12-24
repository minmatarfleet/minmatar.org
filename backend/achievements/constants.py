"""What each stamp is given for.

The milestones are the approved ones (docs/design/pilot-achievements). The
website draws the stamps from the codes here (frontend
``src/data/achievements/stamps.ts``).
"""

from __future__ import annotations

from datetime import date

from eveonline.constants import (
    MINMATAR_FLEET_ALLIANCE_ID,
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)

# A kill or loss counts when the pilot was flying for one of these.
OUR_ALLIANCE_IDS = frozenset(
    {MINMATAR_FLEET_ALLIANCE_ID, MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID}
)

ROLE_FLEET_COMMAND = "fleet-command"
ROLE_DAMAGE = "damage"

# The ships of each Fleet Roles guide (frontend src/data/fleet-roles/). Keep
# them the same: tests/test_roles.py compares the two.
ROLE_SHIPS: dict[str, frozenset[int]] = {
    "logi": frozenset({11987, 49713, 634, 625}),
    "support": frozenset({12017, 11961, 29990, 17740}),
    "disruption": frozenset({29344, 37480, 37483, 22452, 33472}),
    "capacitor": frozenset({643, 17922, 17920}),
    "ewar": frozenset({584, 11194, 640}),
}
ROLE_BY_SHIP = {
    ship: role for role, ships in ROLE_SHIPS.items() for ship in ships
}

SHIP_CATEGORY_ID = 6
# Damage is any combat ship outside the lists above, so every ship group but
# these.
NON_COMBAT_GROUP_IDS = frozenset(
    {
        28,  # Hauler
        29,  # Capsule
        31,  # Shuttle
        237,  # Corvette
        380,  # Deep Space Transport
        463,  # Mining Barge
        513,  # Freighter
        543,  # Exhumer
        883,  # Capital Industrial Ship
        902,  # Jump Freighter
        941,  # Industrial Command Ship
        1022,  # Prototype Exploration Ship
        1202,  # Blockade Runner
        1283,  # Expedition Frigate
        2001,  # Citizen Ships
        4902,  # Expedition Command Ship
        5087,  # Special Edition Yachts
    }
)

# (paper, fleets needed), best first. One fleet is a single stamp ("first").
PAPERS = ("platinum", "gold", "silver", "bronze")
MILESTONES: dict[str, tuple[int, int, int, int]] = {
    ROLE_FLEET_COMMAND: (100, 50, 25, 10),
    ROLE_DAMAGE: (500, 250, 100, 25),
    "logi": (100, 50, 25, 10),
    "support": (100, 50, 25, 10),
    "disruption": (100, 50, 25, 10),
    "capacitor": (50, 25, 10, 5),
    "ewar": (50, 25, 10, 5),
}


def paper_for(role: str, fleets: int) -> str:
    """The best paper a pilot has reached in a role."""
    for paper, needed in zip(PAPERS, MILESTONES[role]):
        if fleets >= needed:
            return paper
    return "standard" if fleets > 1 else "first"


# Gold paper, with the rank on it.
TOP_PILOTS = 10

# A fleet was in a deployment's area when this share of its pilots was last
# seen there: some fly home before the tracking stops.
FLEET_IN_AREA_SHARE = 0.1

# Killmails are complete from this Thursday on.
WEEKLY_TOPS_START = date(2024, 4, 18)
# Characters report their killmails late, so a week is decided a day after it
# ends.
WEEKLY_TOPS_DELAY_HOURS = 24

WEEKLY_TOPS = (
    "solo",
    "small-gang",
    "fleet",
    "fc",
    "support",
    "capital",
)
