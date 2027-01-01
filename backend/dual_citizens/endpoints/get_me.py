"""GET "/me" - whether the caller's account asks for a character."""

from authentication import AuthBearer
from dual_citizens.endpoints.schemas import MyDualCitizenResponse
from dual_citizens.helpers import active_flag, suggested_character
from dual_citizens.leaders import character_view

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
        linked=character_view(linked),
        suggested=(
            None if linked else character_view(suggested_character(user))
        ),
        answered=flag.answered_at is not None,
    )
