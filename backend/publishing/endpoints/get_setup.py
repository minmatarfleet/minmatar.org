"""GET "/setup" - the publishing setup page's steps."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import setup
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import SetupOut

PATH = "/setup"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: SetupOut, 403: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "Publishing setup: each step and whether it is done",
}


def get_setup(request):
    denied = denied_approve(request.user)
    if denied:
        return denied
    return 200, setup.page()
