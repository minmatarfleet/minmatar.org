"""PUT /stock - paste stock for the build planner to count with."""

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from authentication import AuthBearer
from industry.endpoints.planner.schemas import (
    BuildListRequestSchema,
    PastedStockSchema,
)
from industry.helpers.own_stock import paste_stock

PATH = "stock"
METHOD = "put"
ROUTE_SPEC = {
    "throttle": [CallerRateThrottle("30/m", scope="build-stock")],
    "auth": AuthBearer(),
    "summary": (
        "Replace what the build planner counts as the caller's stock with an "
        "EVE paste. An empty paste goes back to what their characters have; "
        "one without a known item changes nothing"
    ),
    "response": {200: PastedStockSchema, 400: ErrorResponse},
}


def put_stock(request, payload: BuildListRequestSchema):
    try:
        return 200, paste_stock(request.user, payload.paste)
    except ValueError as exc:
        return 400, ErrorResponse(detail=str(exc))
