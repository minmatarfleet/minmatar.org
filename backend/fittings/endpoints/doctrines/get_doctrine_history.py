"""GET {int:doctrine_id}/history - a doctrine's version history."""

from typing import List

from authentication import AuthBearer
from fittings.endpoints.change_requests.schemas import HistoryVersionResponse
from fittings.endpoints.doctrines.admin_common import (
    ERRORS,
    NOT_FOUND,
    NOT_PROPOSER,
    doctrine_row,
)
from fittings.helpers.admin_access import can_admin_fittings
from fittings.helpers.change_request_api import can_edit_doctrines
from fittings.helpers.history import doctrine_history

PATH = "{int:doctrine_id}/history"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: List[HistoryVersionResponse], **ERRORS},
}


def get_doctrine_history(request, doctrine_id: int):
    if not (
        can_edit_doctrines(request.user) or can_admin_fittings(request.user)
    ):
        return 403, NOT_PROPOSER
    doctrine = doctrine_row(doctrine_id)
    if doctrine is None:
        return 404, NOT_FOUND
    return doctrine_history(doctrine)
