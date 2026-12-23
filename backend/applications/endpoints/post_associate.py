"""POST "/associates" - the CEO did their part in EVE: check again, then open
the request and its help ticket."""

from ninja import Schema

from app.errors import ErrorResponse
from applications.associate_checks import (
    EsiUnavailable,
    led_corporations,
    run_checks,
)
from applications.associates import RequestError, start_request
from applications.endpoints.associate_access import ESI_DOWN
from applications.endpoints.associate_schemas import (
    AssociateRequestResponse,
    request_response,
)
from authentication import AuthBearer

PATH = "/associates"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": "Ask to bring a corporation into Associates",
    "response": {
        200: AssociateRequestResponse,
        404: ErrorResponse,
        409: ErrorResponse,
        503: ErrorResponse,
    },
}


class AssociateRequestCreate(Schema):
    corporation_id: int


def post_associate(request, payload: AssociateRequestCreate):
    try:
        led = led_corporations(request.user, payload.corporation_id)
        if not led:
            return 404, ErrorResponse(detail="You aren't its CEO.")
        checks = run_checks(led[0])
    except EsiUnavailable:
        return ESI_DOWN
    try:
        return 200, request_response(start_request(request.user, checks))
    except RequestError as error:
        return 409, ErrorResponse(detail=str(error))
