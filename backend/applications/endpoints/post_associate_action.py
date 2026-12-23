"""POST "/associates/requests/{request_id}/action" - the CEO fixed or
withdraws it; staff accepted it in EVE or send it back."""

from typing import Optional

from ninja import Schema

from app.errors import ErrorResponse
from applications.endpoints.associate_access import (
    AssociateAction,
    run_action,
)
from applications.endpoints.associate_schemas import (
    AssociateRequestResponse,
    FixReason,
)
from authentication import AuthBearer

PATH = "/associates/requests/{int:request_id}/action"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": "One step on a request to join Associates",
    "response": {
        200: AssociateRequestResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
}


class AssociateActionRequest(Schema):
    action: AssociateAction
    # For "send_back": what the CEO needs to fix, in words for "other".
    reason: Optional[FixReason] = None
    note: str = ""


def post_associate_action(
    request, request_id: int, payload: AssociateActionRequest
):
    return run_action(
        request.user,
        request_id,
        payload.action,
        payload.reason or "",
        payload.note,
    )
