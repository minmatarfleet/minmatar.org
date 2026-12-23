"""GET "/associates/{corporation_id}/checks" - what still blocks the
caller's corporation from joining Associates, read from EVE now."""

from app.errors import ErrorResponse
from applications.associate_checks import (
    EsiUnavailable,
    led_corporations,
    run_checks,
)
from applications.endpoints.associate_access import ESI_DOWN
from applications.endpoints.associate_schemas import (
    AssociateChecksResponse,
    checks_response,
)
from authentication import AuthBearer

PATH = "/associates/{int:corporation_id}/checks"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": "Check a corporation before it joins Associates",
    "response": {
        200: AssociateChecksResponse,
        404: ErrorResponse,
        503: ErrorResponse,
    },
}


def get_associate_checks(request, corporation_id: int):
    try:
        led = led_corporations(request.user, corporation_id)
        if not led:
            return 404, ErrorResponse(detail="You aren't its CEO.")
        return 200, checks_response(run_checks(led[0]))
    except EsiUnavailable:
        return ESI_DOWN
