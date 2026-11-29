"""GET /primary - get primary character. One file, one endpoint."""

from authentication import AuthBearer
from eveonline.endpoints.characters.schemas import PrimaryCharacterResponse
from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveAlliance

PATH = "primary"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Get primary character",
    "auth": AuthBearer(),
    "response": {200: PrimaryCharacterResponse, 404: dict},
}


def get_primary_character(request):
    char = user_primary_character(request.user)
    if char is None:
        return 404, {"detail": "Primary character not found."}
    alliance = (
        EveAlliance.objects.filter(alliance_id=char.alliance_id).first()
        if char.alliance_id
        else None
    )
    return {
        "character_id": char.character_id,
        "character_name": char.character_name,
        "alliance_id": char.alliance_id,
        "alliance_name": alliance.name if alliance else None,
    }
