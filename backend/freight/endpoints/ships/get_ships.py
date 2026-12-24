"""GET /freight/ships - the Ships tab for one pilot."""

from authentication import AuthBearer
from freight.ships.state import ShipsState, ships_state

PATH = "/ships"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "My ships, haulers, bookings and run",
    "auth": AuthBearer(),
    "response": {200: ShipsState},
}


def get_ships(request):
    """Open to every signed-in pilot: off the list, it holds only what they
    booked or haul already."""
    return 200, ships_state(request.user)
