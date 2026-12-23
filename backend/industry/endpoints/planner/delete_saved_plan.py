"""DELETE /saved-plans/{plan_id} - delete a build plan."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from industry.endpoints.planner.saved_plan_helpers import (
    NOT_FOUND,
    find_plan,
)

PATH = "saved-plans/{int:plan_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": "Delete one of the caller's unfinished build plans",
    "response": {204: None, 404: ErrorResponse},
}


def delete_saved_plan(request, plan_id: int):
    plan = find_plan(request.user, plan_id)
    if plan is None:
        return 404, ErrorResponse(detail=NOT_FOUND)
    plan.delete()
    return 204, None
