"""GET "/out" - stories that went out in the last 30 days with links to
each post, and the channels that still need a person."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import stories
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import OutOut

PATH = "/out"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: OutOut, 403: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "What went out, and what still needs a person",
}


def get_out(request):
    denied = denied_approve(request.user)
    if denied:
        return denied
    return 200, stories.out()
