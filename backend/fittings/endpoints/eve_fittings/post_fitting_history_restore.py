"""POST {int:fitting_id}/history/{int:history_id}/restore - restore an earlier fitting version."""

from authentication import AuthBearer
from fittings.endpoints.change_requests.schemas import (
    ChangePreviewResponse,
    RestoreBody,
)
from fittings.endpoints.eve_fittings.admin_common import (
    ERRORS,
    NOT_FOUND,
    NOT_PROPOSER,
)
from fittings.helpers.admin_access import can_admin_fittings
from fittings.helpers.change_request_api import (
    can_edit_doctrines,
    serialize_request,
)
from fittings.helpers.fitting_specs import SpecError
from fittings.helpers.history import restore_fitting, revision_of
from fittings.helpers.proposals import ProposalConflict
from fittings.models import EveFitting
from fittings.revisions import FITTING

PATH = "{int:fitting_id}/history/{int:history_id}/restore"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: ChangePreviewResponse, **ERRORS},
}


def post_fitting_history_restore(
    request, fitting_id: int, history_id: int, payload: RestoreBody
):
    """Restore an earlier version as a new change (directly for admins)."""
    admin = can_admin_fittings(request.user)
    if not (admin or can_edit_doctrines(request.user)):
        return 403, NOT_PROPOSER
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, NOT_FOUND
    row = revision_of(FITTING, fitting_id, history_id)
    if row is None:
        return 404, {"detail": "Version not found"}
    try:
        diffs, applied, change_request = restore_fitting(
            request.user, fitting, row, admin=admin, note=payload.note
        )
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    except PermissionError as exc:
        return 403, {"detail": str(exc)}
    except ProposalConflict as exc:
        return 409, {"detail": str(exc)}
    response = {"diffs": diffs, "applied": applied}
    if change_request is not None:
        response["request"] = serialize_request(
            request.user, "fitting", change_request
        )
    return response
