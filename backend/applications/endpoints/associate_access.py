"""Who may do what on an Associates request, for the site and the bot."""

from typing import Literal

from applications.associates import RequestError, act, can_decide
from applications.endpoints.associate_schemas import request_response
from applications.models import AssociateRequest
from app.errors import ErrorResponse

CEO_ACTIONS = ("fixed", "withdraw")
AssociateAction = Literal["fixed", "withdraw", "accept", "send_back"]

NOT_FOUND = 404, ErrorResponse(detail="Request not found.")
ESI_DOWN = 503, ErrorResponse(detail="EVE isn't answering. Try again.")


def run_action(
    user, request_id: int, action: str, reason: str = "", note: str = ""
):
    """The endpoint's answer to one action by ``user``."""
    row = AssociateRequest.objects.filter(pk=request_id).first()
    if row is None:
        return NOT_FOUND
    if action in CEO_ACTIONS:
        if row.user_id != user.id:
            return NOT_FOUND
    elif not can_decide(user):
        return 403, ErrorResponse(
            detail="Only the people this ticket mentions can do that."
        )
    try:
        row = act(row.pk, action, user, reason=reason, note=note)
    except RequestError as error:
        return 409, ErrorResponse(detail=str(error))
    return 200, request_response(row)
