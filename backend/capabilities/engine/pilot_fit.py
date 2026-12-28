"""Does a fit go together with one pilot's skills, and what makes it?

Fitting is the hull, the modules, CPU, power grid and calibration. Ammo and
drones a pilot can't use yet are the skill plan's business: the ship still
undocks without them.

Pure Python over an SdeData snapshot. fittings/helpers/pilot_fit.py feeds it.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field, replace
from itertools import combinations

from capabilities.engine.dogma import check_fit
from capabilities.engine.fit import ParsedFit
from capabilities.engine.requirements import (
    fit_plan,
    hard_requirements,
    meets,
    train_days,
)
from capabilities.engine.sde import SdeData
from capabilities.engine.slots import slot_problems

# Past three kinds of module it is another fit, not this one with swaps.
MAX_SWAPS = 3
_CALIBRE_RE = re.compile(r"\b\d+\s*mm\b", re.IGNORECASE)


@dataclass
class Swap:
    module: int
    substitute: int
    count: int
    # What the swap saves on this pilot's ship, all copies together.
    cpu: float
    power: float


@dataclass
class MissingSkill:
    skill: int
    have: int
    need: int


@dataclass
class PilotFit:
    fits: bool
    # Has the skills to sit in the hull and use every module.
    can_use: bool
    cpu_used: float
    cpu_output: float
    power_used: float
    power_output: float
    # What one copy of each module takes on this pilot's ship.
    module_loads: dict[int, tuple[float, float]] = field(default_factory=dict)
    # In what order to train them: what the modules ask for, then what gives
    # the CPU and power grid.
    missing: list[MissingSkill] = field(default_factory=list)
    days: float = 0.0
    # False when no training makes it fit: it is over at all V as well.
    trainable: bool = True
    swaps: list[Swap] = field(default_factory=list)


def _calibre(name: str) -> frozenset[str]:
    return frozenset(
        found.replace(" ", "").lower() for found in _CALIBRE_RE.findall(name)
    )


def compact_versions(sde: SdeData, module: int, same_family) -> list[int]:
    """The Compact modules that do the same job at the same size.

    ``same_family(name, other)`` says whether two module names are the same
    thing in another quality (fittings.helpers.module_substitutions).
    """
    name, group = sde.name(module), sde.group_id(module)
    return [
        type_id
        for type_id, (other, other_group) in sde.types.items()
        if other_group == group
        and type_id != module
        and "Compact" in other
        and _calibre(other) == _calibre(name)
        and same_family(name, other)
    ]


class _Check:
    """One fit against one pilot, with or without swaps."""

    def __init__(self, sde: SdeData, fit: ParsedFit, skills: dict[int, int]):
        self.sde = sde
        # Launching five drones is a skill, not a fitting problem.
        self.fit = replace(fit, drones=[])
        self.skills = skills

    def can_use(self, type_id: int) -> bool:
        return meets(self.skills, hard_requirements(self.sde, [type_id]))

    def result(self, substitutes: dict[int, int] | None = None):
        return check_fit(
            self.sde, self.fit.fit_items(substitutes), self.skills
        )

    def goes_together(self, substitutes: dict[int, int]) -> bool:
        modules = [substitutes.get(m, m) for m in self.fit.module_ids]
        return self.result(substitutes).fits and not slot_problems(
            self.sde, self.fit.hull, modules
        )


def _find_swaps(check: _Check, options: dict[int, list[int]]) -> list[Swap]:
    """The fewest modules to change so the pilot can fit it, or none.

    ``options`` lists what each fitted module may become, best first. A
    module the pilot can't use has to change.
    """
    if not check.can_use(check.fit.hull):
        return []
    counts = Counter(check.fit.module_ids)
    usable = {}
    for module in counts:
        for substitute in options.get(module, ()):
            if check.can_use(substitute):
                usable[module] = substitute
                break
    must = [m for m in counts if not check.can_use(m)]
    if any(m not in usable for m in must):
        return []
    may = [m for m in usable if m not in must]
    base = check.result()

    def saved(module):
        result = check.result({module: usable[module]})
        return (
            base.cpu_used - result.cpu_used,
            base.power_used - result.power_used,
        )

    savings = {m: saved(m) for m in usable}
    may = [m for m in may if max(savings[m]) > 0]
    found = []
    for extra in range(0, max(0, MAX_SWAPS - len(must)) + 1):
        for chosen in combinations(may, extra):
            modules = [*must, *chosen]
            if modules and check.goes_together(
                {m: usable[m] for m in modules}
            ):
                found.append(modules)
    if not found:
        return []
    # Fewest modules changed; then the change that saves no more than needed.
    best = min(
        found,
        key=lambda ms: (
            sum(counts[m] for m in ms),
            sum(sum(savings[m]) for m in ms),
        ),
    )
    return [
        Swap(
            module=m,
            substitute=usable[m],
            count=counts[m],
            cpu=savings[m][0],
            power=savings[m][1],
        )
        for m in sorted(best, key=check.fit.module_ids.index)
    ]


def check_pilot(
    sde: SdeData,
    fit: ParsedFit,
    skills: dict[int, int],
    options: dict[int, list[int]] | None = None,
) -> PilotFit:
    check = _Check(sde, fit, skills)
    result = check.result()
    needed = hard_requirements(sde, [fit.hull, *fit.module_ids])
    can_use = meets(skills, needed)
    answer = PilotFit(
        fits=(
            can_use
            and result.fits
            and not slot_problems(sde, fit.hull, fit.module_ids)
        ),
        can_use=can_use,
        cpu_used=result.cpu_used,
        cpu_output=result.cpu_output,
        power_used=result.power_used,
        power_output=result.power_output,
        module_loads=result.module_loads,
    )
    if answer.fits:
        return answer
    able = {
        **skills,
        **{s: max(skills.get(s, 0), lv) for s, lv in needed.items()},
    }
    extra, problems = fit_plan(sde, check.fit, able)
    target = {**needed, **extra}
    answer.trainable = not problems
    answer.missing = [
        MissingSkill(skill=s, have=skills.get(s, 0), need=lv)
        for s, lv in target.items()
        if lv > skills.get(s, 0)
    ]
    answer.days = sum(
        train_days(sde, m.skill, m.have, m.need) for m in answer.missing
    )
    answer.swaps = _find_swaps(check, options or {})
    return answer
