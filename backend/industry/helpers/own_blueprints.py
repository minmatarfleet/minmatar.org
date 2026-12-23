"""A pilot's own blueprints and invention skills, from ESI, in place of what
the build planner assumes of everyone."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, replace
from typing import Dict, Iterable, List, Optional, Tuple

from eveuniverse.models import EveType

from eveonline.models import EveCharacterBlueprint, EveCharacterSkill
from industry.helpers.blueprint_efficiency import is_faction_navy_hull
from industry.helpers.build_options import ItemChoice
from industry.helpers.build_planner import get_recipe
from industry.helpers.build_profit import default_quantity
from industry.helpers.invention import AUTO, InventionSkills
from industry.helpers.invention_planner import invention_outcomes
from industry.helpers.type_breakdown import ACTIVITY_REACTION

SKILL_SCIENCE = 3402
SKILL_ADVANCED_INDUSTRY = 3388


@dataclass(frozen=True)
class OwnBlueprint:
    me: int
    te: int
    # Runs on each copy. None for an original.
    runs: Optional[int] = None
    # Equal copies.
    count: int = 1

    def covers(self, runs: int) -> bool:
        """Whether there are enough for jobs of its runs."""
        return self.runs is None or math.ceil(runs / self.runs) <= self.count


def own_blueprints(
    user, blueprint_type_ids: Iterable[int]
) -> Dict[int, List[OwnBlueprint]]:
    """The pilot's blueprints of these types, the best researched first."""
    counts: Dict[Tuple[int, int, int, Optional[int]], int] = defaultdict(int)
    for type_id, me, te, runs in EveCharacterBlueprint.objects.filter(
        character__user=user,
        character__esi_deleted=False,
        type_id__in=set(blueprint_type_ids),
    ).values_list("type_id", "material_efficiency", "time_efficiency", "runs"):
        # ESI: -1 runs is an original, -1 research none at all.
        if runs != 0:
            key = (type_id, max(me, 0), max(te, 0), runs if runs > 0 else None)
            counts[key] += 1
    found: Dict[int, List[OwnBlueprint]] = defaultdict(list)
    for (type_id, me, te, runs), count in counts.items():
        found[type_id].append(OwnBlueprint(me, te, runs, count))
    for rows in found.values():
        # Of equally good ones an original, then the longest copies.
        rows.sort(key=lambda row: (-row.me, -row.te, -(row.runs or math.inf)))
    return found


def _is_reaction(type_id: int) -> bool:
    recipe = get_recipe(type_id)
    return recipe is not None and recipe.activity_id == ACTIVITY_REACTION


def part_blueprints(
    trees: Iterable[Dict[int, Optional[int]]],
    owned: Dict[int, List[OwnBlueprint]],
) -> Tuple[Tuple[int, int, int], ...]:
    """(product, ME, TE) of every part the pilot has the original of. Copies
    run out, so for parts they don't count, and reactions have no research."""
    found = {}
    for tree in trees:
        for product, blueprint in tree.items():
            original = next(
                (row for row in owned.get(blueprint, ()) if row.runs is None),
                None,
            )
            if original is not None and not _is_reaction(product):
                found[product] = (product, original.me, original.te)
    return tuple(found[product] for product in sorted(found))


def _runs(choice: ItemChoice) -> Optional[int]:
    """Runs of the item's own job; None for a reaction or nothing."""
    recipe = get_recipe(choice.type_id)
    if recipe is None or recipe.activity_id == ACTIVITY_REACTION:
        return None
    quantity = choice.quantity
    if quantity is None:
        eve_type = EveType.objects.get(id=choice.type_id)
        quantity = default_quantity(eve_type, recipe)
    return math.ceil(quantity / recipe.product_quantity)


def enough_of(
    choice: ItemChoice, owned: List[OwnBlueprint]
) -> Optional[OwnBlueprint]:
    """The best blueprint the pilot has enough of to build the choice."""
    runs = _runs(choice) if owned else None
    if runs is None:
        return None
    return next((row for row in owned if row.covers(runs)), None)


def with_own_blueprint(
    choice: ItemChoice, best: Optional[OwnBlueprint]
) -> ItemChoice:
    """The choice built from the pilot's `best` blueprint, unless they chose
    something else themselves."""
    if (
        best is None
        or not choice.use_own
        or choice.own_blueprint
        or choice.decryptor != AUTO
    ):
        return choice
    return replace(
        choice,
        me=best.me,
        te=best.te,
        copy_runs=best.runs,
        copies=best.count if best.runs else None,
        owned=True,
    )


def _levels(user, skill_ids: Iterable[int]) -> List[Dict[int, int]]:
    levels: Dict[int, Dict[int, int]] = defaultdict(dict)
    for pk, skill_id, level in EveCharacterSkill.objects.filter(
        character__user=user,
        character__esi_deleted=False,
        skill_id__in=set(skill_ids),
    ).values_list("character_id", "skill_id", "skill_level"):
        levels[pk][skill_id] = level
    return list(levels.values())


def with_own_skills(user, choice: ItemChoice) -> ItemChoice:
    """The choice invented by the pilot's character with the best chance. The
    best skills stay when none of them can invent it. Also for a choice that
    isn't invented now: the decryptors are compared with them."""
    outcome = next(iter(invention_outcomes(choice.type_id)), None)
    if outcome is None or len(outcome.science_skill_ids) != 2:
        return choice
    if outcome.encryption_skill_id is None or is_faction_navy_hull(
        EveType.objects.select_related("eve_group").get(id=choice.type_id)
    ):
        return choice
    needed = (*outcome.science_skill_ids, outcome.encryption_skill_id)
    able = [
        InventionSkills(
            science_1=levels[needed[0]],
            science_2=levels[needed[1]],
            encryption=levels[needed[2]],
            advanced_industry=levels.get(SKILL_ADVANCED_INDUSTRY, 0),
            science=levels.get(SKILL_SCIENCE, 0),
        )
        for levels in _levels(
            user, (*needed, SKILL_ADVANCED_INDUSTRY, SKILL_SCIENCE)
        )
        if all(levels.get(skill, 0) for skill in needed)
    ]
    if not able:
        return choice
    return replace(
        choice,
        invention_skills=max(
            able,
            key=lambda skills: (
                skills.chance_multiplier(),
                skills.advanced_industry,
                skills.science,
            ),
        ),
    )
