"""Shared by the group requirements endpoints (#3001)."""

from tribes.endpoints.groups.serializers import (
    REQUIREMENT_PREFETCH,
    serialize_requirements,
)
from tribes.endpoints.requirements.schemas import RequirementIn
from tribes.helpers.permissions import load_managed_group
from tribes.helpers.requirement_edit import (
    ShipInput,
    SkillInput,
    editor_locations,
)
from tribes.models import TribeGroup


def load_group(request, group_id: int):
    """(group, None), or (None, (status, body)) for unknown or refused."""
    return load_managed_group(
        request.user,
        group_id,
        "Only the group's chiefs can change its requirements.",
    )


def inputs(payload: RequirementIn):
    skills = [
        SkillInput(s.skill_type_id, s.minimum_level)
        for s in payload.qualifying_skills
    ]
    ships = [
        ShipInput(s.type_id, tuple(sorted(set(s.location_ids))))
        for s in payload.asset_types
    ]
    return skills, ships


def requirements_payload(group: TribeGroup) -> dict:
    # Loaded here, after any write, so the prefetch is never stale.
    group = TribeGroup.objects.prefetch_related(*REQUIREMENT_PREFETCH).get(
        pk=group.pk
    )
    return {
        "requirements": serialize_requirements(group),
        "locations": [
            {
                "location_id": loc.location_id,
                "name": loc.location_name,
                "active": active,
            }
            for loc, active in editor_locations(group)
        ],
    }
