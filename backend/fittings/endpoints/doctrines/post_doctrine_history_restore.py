"""POST {int:doctrine_id}/history/{int:history_id}/restore - restore an earlier doctrine version."""

from authentication import AuthBearer
from fittings.endpoints.change_requests.schemas import (
    ChangePreviewResponse,
    RestoreBody,
)
from fittings.endpoints.doctrines.admin_common import (
    ERRORS,
    NOT_FOUND,
    NOT_PROPOSER,
    run_proposal,
)
from fittings.helpers.admin_access import can_admin_fittings
from fittings.helpers.change_request_api import (
    can_edit_doctrines,
    serialize_request,
)
from fittings.helpers.history import restore_doctrine, revision_of
from fittings.models import EveDoctrine
from fittings.revisions import DOCTRINE

PATH = "{int:doctrine_id}/history/{int:history_id}/restore"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: ChangePreviewResponse, **ERRORS},
}


def post_doctrine_history_restore(
    request, doctrine_id: int, history_id: int, payload: RestoreBody
):
    """Restore an earlier version as a new change (directly for admins)."""
    admin = can_admin_fittings(request.user)
    if not (admin or can_edit_doctrines(request.user)):
        return 403, NOT_PROPOSER
    doctrine = EveDoctrine.objects.filter(pk=doctrine_id).first()
    if doctrine is None:
        return 404, NOT_FOUND
    row = revision_of(DOCTRINE, doctrine_id, history_id)
    if row is None:
        return 404, {"detail": "Version not found"}

    def action():
        diffs, applied, change_request = restore_doctrine(
            request.user, doctrine, row, admin=admin, note=payload.note
        )
        response = {"diffs": diffs, "applied": applied}
        if change_request is not None:
            response["request"] = serialize_request(
                request.user, "doctrine", change_request
            )
        return response

    return run_proposal(request, action, checked=True)
