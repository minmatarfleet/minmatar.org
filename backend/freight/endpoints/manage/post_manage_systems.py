"""POST /manage/systems - add pasted system names to the bank."""

from audit.helpers import record_change
from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.pricing_common import (
    AddSystemsRequest,
    AddSystemsResponse,
    manage_system_schema,
)
from freight.helpers.system_bank import TooManyNames, add_systems

PATH = "/manage/systems"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Add freight delivery systems by name",
    "auth": AuthBearer(),
    "response": {
        200: AddSystemsResponse,
        400: ErrorResponse,
        403: ErrorResponse,
    },
}


def post_manage_systems(request, payload: AddSystemsRequest):
    if not can_manage(request.user):
        return forbidden()
    try:
        result = add_systems(payload.names, request.user)
    except TooManyNames as error:
        return 400, ErrorResponse.new(str(error))
    if result.added:
        record_change(
            request.user,
            "Freight systems added: "
            + ", ".join(row.name for row in result.added),
            screen="freight_routes",
        )
    return 200, AddSystemsResponse(
        added=[manage_system_schema(row) for row in result.added],
        already=[manage_system_schema(row) for row in result.already],
        unknown=result.unknown,
    )
