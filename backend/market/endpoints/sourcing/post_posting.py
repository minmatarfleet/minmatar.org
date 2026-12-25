"""POST /market/sourcing/postings - ask pilots to source items."""

from pydantic import BaseModel, Field

from app.errors import ErrorResponse
from market.endpoints.sourcing.common import AUTH, RESPONSES, refused
from market.sourcing import service
from market.sourcing.state import SourcingState, state

PATH = "/sourcing/postings"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Post recommended items for pilots to source",
    "description": "The poster pays for them, on contract.",
    "auth": AUTH,
    "response": {200: SourcingState, **RESPONSES},
}


class PostedItem(BaseModel):
    type_id: int
    quantity: int = Field(ge=1, le=service.MAX_QUANTITY)


class PostSourcing(BaseModel):
    items: list[PostedItem] = Field(min_length=1, max_length=200)


def post_posting(request, payload: PostSourcing):
    if not service.can_post(request.user):
        return 403, ErrorResponse(detail="Only the market team posts items.")
    try:
        service.post(
            request.user, {row.type_id: row.quantity for row in payload.items}
        )
    except service.SourcingError as exc:
        return refused(exc)
    return 200, state(request.user)
