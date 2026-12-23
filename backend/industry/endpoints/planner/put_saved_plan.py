"""PUT /saved-plans/{plan_id} - work a build plan out again."""

from django.db import transaction

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.planner.batch_helpers import read_batch
from industry.endpoints.planner.post_profit import NEW_ITEMS
from industry.endpoints.planner.post_saved_plan import SAVES
from industry.endpoints.planner.saved_plan_helpers import (
    NOT_FOUND,
    find_plan,
)
from industry.endpoints.planner.schemas import (
    BuildProfitRequestSchema,
    SavedPlanIdSchema,
)
from industry.helpers.build_batch import uncached_items
from industry.helpers.saved_plans import change_plan, plan_fields

PATH = "saved-plans/{int:plan_id}"
METHOD = "put"
ROUTE_SPEC = {
    "throttle": [SAVES],
    "auth": AuthBearer(),
    "summary": (
        "Change what one of the caller's build plans makes, and where. It "
        "stays at the stage it was at"
    ),
    "response": {
        200: SavedPlanIdSchema,
        400: ErrorResponse,
        404: ErrorResponse,
    },
}


def put_saved_plan(request, plan_id: int, payload: BuildProfitRequestSchema):
    if find_plan(request.user, plan_id) is None:
        return 404, ErrorResponse(detail=NOT_FOUND)
    try:
        wanted = read_batch(request.user, payload)
        NEW_ITEMS.spend(request, uncached_items(wanted.batch))
        fields = plan_fields(wanted.batch, wanted.refiner_id)
        with transaction.atomic():
            plan = find_plan(request.user, plan_id, lock=True)
            if plan is None:
                return 404, ErrorResponse(detail=NOT_FOUND)
            change_plan(plan, fields)
    except LookupError as exc:
        return 404, ErrorResponse(detail=str(exc))
    except ValueError as exc:
        return 400, ErrorResponse(detail=str(exc))
    return 200, {"id": plan.pk}
