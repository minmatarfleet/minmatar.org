"""POST {kind}/{id}/withdraw - the proposer withdraws a pending proposal."""

from django.core.exceptions import ValidationError

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.endpoints.change_requests.schemas import ChangeRequestResponse
from fittings.helpers.change_request_api import (
    REQUEST_MODELS,
    can_edit_doctrines,
    serialize_request,
)
from fittings.helpers.proposals import withdraw

PATH = "{str:kind}/{int:request_id}/withdraw"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: ChangeRequestResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
}


def post_withdraw_proposal(request, kind: str, request_id: int):
    """Owner only: reviewers reject, they do not withdraw for the owner."""
    if kind not in REQUEST_MODELS:
        return 400, {"detail": "Unknown request kind"}
    if not can_edit_doctrines(request.user):
        return 403, {"detail": "You cannot propose doctrine changes"}
    try:
        change_request = withdraw(request.user, kind, request_id)
    except PermissionError as exc:
        return 403, {"detail": str(exc)}
    except (ValueError, ValidationError) as exc:
        return 409, {"detail": str(exc)}
    if change_request is None:
        return 404, {"detail": "Proposal not found"}
    return serialize_request(request.user, kind, change_request)
