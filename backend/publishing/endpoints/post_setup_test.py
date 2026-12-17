"""POST "/setup/test/{step}" - the setup page's Test button (storage,
encryption, youtube, instagram). One short call to the service."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import setup
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import SetupTestOut

PATH = "/setup/test/{step}"
METHOD = "post"
ROUTE_SPEC = {
    "response": {200: SetupTestOut, 403: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "Test one publishing setup step",
}


def post_setup_test(request, step: str):
    denied = denied_approve(request.user)
    if denied:
        return denied
    ok, detail = setup.run_test(step)
    return 200, {"step": step, "ok": ok, "detail": detail}
