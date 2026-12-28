"""Does a fit go together for the viewer (GET /api/fittings/{id}/check)?

With one of their characters' own skills when they are signed in, and with
every skill at V otherwise. The rules are capabilities/engine/pilot_fit.py."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict

from app.cache import cache_get, cache_set
from capabilities.engine.fit import ParsedFit, parse_fit
from capabilities.engine.pilot_fit import check_pilot, compact_versions
from capabilities.engine.sde import CAT_SKILL, SdeData
from capabilities.services import current_sde, skill_maps
from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCharacter
from fittings.eft import parse_eft_items
from fittings.helpers.fit_check import MAX_MODULES
from fittings.helpers.module_substitutions import names_are_variants
from fittings.models import EveFitting

CACHE_SECONDS = 60 * 60
CACHE_VERSION = 2


def _parsed(sde: SdeData, fitting: EveFitting) -> ParsedFit | None:
    """The fit, or None when the engine can't check it (Upwell structures, a
    module newer than the static data)."""
    fit = parse_fit(sde, fitting.eft_format, fitting.minimum_pod)
    fitted = {
        item.name
        for item in parse_eft_items(fitting.eft_format)
        if not item.stacked
    }
    if (
        fit.hull is None
        or not fitted.isdisjoint(fit.unknown)
        or len(fit.modules) > MAX_MODULES
    ):
        return None
    return fit


def _options(
    sde: SdeData, fit: ParsedFit, recorded: dict[int, list[int]]
) -> dict[int, list[int]]:
    """What each module may become: the swaps recorded on the fit, then its
    Compact version."""
    return {
        module: [
            *(s for s in recorded.get(module, ()) if s in sde.types),
            *compact_versions(sde, module, names_are_variants),
        ]
        for module in set(fit.module_ids)
    }


def _recorded_swaps(fitting: EveFitting) -> dict[int, list[int]]:
    out: dict[int, list[int]] = {}
    for module, substitute in fitting.module_substitutions.order_by(
        "pk"
    ).values_list("preferred_module_id", "substitute_module_id"):
        out.setdefault(module, []).append(substitute)
    return out


def eft_with_swaps(eft: str, names: dict[str, str]) -> str:
    """The fit with the fitted modules in ``names`` replaced. Charges,
    ``/offline``, drones and cargo stay as they are."""
    lines = eft.replace("\r\n", "\n").split("\n")
    for at, line in enumerate(lines[1:], start=1):
        # The parser takes the first line for the header.
        parsed = parse_eft_items(f"[Ship]\n{line}")
        if not parsed or parsed[0].stacked or parsed[0].name not in names:
            continue
        old = parsed[0].name
        lines[at] = line.replace(old, names[old], 1)
    return "\n".join(lines)


def viewer_characters(user) -> list[EveCharacter]:
    """The viewer's characters, the main first."""
    if not getattr(user, "is_authenticated", False):
        return []
    main = user_primary_character(user)
    return sorted(
        EveCharacter.objects.filter(user=user),
        key=lambda c: (
            main is None or c.pk != main.pk,
            (c.character_name or "").lower(),
        ),
    )


def _pick(characters, skills, character_id) -> EveCharacter | None:
    """The one asked for, else the first the site has skills for."""
    known = [c for c in characters if skills.get(c.pk)]
    return next(
        (c for c in known if c.character_id == character_id),
        known[0] if known else None,
    )


def viewer_character(user, character_id: int | None) -> EveCharacter | None:
    """The character an opened fit is about, the same one ``fit_check`` uses."""
    characters = viewer_characters(user)
    if not characters:
        return None
    skills = skill_maps([c.pk for c in characters])
    return _pick(characters, skills, character_id)


def fit_check(fitting: EveFitting, user, character_id: int | None) -> dict:
    characters = viewer_characters(user)
    skills = skill_maps([c.pk for c in characters]) if characters else {}
    character = _pick(characters, skills, character_id)
    answer = {
        "checked": False,
        "character_id": character.character_id if character else None,
        "characters": [
            {"character_id": c.character_id, "name": c.character_name}
            for c in characters
            if skills.get(c.pk)
        ],
    }
    sde = current_sde()
    fit = _parsed(sde, fitting) if sde else None
    if fit is None:
        return answer
    levels = (
        skills[character.pk]
        if character
        else {t: 5 for t in sde.types if sde.category(t) == CAT_SKILL}
    )
    return {**answer, "checked": True, **_checked(sde, fitting, fit, levels)}


def _checked(sde, fitting, fit, levels) -> dict:
    recorded = _recorded_swaps(fitting)
    inputs = json.dumps(
        [
            fitting.eft_format,
            fitting.minimum_pod,
            sorted(recorded.items()),
            sorted(levels.items()),
        ]
    )
    digest = hashlib.sha256(inputs.encode()).hexdigest()[:32]
    key = f"fittings:pilot_fit:v{CACHE_VERSION}:{sde.build}:{digest}"
    cached = cache_get(key)
    if cached is not None:
        return cached
    result = check_pilot(sde, fit, levels, _options(sde, fit, recorded))
    names = {sde.name(s.module): sde.name(s.substitute) for s in result.swaps}
    found = {
        **{
            field: value
            for field, value in asdict(result).items()
            if field not in ("missing", "swaps", "days", "module_loads")
        },
        **{
            field: round(getattr(result, field), 2)
            for field in (
                "cpu_used",
                "cpu_output",
                "power_used",
                "power_output",
            )
        },
        "modules": [
            {
                "type_id": type_id,
                "cpu": round(cpu, 2),
                "power": round(power, 2),
            }
            for type_id, (cpu, power) in result.module_loads.items()
        ],
        "training_days": round(result.days, 2),
        "missing_skills": [
            {
                "skill_id": m.skill,
                "name": sde.name(m.skill),
                "have": m.have,
                "need": m.need,
            }
            for m in result.missing
        ],
        "swaps": [
            {
                "type_id": s.module,
                "name": sde.name(s.module),
                "substitute_id": s.substitute,
                "substitute_name": sde.name(s.substitute),
                "count": s.count,
                "cpu": round(s.cpu, 1),
                "power": round(s.power, 1),
            }
            for s in result.swaps
        ],
        "eft_with_swaps": (
            eft_with_swaps(fitting.eft_format, names) if names else None
        ),
    }
    cache_set(key, found, CACHE_SECONDS)
    return found
