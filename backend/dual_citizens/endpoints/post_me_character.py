"""POST "/me/character" - link a character that is already on the account."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from dual_citizens.endpoints.get_me import my_dual_citizen
from dual_citizens.endpoints.schemas import (
    LinkDualCitizenRequest,
    MyDualCitizenResponse,
)
from dual_citizens.helpers import DualCitizenError, link_character
from eveonline.models import EveCharacter

PATH = "/me/character"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: MyDualCitizenResponse,
        400: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Link a character on your account as your dual citizen one",
}


def post_me_character(request, payload: LinkDualCitizenRequest):
    character = EveCharacter.objects.filter(
        character_id=payload.character_id, user=request.user
    ).first()
    if character is None:
        return 404, ErrorResponse(
            detail="That character isn't on your account."
        )
    try:
        link_character(request.user, character)
    except DualCitizenError as error:
        return 400, ErrorResponse(detail=error.detail)
    return 200, my_dual_citizen(request.user)
