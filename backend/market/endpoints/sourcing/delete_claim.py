"""DELETE /market/sourcing/claims/{claim_id} - give items back."""

from market.endpoints.sourcing.common import AUTH, RESPONSES, refused
from market.sourcing import service
from market.sourcing.state import SourcingState, state

PATH = "/sourcing/claims/{int:claim_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Give a claimed item back",
    "description": "What is already on a contract stays the pilot's.",
    "auth": AUTH,
    "response": {200: SourcingState, **RESPONSES},
}


def delete_claim(request, claim_id: int):
    try:
        service.give_back(request.user, claim_id)
    except service.SourcingError as exc:
        return refused(exc)
    return 200, state(request.user)
