"""GET mine - the signed-in pilot's own proposals, every status."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.endpoints.change_requests.schemas import ChangeRequestResponse
from fittings.helpers.change_request_api import can_edit_doctrines
from fittings.helpers.proposals import mine

PATH = "mine"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: List[ChangeRequestResponse], 403: ErrorResponse},
}


def get_my_proposals(request):
    if not can_edit_doctrines(request.user):
        return 403, {"detail": "You cannot propose doctrine changes"}
    return mine(request.user)
