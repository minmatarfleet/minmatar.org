"""GET "/schedule" - one week (Monday to Sunday, EVE time) of approved
stories and the Reddit rotation."""

from datetime import date
from typing import Optional

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import stories
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import ScheduleOut

PATH = "/schedule"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: ScheduleOut, 403: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "The publishing schedule for one week",
}


def get_schedule(request, week: Optional[date] = None):
    denied = denied_approve(request.user)
    if denied:
        return denied
    return 200, stories.schedule(stories.week_start(week))
