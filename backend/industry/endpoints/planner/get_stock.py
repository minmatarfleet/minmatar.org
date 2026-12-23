"""GET /stock - the list the caller pasted as their stock."""

from authentication import AuthBearer
from industry.endpoints.planner.schemas import PastedStockSchema
from industry.helpers.own_stock import pasted_stock

PATH = "stock"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": (
        "The stock the caller pasted for the build planner. Empty while it "
        "counts what their characters have at each location"
    ),
    "response": {200: PastedStockSchema},
}


def get_stock(request):
    return 200, {"lines": pasted_stock(request.user), "left_out": []}
