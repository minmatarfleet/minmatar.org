"""POST /saved-plans - save a build to work through stage by stage."""

from app.errors import ErrorResponse
from app.throttles import CallerRateThrottle
from authentication import AuthBearer
from industry.endpoints.planner.batch_helpers import read_batch
from industry.endpoints.planner.post_profit import NEW_ITEMS
from industry.endpoints.planner.schemas import (
    BuildProfitRequestSchema,
    SavedPlanIdSchema,
)
from industry.helpers.build_batch import uncached_items
from industry.helpers.saved_plans import plan_fields, save_plan

PATH = "saved-plans"
METHOD = "post"
# Shared with changing a plan: both work every item out again.
SAVES = CallerRateThrottle("20/m", scope="save-build-plan")
ROUTE_SPEC = {
    "throttle": [SAVES],
    "auth": AuthBearer(),
    "summary": (
        "Save a build of up to ten items at the picked location as the "
        "caller's own plan, with what to buy, ship, refine, invent, react, "
        "build and sell"
    ),
    "response": {
        201: SavedPlanIdSchema,
        400: ErrorResponse,
        404: ErrorResponse,
    },
}


def post_saved_plan(request, payload: BuildProfitRequestSchema):
    try:
        wanted = read_batch(request.user, payload)
        NEW_ITEMS.spend(request, uncached_items(wanted.batch))
        plan = save_plan(
            request.user, plan_fields(wanted.batch, wanted.refiner_id)
        )
    except LookupError as exc:
        return 404, ErrorResponse(detail=str(exc))
    except ValueError as exc:
        return 400, ErrorResponse(detail=str(exc))
    return 201, {"id": plan.pk}
