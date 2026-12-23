"""GET /saved-plans - the build plans the caller is working through."""

from typing import List

from authentication import AuthBearer
from industry.endpoints.planner.schemas import SavedPlanSummarySchema
from industry.helpers.saved_plans import describe, open_plans

PATH = "saved-plans"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": "The caller's own unfinished build plans, newest first",
    "response": List[SavedPlanSummarySchema],
}


def get_saved_plans(request):
    return [describe(plan) for plan in open_plans(request.user)]
