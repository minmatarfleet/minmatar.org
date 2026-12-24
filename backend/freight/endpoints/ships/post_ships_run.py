"""POST /freight/ships/run - offer to haul."""

from datetime import date

from pydantic import BaseModel

from authentication import AuthBearer
from freight.endpoints.ships.common import RESPONSES, denied, refused
from freight.ships import service
from freight.ships.state import ShipsState, ships_state

PATH = "/ships/run"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Offer to haul ships",
    "auth": AuthBearer(),
    "response": {200: ShipsState, **RESPONSES},
}


class OfferRun(BaseModel):
    character_id: int
    type_id: int
    origin_id: int
    destination_id: int
    # Only the day. Never ask for a time or a route.
    leaves_on: date


def post_ships_run(request, payload: OfferRun):
    if refusal := denied(request.user):
        return refusal
    try:
        service.offer_run(request.user, **payload.model_dump())
    except service.ShipsError as exc:
        return refused(exc)
    return 200, ships_state(request.user)
