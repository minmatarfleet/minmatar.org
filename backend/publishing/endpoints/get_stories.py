"""GET "/stories" - stories to approve: each with every channel's version,
oldest first."""

from typing import List

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import stories
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import StoryOut

PATH = "/stories"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: List[StoryOut], 403: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "Stories waiting for approval, with each channel's version",
}


def get_stories(request):
    denied = denied_approve(request.user)
    if denied:
        return denied
    return 200, stories.queue()
