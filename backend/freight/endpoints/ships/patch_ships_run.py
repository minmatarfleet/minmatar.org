"""PATCH /freight/ships/run - change my run."""

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel

from authentication import AuthBearer
from freight.endpoints.ships.common import RESPONSES, refused
from freight.ships import service
from freight.ships.state import ShipsState, ships_state

PATH = "/ships/run"
METHOD = "patch"
ROUTE_SPEC = {
    "summary": "Change, finish or cancel my run",
    "auth": AuthBearer(),
    "response": {200: ShipsState, **RESPONSES},
}


class ChangeRun(BaseModel):
    action: Literal["day", "stop", "open", "arrive", "cancel"]
    leaves_on: Optional[date] = None


def patch_ships_run(request, payload: ChangeRun):
    """No feature check: a hauler taken off the list still brings the ships
    on board home."""
    user = request.user
    try:
        if payload.action == "day":
            if payload.leaves_on is None:
                raise service.ShipsError("Pick a day.")
            service.change_day(user, payload.leaves_on)
        elif payload.action == "arrive":
            service.arrive(user)
        elif payload.action == "cancel":
            service.cancel_run(user)
        else:
            service.set_bookings_open(user, payload.action == "open")
    except service.ShipsError as exc:
        return refused(exc)
    return 200, ships_state(user)
