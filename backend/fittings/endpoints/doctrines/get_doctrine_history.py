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
from fittings.helpers.history import change_history, has_history
from fittings.revisions import DOCTRINE

PATH = "{int:doctrine_id}/history"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: List[HistoryVersionResponse], **ERRORS},
}


def get_doctrine_history(request, doctrine_id: int, before: int | None = None):
    """Newest first, a page at a time; ``before`` is a version number."""
    if not (
        can_edit_doctrines(request.user) or can_admin_fittings(request.user)
    ):
        return 403, NOT_PROPOSER
    # The history outlives a row that was deleted for good.
    if doctrine_row(doctrine_id) is None and not has_history(
        DOCTRINE, doctrine_id
    ):
        return 404, NOT_FOUND
    return change_history(DOCTRINE, doctrine_id, before)
