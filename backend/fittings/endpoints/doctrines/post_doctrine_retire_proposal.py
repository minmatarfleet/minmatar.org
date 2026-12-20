"""POST {int:doctrine_id}/retire-proposals - propose retiring a doctrine."""

from authentication import AuthBearer
from fittings.endpoints.change_requests.schemas import ChangePreviewResponse
from fittings.endpoints.doctrines.admin_common import (
    ERRORS,
    NOT_FOUND,
    run_proposal,
)
from fittings.endpoints.eve_fittings.admin_schemas import RetireProposalBody
from fittings.helpers.change_request_api import serialize_request
from fittings.helpers.proposals import propose_doctrine_retirement
from fittings.models import EveDoctrine

PATH = "{int:doctrine_id}/retire-proposals"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: ChangePreviewResponse, **ERRORS},
}


def post_doctrine_retire_proposal(
    request, doctrine_id: int, payload: RetireProposalBody
):
    """Propose retiring a doctrine."""

    def action():
        doctrine = EveDoctrine.objects.filter(pk=doctrine_id).first()
        if doctrine is None:
            return 404, NOT_FOUND
        change_request = propose_doctrine_retirement(
            request.user, doctrine, payload.note
        )
        data = serialize_request(request.user, "doctrine", change_request)
        return {"diffs": data["diffs"], "request": data}

    return run_proposal(request, action)
