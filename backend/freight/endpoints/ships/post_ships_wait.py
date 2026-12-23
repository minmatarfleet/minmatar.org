"""POST /freight/ships/waits - tell me when ships can move."""

from typing import Optional

from pydantic import BaseModel

from authentication import AuthBearer
from freight.endpoints.ships.common import RESPONSES, denied, refused
from freight.ships import service
from freight.ships.state import ShipsState, ships_state

PATH = "/ships/waits"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Tell me when a hauler or room is there",
    "auth": AuthBearer(),
    "response": {200: ShipsState, **RESPONSES},
}


class WaitForShips(BaseModel):
    """A route to wait for a hauler on; neither place to wait for room."""

    origin_id: Optional[int] = None
    destination_id: Optional[int] = None


def post_ships_wait(request, payload: WaitForShips):
    if refusal := denied(request.user):
        return refusal
    try:
        service.wait_for(
            request.user, payload.origin_id, payload.destination_id
        )
    except service.ShipsError as exc:
        return refused(exc)
    return 200, ships_state(request.user)
