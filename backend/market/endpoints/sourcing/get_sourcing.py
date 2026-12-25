"""GET /market/sourcing - items to source, the pilot's own, and postings."""

from market.endpoints.sourcing.common import AUTH, RESPONSES
from market.sourcing.state import SourcingState, state

PATH = "/sourcing"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Items pilots can source, and the ones they claimed",
    "description": "``manage`` is set for whoever manages the market.",
    "auth": AUTH,
    "response": {200: SourcingState, **RESPONSES},
}


def get_sourcing(request):
    return 200, state(request.user)
