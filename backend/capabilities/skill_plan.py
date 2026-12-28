"""A fitting's skill plan: Minimum and Optimal, from no skills or a pilot's.

Minimum is what a pilot needs to fly the fit in a fleet: the skills to sit
in the hull and fit every module (required and fit levels), the support
skills the capability engine counts as core, and the alliance's core
skillset (Magic 14). Optimal is everything the engine rates worth taking
further, on top of Minimum.

Doctrine fits read their stored requirement set, which carries the doctrine
team's overrides and the Proven pilots' levels. Any other fit (a Fleet Roles
guide's standard fit that no doctrine flies) is computed from the SDE
snapshot on demand and cached.

``pilot_plan`` is the same two tiers less what one character has trained.
"""

from __future__ import annotations

import hashlib
import json

from django.core.cache import cache

from capabilities import services
from capabilities.engine import plan as plan_mod
from capabilities.engine.fit import parse_fit
from capabilities.engine.requirements import Requirements, compute
from capabilities.models import CapabilitySkill
from eveonline.models import EveCharacterSkill, EveSkillset
from fittings.models import EveFitting

CORE_SKILLSET_NAME = "Magic 14"
CACHE_SECONDS = 6 * 60 * 60
CACHE_VERSION = 2

GROUP_FLY = "fly"
GROUP_FIT = "fit"
GROUP_CORE_SKILLSET = "core_skillset"
GROUP_SUPPORT = "support"
GROUP_PREREQUISITE = "prerequisite"
GROUPS = (
    GROUP_FLY,
    GROUP_FIT,
    GROUP_CORE_SKILLSET,
    GROUP_SUPPORT,
    GROUP_PREREQUISITE,
)


def _skill_info():
    """(ranks, prerequisites, names, ids by name) from CapabilitySkill."""
    if not CapabilitySkill.objects.exists():
        services.refresh_skill_info()
    ranks, prereqs, names, ids = {}, {}, {}, {}
    for skill_id, name, rank, pre in CapabilitySkill.objects.values_list(
        "skill_id", "name", "rank", "prerequisites"
    ):
        ranks[skill_id] = rank
        names[skill_id] = name
        ids[name.lower()] = skill_id
        prereqs[skill_id] = {int(k): v for k, v in pre.items()}
    return ranks, prereqs, names, ids


def _core_skillset() -> EveSkillset | None:
    return EveSkillset.objects.filter(name=CORE_SKILLSET_NAME).first()


def core_skillset_targets(
    skillset: EveSkillset | None, ids: dict[str, int]
) -> dict[int, int]:
    """{skill: level} from a skillset's "Skill Name 4" lines."""
    targets: dict[int, int] = {}
    if skillset is None:
        return targets
    for raw in (skillset.skills or "").splitlines():
        name, _, level = raw.strip().rpartition(" ")
        skill = ids.get(name.strip().lower())
        if skill and level.isdigit():
            targets[skill] = max(targets.get(skill, 0), int(level))
    return targets


def _requirements(fitting: EveFitting, sde, rs) -> Requirements | None:
    if rs is not None:
        return services.requirements_from_set(rs)
    if sde is None:
        return None
    fit = parse_fit(sde, fitting.eft_format, fitting.minimum_pod)
    if fit.hull is None:
        return None
    return compute(
        sde,
        fit,
        capability_override=fitting.capability or None,
        substitutes=services._substitutes(  # pylint: disable=protected-access
            fitting
        ),
        overrides=services._overrides(  # pylint: disable=protected-access
            fitting
        ),
    )


def _live_inputs(fitting: EveFitting) -> str:
    """What a computed (non-doctrine) plan depends on besides the EFT."""
    raw = json.dumps(
        [
            fitting.capability or "",
            fitting.minimum_pod or "",
            fitting.skill_override_snapshot(),
            services._substitutes(fitting),  # pylint: disable=protected-access
        ],
        sort_keys=True,
        default=str,
    )
    return "live-" + hashlib.sha256(raw.encode()).hexdigest()[:16]


def _group(skill, fly, req: Requirements, core_skillset) -> str:
    row = req.rows.get(skill)
    if skill in fly:
        return GROUP_FLY
    if row and (row.required_level or row.fit_level):
        return GROUP_FIT
    if skill in core_skillset:
        return GROUP_CORE_SKILLSET
    if row:
        return GROUP_SUPPORT
    return GROUP_PREREQUISITE


def _tier(steps, names, groups, levels) -> dict:
    """Each skill once, at the last level the steps take it to, in plan order."""
    final: dict[int, int] = {}
    for step in steps:
        final.pop(step.skill, None)
        final[step.skill] = step.level
    return {
        "days": plan_mod.total_days(steps),
        "sp": plan_mod.total_sp(steps),
        "skills": [
            {
                "skill_id": skill,
                "name": names.get(skill, f"Skill {skill}"),
                "have": levels.get(skill, 0),
                "level": level,
                "group": groups(skill),
            }
            for skill, level in final.items()
        ],
        "eve_text": plan_mod.eve_text(steps, names),
    }


def build_plan(
    req: Requirements,
    *,
    fly: dict[int, int],
    core_skillset: dict[int, int],
    ranks,
    prereqs,
    names,
) -> dict:
    """Minimum and Optimal tiers from requirement rows (pure, for tests)."""
    minimum: dict[int, int] = {}
    optimal: dict[int, int] = {}

    def want(targets, skill, level):
        if level > targets.get(skill, 0):
            targets[skill] = level

    for skill, row in req.rows.items():
        level = max(row.required_level, row.fit_level, row.core_level)
        want(minimum, skill, level)
        want(optimal, skill, max(level, row.optimal_level))
    for skill, level in {**fly, **core_skillset}.items():
        want(minimum, skill, level)
        want(optimal, skill, level)

    minimum = {s: lv for s, lv in minimum.items() if lv > 0}
    optimal = {s: lv for s, lv in optimal.items() if lv > 0}

    def groups(skill):
        return _group(skill, fly, req, core_skillset)

    return _tiers(minimum, optimal, ranks, prereqs, names, groups)


def _tiers(
    minimum, optimal, ranks, prereqs, names, groups, levels=None, sp=None
) -> dict:
    """Both tiers past the trained ``levels``; Optimal is only what Minimum
    leaves out."""
    levels = levels or {}
    minimum_steps = plan_mod.plan(minimum, levels, ranks, prereqs, sp)
    done = {(step.skill, step.level) for step in minimum_steps}
    optimal_steps = [
        step
        for step in plan_mod.plan(optimal, levels, ranks, prereqs, sp)
        if (step.skill, step.level) not in done
    ]
    return {
        "minimum": _tier(minimum_steps, names, groups, levels),
        "optimal": _tier(optimal_steps, names, groups, levels),
    }


def pilot_plan(plan: dict, character) -> dict:
    """What is left of a fit's plan (``fitting_skill_plan``) for a character:
    trained levels are out, and skill points inside a level count."""
    ranks, prereqs, names, _ = _skill_info()
    minimum = {s["skill_id"]: s["level"] for s in plan["minimum"]["skills"]}
    further = {s["skill_id"]: s["level"] for s in plan["optimal"]["skills"]}
    group = {
        s["skill_id"]: s["group"]
        for tier in (plan["optimal"], plan["minimum"])
        for s in tier["skills"]
    }
    levels: dict[int, int] = {}
    points: dict[int, int] = {}
    for skill, level, sp in EveCharacterSkill.objects.filter(
        character=character
    ).values_list("skill_id", "skill_level", "skill_points"):
        if level >= levels.get(skill, 0):
            levels[skill] = level
            points[skill] = sp
    return {
        "character_id": character.character_id,
        "name": character.character_name,
        **_tiers(
            minimum,
            {**minimum, **further},
            ranks,
            prereqs,
            names,
            lambda skill: group.get(skill, GROUP_PREREQUISITE),
            levels,
            points,
        ),
    }


def fitting_skill_plan(fitting: EveFitting) -> dict | None:
    """The fit's Minimum and Optimal plans, or None when it can't be rated."""
    sde = services.current_sde()
    rs = services.current_set(fitting.pk)
    skillset = _core_skillset()
    key = ":".join(
        str(part)
        for part in (
            "fitting_skill_plan",
            CACHE_VERSION,
            fitting.pk,
            fitting.latest_version or fitting.updated_at.isoformat(),
            rs.pk if rs else _live_inputs(fitting),
            sde.build if sde else "-",
            (
                skillset.updated_at.isoformat()
                if skillset and skillset.updated_at
                else "-"
            ),
        )
    )
    cached = cache.get(key)
    if cached is not None:
        return cached

    req = _requirements(fitting, sde, rs)
    if req is None:
        return None
    ranks, prereqs, names, ids = _skill_info()
    fly = {}
    if sde is not None:
        fly = sde.with_prerequisites(sde.required_skills(fitting.ship_id))
    core = core_skillset_targets(skillset, ids)
    result = {
        "fitting_id": fitting.pk,
        "fitting_name": fitting.name,
        "ship_id": fitting.ship_id,
        "fleet_role": fitting.fleet_role or None,
        "core_skillset": skillset.name if skillset else None,
        **build_plan(
            req,
            fly=fly,
            core_skillset=core,
            ranks=ranks,
            prereqs=prereqs,
            names=names,
        ),
    }
    cache.set(key, result, CACHE_SECONDS)
    return result
