"""POST /market/sourcing/items/{item_id}/claims - claim part of an item."""

from pydantic import BaseModel, Field

from market.endpoints.sourcing.common import AUTH, RESPONSES, refused
from market.sourcing import service
from market.sourcing.state import SourcingState, state

PATH = "/sourcing/items/{int:item_id}/claims"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Claim items to source",
    "description": (
        "``price`` is what the pilot saw for one. If we pay less by now the "
        "claim is refused with the new price."
    ),
    "auth": AUTH,
    "response": {200: SourcingState, **RESPONSES},
}


class ClaimSourcing(BaseModel):
    quantity: int = Field(ge=1, le=service.MAX_QUANTITY)
    price: int


def post_claim(request, item_id: int, payload: ClaimSourcing):
    try:
        service.claim(request.user, item_id, payload.quantity, payload.price)
    except service.SourcingError as exc:
        return refused(exc)
    return 200, state(request.user)
