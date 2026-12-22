"""GET /roles - the caller's characters and the roles each one has."""

from typing import List

from authentication import AuthBearer
from eveonline.endpoints.characters.schemas import CharacterRolesResponse
from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCharacter

PATH = "roles"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "The caller's characters, main first, with each one's roles",
    "auth": AuthBearer(),
    "response": {200: List[CharacterRolesResponse]},
}


def get_roles(request):
    primary = user_primary_character(request.user)
    characters = EveCharacter.objects.filter(
        user=request.user
    ).prefetch_related("evecharactertag_set")
    rows = [
        CharacterRolesResponse(
            character_id=character.character_id,
            character_name=character.character_name,
            is_primary=character == primary,
            role_ids=sorted(
                tag.tag_id for tag in character.evecharactertag_set.all()
            ),
            filled_from_skills=(
                character.roles_set_by == EveCharacter.RolesSetBy.SKILLS
            ),
        )
        for character in characters
    ]
    return sorted(
        rows, key=lambda row: (not row.is_primary, row.character_name.lower())
    )
