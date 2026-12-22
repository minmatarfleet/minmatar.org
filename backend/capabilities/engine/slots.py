"""Do a fit's modules have a place on the hull? Slots, hardpoints, rig size."""

from __future__ import annotations

from collections import Counter

from capabilities.engine.sde import SdeData
from fittings.eft import (
    EFFECT_HI_POWER,
    EFFECT_LO_POWER,
    EFFECT_MED_POWER,
    EFFECT_RIG_SLOT,
)

EFFECT_LAUNCHER_FITTED = 40
EFFECT_TURRET_FITTED = 42
ATTR_RIG_SIZE = 1547

# problem: (effect on the module, hull attribute, subsystem's modifier of it)
PLACES = {
    "high_slots": (EFFECT_HI_POWER, 14, 1374),
    "mid_slots": (EFFECT_MED_POWER, 13, 1375),
    "low_slots": (EFFECT_LO_POWER, 12, 1376),
    "rig_slots": (EFFECT_RIG_SLOT, 1137, None),
    "turrets": (EFFECT_TURRET_FITTED, 102, 1368),
    "launchers": (EFFECT_LAUNCHER_FITTED, 101, 1369),
}


def slot_problems(sde: SdeData, hull: int, module_ids: list[int]) -> list:
    """The places this fit uses more of than the hull has, and "rig_size"
    when a rig is made for another size of hull."""
    used = Counter(
        effect for module in module_ids for effect in sde.effect_ids(module)
    )
    problems = []
    for problem, (effect, attribute, modifier) in PLACES.items():
        available = sde.attrs(hull).get(attribute, 0) + sum(
            sde.attrs(module).get(modifier, 0) for module in module_ids
        )
        if used[effect] > available:
            problems.append(problem)
    hull_size = sde.attrs(hull).get(ATTR_RIG_SIZE)
    if any(
        sde.attrs(module).get(ATTR_RIG_SIZE, hull_size) != hull_size
        for module in module_ids
    ):
        problems.append("rig_size")
    return problems
