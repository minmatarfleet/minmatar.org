"""POST {int:fitting_id}/substitution-proposals - propose a module substitution change."""

from authentication import AuthBearer
from fittings.endpoints.change_requests.schemas import ChangePreviewResponse
from fittings.endpoints.eve_fittings.admin_common import ERRORS, file_proposal
from fittings.endpoints.eve_fittings.admin_schemas import (
    SubstitutionProposalBody,
)
from fittings.helpers.proposals import propose_substitution_change

PATH = "{int:fitting_id}/substitution-proposals"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: ChangePreviewResponse, **ERRORS},
}


def post_fitting_substitution_proposal(
    request, fitting_id: int, payload: SubstitutionProposalBody
):
    """Propose adding or removing a module substitution."""
    return file_proposal(
        request,
        fitting_id,
        lambda f: propose_substitution_change(request.user, f, payload),
    )
