"""POST /freight/ships/bookings/{int:booking_id}/ask-again - ask a pilot for a new contract."""

from authentication import AuthBearer
from freight.endpoints.ships.common import RESPONSES, refused
from freight.ships import service
from freight.ships.state import ShipsState, ships_state

PATH = "/ships/bookings/{int:booking_id}/ask-again"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Ask the pilot to send the contract again",
    "auth": AuthBearer(),
    "response": {200: ShipsState, **RESPONSES},
}


def post_ships_booking_again(request, booking_id: int):
    """For the hauler of the run the booking is on."""
    try:
        service.ask_again(request.user, booking_id)
    except service.ShipsError as exc:
        return refused(exc)
    return 200, ships_state(request.user)
