"""POST {int:fitting_id}/retire-proposals - propose retiring a fitting."""

from authentication import AuthBearer
from fittings.endpoints.change_requests.schemas import ChangePreviewResponse
from fittings.endpoints.eve_fittings.admin_common import ERRORS, file_proposal
from fittings.endpoints.eve_fittings.admin_schemas import RetireProposalBody
from fittings.helpers.proposals import propose_fitting_retirement

PATH = "{int:fitting_id}/retire-proposals"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: ChangePreviewResponse, **ERRORS},
}


def post_fitting_retire_proposal(
    request, fitting_id: int, payload: RetireProposalBody
):
    """Propose retiring a fitting."""
    return file_proposal(
        request,
        fitting_id,
        lambda f: propose_fitting_retirement(request.user, f, payload.note),
    )
