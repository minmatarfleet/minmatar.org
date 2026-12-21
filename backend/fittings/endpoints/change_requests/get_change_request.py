"""GET {kind}/{id} - one change request, with the engine's fit check."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.endpoints.change_requests.schemas import (
    ChangeRequestDetailResponse,
)
from fittings.helpers.change_request_api import (
    REQUEST_MODELS,
    can_edit_doctrines,
    serialize_request,
)
from fittings.helpers.fit_check import check_change_request

PATH = "{str:kind}/{int:request_id}"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: ChangeRequestDetailResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def get_change_request(request, kind: str, request_id: int):
    if kind not in REQUEST_MODELS:
        return 400, {"detail": "Unknown request kind"}
    if not can_edit_doctrines(request.user):
        return 403, {"detail": "You cannot see doctrine change requests"}
    change_request = (
        REQUEST_MODELS[kind]
        .objects.select_related("submitted_by", "reviewed_by")
        .filter(pk=request_id)
        .first()
    )
    if not change_request:
        return 404, {"detail": "Change request not found"}
    return {
        **serialize_request(request.user, kind, change_request),
        "fit_check": check_change_request(kind, change_request),
    }
