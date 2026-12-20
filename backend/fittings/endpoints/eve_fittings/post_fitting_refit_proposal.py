"""POST {int:fitting_id}/refit-proposals - propose a refit change."""

from authentication import AuthBearer
from fittings.endpoints.change_requests.schemas import ChangePreviewResponse
from fittings.endpoints.eve_fittings.admin_common import ERRORS, file_proposal
from fittings.endpoints.eve_fittings.admin_schemas import RefitProposalBody
from fittings.helpers.proposals import propose_refit_change

PATH = "{int:fitting_id}/refit-proposals"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: ChangePreviewResponse, **ERRORS},
}


def post_fitting_refit_proposal(
    request, fitting_id: int, payload: RefitProposalBody
):
    """Propose adding, changing or removing a refit."""
    return file_proposal(
        request,
        fitting_id,
        lambda f: propose_refit_change(request.user, f, payload),
    )
