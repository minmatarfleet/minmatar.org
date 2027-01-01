"""GET "/me" - whether the caller's account asks for a character."""

from authentication import AuthBearer
from dual_citizens.endpoints.schemas import (
    DualCitizenCharacter,
    MyDualCitizenResponse,
)
from dual_citizens.helpers import active_flag, suggested_character
from eveonline.models import EveCharacter

PATH = "/me"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: MyDualCitizenResponse},
    "auth": AuthBearer(),
    "summary": "Your dual citizen flag, and the character you linked",
}


def get_me(request):
    return my_dual_citizen(request.user)


def my_dual_citizen(user) -> MyDualCitizenResponse:
    flag = active_flag(user)
    if flag is None:
        return MyDualCitizenResponse(flagged=False)
    linked = flag.linked_character
    return MyDualCitizenResponse(
        flagged=True,
        linked=_character(linked),
        suggested=None if linked else _character(suggested_character(user)),
        answered=flag.answered_at is not None,
    )


def _character(character: EveCharacter | None) -> DualCitizenCharacter | None:
    if character is None:
        return None
    return DualCitizenCharacter(
        character_id=character.character_id,
        character_name=character.character_name,
        corporation_id=character.corporation_id,
        alliance_id=character.alliance_id,
    )
