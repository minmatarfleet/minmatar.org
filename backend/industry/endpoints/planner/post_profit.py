"""POST /profit - what building one or several items earns at each location."""

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from industry.endpoints.planner.schemas import (
    BuildProfitRequestSchema,
    BuildProfitSchema,
)
from industry.helpers.build_batch import (
    BatchRequest,
    build_batch,
    uncached_items,
)
from industry.helpers.build_options import BuildOptions, ItemChoice

PATH = "profit"
METHOD = "post"
# A request can hold ten items, and each new one costs a few dozen plans.
NEW_ITEMS = CallerRateThrottle("60/m", scope="build-profit-items")
ROUTE_SPEC = {
    "throttle": [CallerRateThrottle("30/m", scope="build-profit")],
    "summary": (
        "Profit of building up to ten items at every planner facility that "
        "makes them all, best first, with what to build or buy at the picked "
        "one. Saves nothing. Omit a quantity for a usual batch"
    ),
    "response": {
        200: BuildProfitSchema,
        400: ErrorResponse,
        404: ErrorResponse,
    },
}


def post_profit(request, payload: BuildProfitRequestSchema):
    settings = payload.settings
    batch = BatchRequest(
        items=tuple(ItemChoice(**item.dict()) for item in payload.items),
        options=BuildOptions(
            **settings.dict(),
            build=tuple(sorted(set(payload.build) - set(payload.buy))),
            buy=tuple(sorted(set(payload.buy))),
        ).rounded(),
        location=payload.location.strip().lower(),
        with_inventions=payload.with_inventions,
    )
    try:
        batch = batch.checked()
        NEW_ITEMS.spend(request, uncached_items(batch))
        return 200, build_batch(batch)
    except LookupError as exc:
        return 404, ErrorResponse(detail=str(exc))
    except ValueError as exc:
        return 400, ErrorResponse(detail=str(exc))
