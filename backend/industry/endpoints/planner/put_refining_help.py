"""PUT /refiners/{character_id} - offer a character to refine for others."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.models import EveCharacter
from groups.helpers.feature_access import community_denied
from industry.endpoints.planner.schemas import (
    RefiningHelpRequestSchema,
    RefiningHelpSchema,
)
from industry.helpers.refiners import set_helping

PATH = "refiners/{int:character_id}"
METHOD = "put"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": (
        "Show one of the caller's characters, with its refining yield, to "
        "members who need ore refined, or stop showing it"
    ),
    "response": {
        200: RefiningHelpSchema,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def put_refining_help(
    request, character_id: int, payload: RefiningHelpRequestSchema
):
    # Switching it off always works, so nobody is stuck on the list.
    if payload.helps_others:
        denied = community_denied(request.user)
        if denied is not None:
            return denied
    character = EveCharacter.objects.filter(
        character_id=character_id, user=request.user
    ).first()
    if character is None:
        return 404, ErrorResponse(detail="That isn't one of your characters")
    set_helping(request.user, character, payload.helps_others)
    return 200, {
        "character_id": character_id,
        "helps_others": payload.helps_others,
    }
