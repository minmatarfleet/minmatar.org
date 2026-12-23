"""GET /profit/{type_id} - what building an item earns at each location."""

from typing import Optional

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from industry.endpoints.planner.schemas import BuildProfitSchema
from industry.helpers.build_profit import build_profit

PATH = "profit/{int:type_id}"
METHOD = "get"
ROUTE_SPEC = {
    "throttle": [CallerRateThrottle("30/m", scope="build-profit")],
    "summary": (
        "Profit of building an item at every planner facility, best first: "
        "cheaper parts bought, freight and selling fees taken off. Omit "
        "quantity for a usual batch"
    ),
    "response": {
        200: BuildProfitSchema,
        400: ErrorResponse,
        404: ErrorResponse,
    },
}


def get_profit(request, type_id: int, quantity: Optional[int] = None):
    try:
        return 200, build_profit(type_id, quantity)
    except LookupError as exc:
        return 404, ErrorResponse(detail=str(exc))
    except ValueError as exc:
        return 400, ErrorResponse(detail=str(exc))
