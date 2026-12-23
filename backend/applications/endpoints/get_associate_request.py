"""GET "/associates/requests/{request_id}" - one request, for its CEO and the
people who accept corporations."""

from app.errors import ErrorResponse
from applications.associates import can_decide
from applications.endpoints.associate_access import NOT_FOUND
from applications.endpoints.associate_schemas import (
    AssociateRequestResponse,
    request_response,
)
from applications.models import AssociateRequest
from authentication import AuthBearer

PATH = "/associates/requests/{int:request_id}"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": "One request to join Associates",
    "response": {200: AssociateRequestResponse, 404: ErrorResponse},
}


def get_associate_request(request, request_id: int):
    row = (
        AssociateRequest.objects.select_related("ticket")
        .filter(pk=request_id)
        .first()
    )
    if row is None or not (
        row.user_id == request.user.id or can_decide(request.user)
    ):
        return NOT_FOUND
    return 200, request_response(row)
