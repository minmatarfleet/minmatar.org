"""Add, change and remove a tribe group's qualification requirements from
the site (#3001).

A requirement is met when the character has ALL its skills at their level
AND (if any ships are listed) owns ANY of its ships, optionally at one of
its staging locations. A group's requirements are OR'd. See
``tribes.models.TribeGroupRequirement``.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db import transaction

from audit.helpers import record_audit
from eveonline.helpers.universe import ensure_eve_types
from eveonline.models import EveLocation
from tribes.models import (
    TribeGroup,
    TribeGroupRequirement,
    TribeGroupRequirementAssetType,
    TribeGroupRequirementSkill,
)
from tribes.helpers.structure import StructureError

SKILL_CATEGORY_ID = 16
SHIP_CATEGORY_ID = 6
MAX_SKILLS = 20
MAX_SHIPS = 50
MAX_REQUIREMENTS = 20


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


def _keep_inactive_locations(
    ships: list[ShipInput], stored
) -> list[ShipInput]:
    """A ship keeps the stored staging locations that are no longer active:
    the editor has no checkbox for them, so saving would turn the ship into
    "anywhere"."""
    if not stored:
        return ships
    active = set(staging_locations().values_list("location_id", flat=True))
    kept = []
    for ship in ships:
        inactive = sorted(stored.get(ship.type_id, set()) - active)
        location_ids = tuple(dict.fromkeys([*ship.location_ids, *inactive]))
        kept.append(ShipInput(type_id=ship.type_id, location_ids=location_ids))
    return kept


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
    types = ensure_eve_types(skill_ids + ship_ids)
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


def _audit(by, requirement: TribeGroupRequirement, verb: str) -> None:
    group = requirement.tribe_group
    record_audit(
        by,
        f"{verb} requirement {requirement.pk} of {group.tribe.name} / {group.name}",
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
        _audit(by, requirement, "Added")
    return requirement


def replace_requirement(
    requirement: TribeGroupRequirement,
    skills: list[SkillInput],
    ships: list[ShipInput],
    by,
) -> None:
    stored = _stored(requirement)
    ships = _keep_inactive_locations(ships, stored)
    _clean(skills, ships, stored)
    with transaction.atomic():
        _write(requirement, skills, ships)
        _audit(by, requirement, "Changed")


def remove_requirement(requirement: TribeGroupRequirement, by) -> None:
    with transaction.atomic():
        _audit(by, requirement, "Removed")
        requirement.delete()
