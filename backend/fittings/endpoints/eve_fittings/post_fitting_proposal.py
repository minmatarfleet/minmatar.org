"""POST proposals - propose a new fitting."""

from authentication import AuthBearer
from fittings.endpoints.change_requests.schemas import ChangePreviewResponse
from fittings.endpoints.eve_fittings.admin_common import ERRORS, NOT_PROPOSER
from fittings.endpoints.eve_fittings.admin_schemas import FittingProposalBody
from fittings.helpers.change_request_api import (
    can_edit_doctrines,
    fitting_create_diffs,
    serialize_request,
)
from fittings.helpers.fitting_specs import SpecError
from fittings.helpers.proposals import ProposalConflict, propose_new_fitting

PATH = "proposals"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: ChangePreviewResponse, **ERRORS},
}


def post_fitting_proposal(request, payload: FittingProposalBody):
    """Propose a NEW fitting. Approval makes it live."""
    if not can_edit_doctrines(request.user):
        return 403, NOT_PROPOSER
    try:
        proposed, change_request = propose_new_fitting(request.user, payload)
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    except PermissionError as exc:
        return 403, {"detail": str(exc)}
    except ProposalConflict as exc:
        return 409, {"detail": str(exc)}
    if change_request is None:
        return {"diffs": fitting_create_diffs(proposed)}
    return {
        "diffs": [],
        "request": serialize_request(request.user, "fitting", change_request),
    }
