"""DELETE /freight/ships/bookings/{int:booking_id} - give up a booking the hauler has not accepted."""

from authentication import AuthBearer
from freight.endpoints.ships.common import RESPONSES, refused
from freight.ships import service
from freight.ships.state import ShipsState, ships_state

PATH = "/ships/bookings/{int:booking_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Cancel my booking",
    "auth": AuthBearer(),
    "response": {200: ShipsState, **RESPONSES},
}


def delete_ships_booking(request, booking_id: int):
    """No feature check: a pilot taken off the list can still back out."""
    try:
        service.cancel_booking(request.user, booking_id)
    except service.ShipsError as exc:
        return refused(exc)
    return 200, ships_state(request.user)
