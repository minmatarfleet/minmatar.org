"""POST /freight/ships/bookings/{int:booking_id}/help - open a help ticket about a booking."""

from authentication import AuthBearer
from freight.endpoints.ships.common import RESPONSES, refused
from freight.ships import service
from freight.ships.state import ShipsState, ships_state

PATH = "/ships/bookings/{int:booking_id}/help"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Get help with my booking",
    "auth": AuthBearer(),
    "response": {200: ShipsState, **RESPONSES},
}


def post_ships_booking_help(request, booking_id: int):
    """No feature check: a pilot taken off the list still gets help with
    ships on the way."""
    try:
        service.ask_for_help(request.user, booking_id)
    except service.ShipsError as exc:
        return refused(exc)
    return 200, ships_state(request.user)
