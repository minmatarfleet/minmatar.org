"""Shared by the group requirements endpoints (#3001)."""

from tribes.endpoints.groups.serializers import serialize_requirements
from tribes.endpoints.requirements.schemas import RequirementIn
from tribes.helpers import user_can_manage_group
from tribes.helpers.requirement_edit import (
    ShipInput,
    SkillInput,
    staging_locations,
)
from tribes.models import TribeGroup


def load_group(request, group_id: int):
    """(group, None), or (None, (status, body)) for unknown or refused."""
    group = TribeGroup.objects.filter(pk=group_id).first()
    if group is None:
        return None, (404, {"detail": "Group not found."})
    if not user_can_manage_group(request.user, group):
        return None, (
            403,
            {"detail": "Only the group's chiefs can change its requirements."},
        )
    return group, None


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
    return {
        "requirements": serialize_requirements(group),
        "locations": [
            {"location_id": loc.location_id, "name": loc.location_name}
            for loc in staging_locations()
        ],
    }
