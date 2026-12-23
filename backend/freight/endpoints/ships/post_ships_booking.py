"""POST /freight/ships/bookings - book ships on a run."""

from pydantic import BaseModel, Field

from authentication import AuthBearer
from freight.endpoints.ships.common import RESPONSES, denied, refused
from freight.ships import service
from freight.ships.state import ShipsState, ships_state

PATH = "/ships/bookings"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Book ships on a run",
    "auth": AuthBearer(),
    "response": {200: ShipsState, **RESPONSES},
}


class BookShips(BaseModel):
    run_id: int
    item_ids: list[int] = Field(min_length=1, max_length=100)


def post_ships_booking(request, payload: BookShips):
    if refusal := denied(request.user):
        return refusal
    try:
        service.book(request.user, payload.run_id, payload.item_ids)
    except service.ShipsError as exc:
        return refused(exc)
    return 200, ships_state(request.user)
