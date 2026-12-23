"""GET /freight/ships/offer - what a pilot can offer to haul with."""

from authentication import AuthBearer
from freight.endpoints.ships.common import RESPONSES, denied
from freight.ships.state import OfferOptions, offer_options

PATH = "/ships/offer"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "My capitals and the routes to haul",
    "auth": AuthBearer(),
    "response": {200: OfferOptions, **RESPONSES},
}


def get_ships_offer(request):
    if refusal := denied(request.user):
        return refusal
    return 200, offer_options(request.user)
