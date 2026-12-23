"""GET "/associates" - the corporations the caller is CEO of and could bring
into Associates, with the request each one has."""

from typing import List

from app.errors import ErrorResponse
from applications.associate_checks import EsiUnavailable, led_corporations
from applications.associates import current_request
from applications.endpoints.associate_access import ESI_DOWN
from applications.endpoints.associate_schemas import (
    AssociateCorporationResponse,
    corporation_response,
)
from authentication import AuthBearer

PATH = "/associates"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "summary": "Corporations the caller could bring into Associates",
    "response": {200: List[AssociateCorporationResponse], 503: ErrorResponse},
}


def get_associates(request):
    try:
        corporations = led_corporations(request.user)
    except EsiUnavailable:
        return ESI_DOWN
    return 200, [
        corporation_response(
            row, current_request(request.user, row.corporation_id)
        )
        for row in corporations
    ]
