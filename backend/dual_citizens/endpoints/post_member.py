"""POST "/corporations/{corporation_id}/members/{character_id}" - flag a member."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from dual_citizens.helpers import DualCitizenError
from dual_citizens.leaders import (
    DualCitizenState,
    FlagDualCitizenRequest,
    find_member,
    flag_with_reason,
    state,
)

PATH = "/corporations/{int:corporation_id}/members/{int:character_id}"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: DualCitizenState,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Flag a member as a dual citizen (leadership and recruiters)",
}


def post_member(
    request,
    corporation_id: int,
    character_id: int,
    payload: FlagDualCitizenRequest,
):
    member = find_member(request.user, corporation_id, character_id)
    if isinstance(member, tuple):
        return member[0], ErrorResponse(detail=member[1])
    try:
        flag_with_reason(
            request.user, member.pilot, payload.reason, link_known=True
        )
    except DualCitizenError as error:
        return 400, ErrorResponse(detail=error.detail)
    return 200, state(
        request.user, member.pilot, reveal_characters=member.reveal_characters
    )
