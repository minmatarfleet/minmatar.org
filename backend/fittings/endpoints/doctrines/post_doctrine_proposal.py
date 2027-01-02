"""POST proposals - propose a new doctrine."""

from authentication import AuthBearer
from fittings.endpoints.change_requests.schemas import ChangePreviewResponse
from fittings.endpoints.doctrines.admin_common import ERRORS, run_proposal
from fittings.endpoints.doctrines.admin_schemas import DoctrineProposalBody
from fittings.helpers.change_request_api import serialize_request
from fittings.helpers.proposals import propose_new_doctrine

PATH = "proposals"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: ChangePreviewResponse, **ERRORS},
}


def post_doctrine_proposal(request, payload: DoctrineProposalBody):
    """Propose a NEW doctrine. Approval makes it live."""
    return doctrine_proposal(request, payload)


def doctrine_proposal(
    request, payload: DoctrineProposalBody, *, location_ids=()
):
    """The answer to a new doctrine, flown from ``location_ids``."""

    def action():
        _, change_request = propose_new_doctrine(
            request.user, payload, location_ids
        )
        if change_request is None:
            return {"diffs": []}
        data = serialize_request(request.user, "doctrine", change_request)
        return {"diffs": data["diffs"], "request": data}

    return run_proposal(request, action)
