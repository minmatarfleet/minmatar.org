"""GET /saved-plans/{plan_id} - one build plan and one of its stages."""

from typing import Optional

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.planner.saved_plan_helpers import (
    NOT_FOUND,
    find_plan,
    plan_response,
)
from industry.endpoints.planner.schemas import SavedPlanSchema
from industry.helpers.saved_plans import PlanError

PATH = "saved-plans/{int:plan_id}"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": (
        "One of the caller's own build plans, with everything about the "
        "stage it is at, or about the asked stage"
    ),
    "response": {200: SavedPlanSchema, 404: ErrorResponse},
}


def get_saved_plan(request, plan_id: int, stage: Optional[int] = None):
    plan = find_plan(request.user, plan_id)
    if plan is None:
        return 404, ErrorResponse(detail=NOT_FOUND)
    try:
        return 200, plan_response(plan, stage)
    except PlanError as exc:
        return 404, ErrorResponse(detail=str(exc))
