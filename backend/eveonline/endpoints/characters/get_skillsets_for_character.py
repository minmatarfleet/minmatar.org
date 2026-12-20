"""GET /{character_id}/skillsets - get skillsets for character by ID."""

import json
from typing import List

from authentication import AuthBearer
from groups.helpers.feature_access import can_use_feature
from eveonline.endpoints.characters.schemas import CharacterSkillsetResponse
from eveonline.models import EveCharacter, EveCharacterSkillset

PATH = "{int:character_id}/skillsets"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Get skillsets for character by ID",
    "auth": AuthBearer(),
    "response": {200: List[CharacterSkillsetResponse], 403: dict, 404: dict},
}


def get_skillsets_for_character_by_id(request, character_id: int):
    if not EveCharacter.objects.filter(character_id=character_id).exists():
        return 404, {"detail": "Character not found."}
    character = EveCharacter.objects.get(character_id=character_id)
    if not (
        can_use_feature(request.user, "characters.view_staff")
        or (character.token and character.token.user == request.user)
    ):
        return 403, {
            "detail": "You do not have permission to view this character."
        }
    # Retired plans are hidden from pilots.
    skillsets = EveCharacterSkillset.objects.filter(
        character=character, eve_skillset__is_active=True
    ).select_related("eve_skillset")
    return [
        {
            "name": s.eve_skillset.name,
            "progress": s.progress,
            "missing_skills": json.loads(s.missing_skills),
        }
        for s in skillsets
    ]
