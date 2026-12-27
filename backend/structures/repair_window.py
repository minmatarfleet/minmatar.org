"""How long a structure stays open to attack after its timer comes out.

When a reinforcement timer ends, the structure is vulnerable until it repairs.
The timerboard keeps the timer up until then, so the fleet can see how long it
has. Upwell structures repair 15 minutes after an armor (or anchoring) timer
and 30 minutes after the final hull timer. An Orbital Skyhook repairs after 15
minutes (BearThatCares, 2026-12-27). The other types' windows are not confirmed,
so they stay up for an hour.
"""

from datetime import datetime, timedelta

UPWELL_TYPES = frozenset(
    {
        "astrahus",
        "fortizar",
        "keepstar",
        "raitaru",
        "azbel",
        "sotiyo",
        "athanor",
        "tatara",
        "tenebrex_cyno_jammer",
        "pharolux_cyno_beacon",
        "ansiblex_jump_gate",
        "metenox_moon_drill",
    }
)

UPWELL_REPAIR = {
    "armor": timedelta(minutes=15),
    "anchoring": timedelta(minutes=15),
    "hull": timedelta(minutes=30),
}
SKYHOOK_TYPE = "orbital_skyhook"
SKYHOOK_REPAIR = timedelta(minutes=15)
OTHER_REPAIR = timedelta(hours=1)

# The longest window: an active-board query reaches back this far.
LONGEST_REPAIR = max(OTHER_REPAIR, *UPWELL_REPAIR.values())


def repair_window(structure_type: str, state: str) -> timedelta:
    """How long the structure stays vulnerable after this timer ends."""
    if state == "unanchoring":
        # It is gone when the timer ends: nothing left to shoot.
        return timedelta(0)
    if structure_type in UPWELL_TYPES:
        return UPWELL_REPAIR.get(state, timedelta(0))
    if structure_type == SKYHOOK_TYPE:
        return SKYHOOK_REPAIR
    return OTHER_REPAIR


def repair_known(structure_type: str, state: str) -> bool:
    """Whether the window is confirmed. When it isn't, a page must not count
    down to `repair_ends`: that only says when the timer leaves the board."""
    return (
        structure_type in UPWELL_TYPES
        or structure_type == SKYHOOK_TYPE
        or state == "unanchoring"
    )


def repair_ends(structure_type: str, state: str, timer: datetime) -> datetime:
    """When the structure has repaired and the timer leaves the board."""
    return timer + repair_window(structure_type, state)
