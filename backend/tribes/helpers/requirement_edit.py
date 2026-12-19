"""Add, change and remove a tribe group's qualification requirements from
the site (#3001).

A requirement is met when the character has ALL its skills at their level
AND (if any ships are listed) owns ANY of its ships, optionally at one of
its staging locations. A group's requirements are OR'd. See
``tribes.models.TribeGroupRequirement``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx
from aiopenapi3.errors import HTTPError as OpenAPIHTTPError
from django.db import transaction
from django.db.models import Q
from esi.exceptions import ESIBucketLimitException, ESIErrorLimitException

from eveonline.helpers.universe import ensure_eve_types
from eveonline.models import EveLocation
from tribes.models import (
    TribeGroup,
    TribeGroupRequirement,
    TribeGroupRequirementAssetType,
    TribeGroupRequirementSkill,
)
from tribes.helpers.config import refuse_locked
from tribes.helpers.config_log import log_change
from tribes.helpers.structure import StructureError

logger = logging.getLogger(__name__)

SKILL_CATEGORY_ID = 16
SHIP_CATEGORY_ID = 6
MAX_SKILLS = 20
MAX_SHIPS = 50
MAX_REQUIREMENTS = 20
ESI_FAILED = (
    "ESI didn't answer while checking the skills and ships, so nothing was "
    "saved. Try again in a minute."
)
# What a failed ESI call raises. Anything else is a bug and stays one.
ESI_ERRORS = (
    OpenAPIHTTPError,
    httpx.HTTPError,
    ESIBucketLimitException,
    ESIErrorLimitException,
    OSError,
)


@dataclass(frozen=True)
class SkillInput:
    skill_type_id: int
    minimum_level: int


@dataclass(frozen=True)
class ShipInput:
    type_id: int
    location_ids: tuple[int, ...] = ()


def staging_locations():
    """The locations a ship requirement can name."""
    return EveLocation.objects.filter(staging_active=True).order_by(
        "location_name"
    )


def editor_locations(group: TribeGroup):
    """The active stagings, plus the inactive ones the group's requirements
    still name, so the editor shows them by name and a chief can untick
    them. ``(EveLocation, active)`` pairs, active first."""
    rows = (
        EveLocation.objects.filter(
            Q(staging_active=True)
            | Q(tribegrouprequirementassettype__requirement__tribe_group=group)
        )
        .distinct()
        .order_by("-staging_active", "location_name")
    )
    return [(loc, loc.staging_active) for loc in rows]


def _category_id(eve_type) -> int | None:
    group = getattr(eve_type, "eve_group", None)
    return getattr(group, "eve_category_id", None) if group else None


def _stored(requirement: TribeGroupRequirement | None):
    """What the requirement already holds: its asset type ids, and each
    one's location ids."""
    if requirement is None:
        return {}
    return {
        row.eve_type_id: {loc.location_id for loc in row.locations.all()}
        for row in requirement.asset_types.prefetch_related("locations")
        if row.eve_type_id
    }


def _clean(skills: list[SkillInput], ships: list[ShipInput], stored=None):
    """``stored``: the requirement's current asset types and locations
    (``_stored``), which stay valid on a save even when they are not a ship
    or no longer an active staging (older rows from the admin)."""
    stored = stored or {}
    if not skills and not ships:
        raise StructureError("Add at least one skill or ship.")
    if len(skills) > MAX_SKILLS or len(ships) > MAX_SHIPS:
        raise StructureError(
            f"At most {MAX_SKILLS} skills and {MAX_SHIPS} ships."
        )
    skill_ids = [s.skill_type_id for s in skills]
    ship_ids = [s.type_id for s in ships]
    if len(set(skill_ids)) != len(skill_ids) or len(set(ship_ids)) != len(
        ship_ids
    ):
        raise StructureError("Each skill and ship can be listed once.")
    for skill in skills:
        if not 1 <= skill.minimum_level <= 5:
            raise StructureError("A skill level is 1 to 5.")
    try:
        # Up to MAX_SKILLS + MAX_SHIPS types; only ones not stored yet go to
        # ESI. Raise, so an outage isn't reported as "isn't a ship".
        types = ensure_eve_types(skill_ids + ship_ids, raise_on_error=True)
    except ESI_ERRORS as exc:
        logger.warning("ESI failed checking requirement types", exc_info=True)
        raise StructureError(ESI_FAILED, status_code=502) from exc
    for type_id, category, kind in [
        *((i, SKILL_CATEGORY_ID, "skill") for i in skill_ids),
        *((i, SHIP_CATEGORY_ID, "ship") for i in ship_ids if i not in stored),
    ]:
        eve_type = types.get(type_id)
        if eve_type is None or _category_id(eve_type) != category:
            raise StructureError(f"{type_id} isn't a {kind}.")
    location_ids = {
        lid
        for ship in ships
        for lid in ship.location_ids
        if lid not in stored.get(ship.type_id, set())
    }
    known = set(
        staging_locations()
        .filter(location_id__in=location_ids)
        .values_list("location_id", flat=True)
    )
    if location_ids - known:
        raise StructureError("Pick staging locations only.")


def _write(requirement, skills, ships) -> None:
    requirement.qualifying_skills.all().delete()
    requirement.asset_types.all().delete()
    TribeGroupRequirementSkill.objects.bulk_create(
        TribeGroupRequirementSkill(
            requirement=requirement,
            eve_type_id=s.skill_type_id,
            minimum_level=s.minimum_level,
        )
        for s in skills
    )
    for ship in ships:
        row = TribeGroupRequirementAssetType.objects.create(
            requirement=requirement, eve_type_id=ship.type_id
        )
        if ship.location_ids:
            row.locations.set(ship.location_ids)


ROMAN = ("", "I", "II", "III", "IV", "V")


def describe(requirement: TribeGroupRequirement) -> str:
    """What a requirement holds, for the audit log: "Skill V, Other IV;
    Ship A, Ship B @ Staging" ("nothing" when empty)."""
    skills = [
        f"{row.eve_type.name if row.eve_type else row.eve_type_id} "
        f"{ROMAN[row.minimum_level] if 0 < row.minimum_level < len(ROMAN) else row.minimum_level}"
        for row in requirement.qualifying_skills.select_related(
            "eve_type"
        ).order_by("eve_type_id")
    ]
    ships = []
    for row in (
        requirement.asset_types.select_related("eve_type")
        .prefetch_related("locations")
        .order_by("eve_type_id")
    ):
        name = row.eve_type.name if row.eve_type else str(row.eve_type_id)
        where = sorted(loc.location_name for loc in row.locations.all())
        ships.append(name + " @ " + ", ".join(where) if where else name)
    parts = [", ".join(part) for part in (skills, ships) if part]
    return "; ".join(parts) or "nothing"


def _audit(by, requirement: TribeGroupRequirement, change: str) -> None:
    group = requirement.tribe_group
    log_change(
        by,
        "requirement",
        f"Requirement {requirement.pk} of {group.tribe.name} / {group.name}: "
        f"{change}",
        group=group,
    )


def add_requirement(
    group: TribeGroup, skills: list[SkillInput], ships: list[ShipInput], by
) -> TribeGroupRequirement:
    _clean(skills, ships)
    with transaction.atomic():
        if group.requirements.count() >= MAX_REQUIREMENTS:
            raise StructureError(
                f"A group has at most {MAX_REQUIREMENTS} requirements."
            )
        requirement = TribeGroupRequirement.objects.create(tribe_group=group)
        _write(requirement, skills, ships)
        _audit(by, requirement, f"added {describe(requirement)}")
    return requirement


def replace_requirement(
    requirement: TribeGroupRequirement,
    skills: list[SkillInput],
    ships: list[ShipInput],
    by,
) -> None:
    refuse_locked(by, requirement, "requirement")
    stored = _stored(requirement)
    _clean(skills, ships, stored)
    with transaction.atomic():
        before = describe(requirement)
        _write(requirement, skills, ships)
        _audit(by, requirement, f"{before} -> {describe(requirement)}")


def remove_requirement(requirement: TribeGroupRequirement, by) -> None:
    refuse_locked(by, requirement, "requirement")
    with transaction.atomic():
        _audit(by, requirement, f"removed {describe(requirement)}")
        requirement.delete()
