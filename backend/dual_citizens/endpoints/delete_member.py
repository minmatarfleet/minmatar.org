"""DELETE "/corporations/{corporation_id}/members/{character_id}" - not a dual citizen."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from dual_citizens.helpers import DualCitizenError
from dual_citizens.leaders import (
    DualCitizenState,
    find_member,
    remove_flag,
    state,
)

PATH = "/corporations/{int:corporation_id}/members/{int:character_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "response": {
        200: DualCitizenState,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Remove a member's dual citizen flag (leadership and recruiters)",
}


def delete_member(request, corporation_id: int, character_id: int):
    member = find_member(request.user, corporation_id, character_id)
    if isinstance(member, tuple):
        return member[0], ErrorResponse(detail=member[1])
    try:
        remove_flag(request.user, member.pilot)
    except DualCitizenError as error:
        return 400, ErrorResponse(detail=error.detail)
    return 200, state(
        request.user, member.pilot, reveal_characters=member.reveal_characters
    )
