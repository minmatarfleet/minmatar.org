"""Skill plans: import from EVE's text, links to doctrines and fittings, and
what a pilot's characters still lack.

A skill plan is an ``EveSkillset``. Readiness owns them
(``skillsets.manage``). Nothing here logs skill names against a pilot beyond
the response the pilot asked for; reads are limited to the caller's own
characters.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from django.db.models import Q
from django.db.models.functions import Lower
from eveuniverse.models import EveType, EveTypeDogmaAttribute

from applications.l3arn import is_academy
from capabilities.models import CapabilitySkill, CharacterFittingReadiness
from eveonline.models import EveCharacter, EveCharacterSkill, EveSkillset
from fittings.models import EveDoctrineFitting, EveFitting
from learning.models import SkillPlanLink
from srp.helpers import visible_srp_amounts

SKILL_CATEGORY_ID = 16
ATTR_SKILL_RANK = 275
# Skill points to train one rank of a level (250 * 2^(2.5 * (level - 1))).
LEVEL_POINTS = {1: 250, 2: 1414, 3: 8000, 4: 45255, 5: 256000}

IMPORT_MAX_LINES = 500
IMPORT_MAX_LINE_LENGTH = 200

ROMAN_LEVELS = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}
_LINE = re.compile(r"^(?P<name>.+?)[\s]+(?P<level>\S+)$")


@dataclass
class ImportResult:
    skills: list[tuple[str, int]] = field(default_factory=list)
    errors: list[tuple[int, str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _level_of(token: str) -> int | None:
    """1 to 5 from "3" or "III"; None when it is neither."""
    token = token.strip().upper()
    if token.isdigit():
        return int(token)
    return ROMAN_LEVELS.get(token)


def parse_plan_text(text: str) -> ImportResult:
    """Read EVE's skill plan text: one "Skill Name Level" per line.

    The level is arabic (1-5) or roman (I-V). Blank lines are skipped. A
    skill listed twice keeps its highest level. Every bad line is reported
    with its line number; nothing is guessed.
    """
    result = ImportResult()
    parsed: list[tuple[int, str, str, int]] = []
    seen_lines = 0
    for number, raw in enumerate((text or "").splitlines(), start=1):
        line = raw.replace("\ufeff", "").strip()
        if not line:
            continue
        seen_lines += 1
        if seen_lines > IMPORT_MAX_LINES:
            result.errors.append(
                (
                    number,
                    line[:IMPORT_MAX_LINE_LENGTH],
                    f"Too many lines (at most {IMPORT_MAX_LINES}).",
                )
            )
            break
        shown = line[:IMPORT_MAX_LINE_LENGTH]
        if len(line) > IMPORT_MAX_LINE_LENGTH:
            result.errors.append((number, shown, "Line is too long."))
            continue
        match = _LINE.match(line)
        if match is None:
            result.errors.append(
                (number, shown, "Expected a skill name and a level.")
            )
            continue
        level = _level_of(match.group("level"))
        if level is None:
            result.errors.append(
                (
                    number,
                    shown,
                    f'"{match.group("level")[:20]}" is not a level (1-5 or '
                    "I-V).",
                )
            )
            continue
        if level not in LEVEL_POINTS:
            result.errors.append(
                (number, shown, "Skill levels run from 1 to 5.")
            )
            continue
        parsed.append((number, shown, match.group("name").strip(), level))

    wanted = {name.lower() for _, _, name, _ in parsed}
    canonical = dict(
        EveType.objects.annotate(lowered=Lower("name"))
        .filter(
            eve_group__eve_category_id=SKILL_CATEGORY_ID,
            published=True,
            lowered__in=wanted,
        )
        .values_list("lowered", "name")
    )
    levels: dict[str, int] = {}
    for number, shown, name, level in parsed:
        official = canonical.get(name.lower())
        if official is None:
            result.errors.append((number, shown, f"Unknown skill: {name}."))
            continue
        if official in levels:
            result.warnings.append(
                f"{official} is listed more than once; kept the highest "
                "level."
            )
        levels[official] = max(levels.get(official, 0), level)
    result.skills = list(levels.items())
    return result


def skill_points(lines: list[tuple[str, int]]) -> int:
    """Total skill points to train these (name, level) lines."""
    ranks = {
        row.eve_type.name: row.value
        for row in EveTypeDogmaAttribute.objects.filter(
            eve_dogma_attribute_id=ATTR_SKILL_RANK,
            eve_type__name__in=[name for name, _ in lines],
        ).select_related("eve_type")
    }
    return int(
        sum(LEVEL_POINTS[level] * ranks.get(name, 1) for name, level in lines)
    )


def plan_lines(plan: EveSkillset) -> list[tuple[str, int]]:
    """A plan's (skill name, level) lines, each skill once at its top level."""
    levels: dict[str, int] = {}
    for raw in (plan.skills or "").splitlines():
        name, _, level = raw.strip().rpartition(" ")
        if name and level.isdigit():
            levels[name] = max(levels.get(name, 0), int(level))
    return list(levels.items())


# --- Links ------------------------------------------------------------------


def links_for_plan(plan_ids: list[int] | None = None):
    """Links of live doctrines and fittings, with their names loaded."""
    links = SkillPlanLink.objects.select_related(
        "plan", "doctrine", "fitting"
    ).filter(
        Q(doctrine__isnull=False, doctrine__deleted__isnull=True)
        | Q(fitting__isnull=False, fitting__deleted__isnull=True)
    )
    if plan_ids is not None:
        links = links.filter(plan_id__in=plan_ids)
    return links.order_by("doctrine__name", "fitting__name", "kind")


def live_links_blocking_delete(plan: EveSkillset) -> list[str]:
    """Names of the live doctrines and fittings that link this plan."""
    names = []
    for link in links_for_plan([plan.pk]):
        if link.doctrine_id:
            names.append(f"{link.doctrine.name} ({link.kind})")
        else:
            names.append(f"{link.fitting.name} (fitting)")
    return names


# --- What a pilot's characters lack ------------------------------------------


def _skill_levels(characters: list[EveCharacter]) -> dict[int, dict[str, int]]:
    levels: dict[int, dict[str, int]] = defaultdict(dict)
    for pk, name, level in EveCharacterSkill.objects.filter(
        character_id__in=[c.pk for c in characters]
    ).values_list("character_id", "skill_name", "skill_level"):
        key = name.lower()
        levels[pk][key] = max(levels[pk].get(key, 0), level)
    return levels


def plan_progress(
    plan: EveSkillset, kind: str, characters: list[EveCharacter]
) -> dict:
    """One plan against the viewer's characters: progress and what is left.

    Progress is the share of the plan's skills the character already has at
    the planned level, so it is the same number the missing list explains.
    """
    lines = plan_lines(plan)
    levels = _skill_levels(characters)
    rows = []
    for character in characters:
        have = levels.get(character.pk, {})
        missing = [
            {"name": name, "have": have.get(name.lower(), 0), "need": level}
            for name, level in lines
            if have.get(name.lower(), 0) < level
        ]
        met = len(lines) - len(missing)
        rows.append(
            {
                "character_id": character.character_id,
                "name": character.character_name,
                "progress": (
                    100 if not lines else int(round(100 * met / len(lines)))
                ),
                "ready": not missing,
                "missing": missing,
            }
        )
    return {
        "plan_id": plan.pk,
        "name": plan.name,
        "kind": kind,
        "skill_count": len(lines),
        "total_skill_points": plan.total_skill_points,
        "characters": rows,
    }


def _skill_names(skill_ids: set[int]) -> dict[int, str]:
    return dict(
        CapabilitySkill.objects.filter(skill_id__in=skill_ids).values_list(
            "skill_id", "name"
        )
    )


def _missing(row: CharacterFittingReadiness, names: dict[int, str]) -> list:
    """What stops a character flying the fit: [skill, have, need] rows,
    required first, one row per skill at the highest level needed."""
    need: dict[int, tuple[int, int]] = {}
    for entry in list(row.missing_required) + list(row.missing_core):
        try:
            skill, have, level = int(entry[0]), int(entry[1]), int(entry[2])
        except (TypeError, ValueError, IndexError):
            continue
        if skill not in need or level > need[skill][1]:
            need[skill] = (have, level)
    return [
        {
            "name": names.get(skill, f"Skill {skill}"),
            "have": have,
            "need": level,
        }
        for skill, (have, level) in need.items()
    ]


def fly_status(
    fittings: list[EveFitting], characters: list[EveCharacter]
) -> dict[int, list[dict]]:
    """For each fitting, how each of the characters stands to fly it.

    Read from the capability engine's stored readiness; a character it has
    not rated yet is reported as such rather than as unable.
    """
    rows = {
        (row.character_id, row.fitting_id): row
        for row in CharacterFittingReadiness.objects.filter(
            character__in=characters, fitting__in=fittings
        )
    }
    names = _skill_names(
        {
            int(e[0])
            for row in rows.values()
            for e in list(row.missing_required) + list(row.missing_core)
            if e
        }
    )
    result: dict[int, list[dict]] = {}
    for fitting in fittings:
        entries = []
        for character in characters:
            row = rows.get((character.pk, fitting.pk))
            ready = bool(row and row.doctrine_ready)
            entries.append(
                {
                    "character_id": character.character_id,
                    "name": character.character_name,
                    "rated": row is not None,
                    "ready": ready,
                    "unlocked": bool(row and row.unlocked),
                    "missing": (
                        _missing(row, names) if row and not ready else []
                    ),
                }
            )
        result[fitting.pk] = entries
    return result


def _active_plan_links(**target) -> list[SkillPlanLink]:
    return list(
        SkillPlanLink.objects.filter(plan__is_active=True, **target)
        .select_related("plan")
        .order_by("kind")
    )


def fitting_view(fitting: EveFitting, user) -> dict:
    characters = list(
        EveCharacter.objects.filter(user=user).order_by("character_name")
    )
    link = next(iter(_active_plan_links(fitting=fitting)), None)
    return {
        "fitting_id": fitting.pk,
        "name": fitting.name,
        "ship_id": fitting.ship_id,
        "srp_amount": visible_srp_amounts(user, [fitting.ship_id]).get(
            fitting.ship_id, 0
        ),
        "plan": (
            plan_progress(link.plan, link.kind, characters) if link else None
        ),
        "characters": fly_status([fitting], characters)[fitting.pk],
    }


def doctrine_view(doctrine, user) -> dict:
    characters = list(
        EveCharacter.objects.filter(user=user).order_by("character_name")
    )
    plans = [
        plan_progress(link.plan, link.kind, characters)
        for link in _active_plan_links(doctrine=doctrine)
    ]
    fittings = list(
        EveFitting.objects.filter(
            pk__in=EveDoctrineFitting.objects.filter(doctrine=doctrine).values(
                "fitting_id"
            )
        ).order_by("name")
    )
    fly = fly_status(fittings, characters)
    srp = visible_srp_amounts(user, (f.ship_id for f in fittings))
    return {
        "doctrine_id": doctrine.pk,
        "name": doctrine.name,
        "academy": is_academy(user),
        "plans": plans,
        "fittings": [
            {
                "fitting_id": f.pk,
                "name": f.name,
                "ship_id": f.ship_id,
                "srp_amount": srp.get(f.ship_id, 0),
                "plan": None,
                "characters": fly[f.pk],
            }
            for f in fittings
        ],
    }
