"""POST /manage/blocked-station-types - block a station model."""

from audit.helpers import record_change
from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.pricing_common import (
    BlockedStationType,
    BlockStationTypeRequest,
    blocked_schema,
)
from freight.helpers.system_bank import block_station_type

PATH = "/manage/blocked-station-types"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Block an NPC station model",
    "auth": AuthBearer(),
    "response": {
        200: BlockedStationType,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def post_manage_blocked_station_type(
    request, payload: BlockStationTypeRequest
):
    if not can_manage(request.user):
        return forbidden()
    found = block_station_type(payload.name, payload.note, request.user)
    if found is None:
        return 404, ErrorResponse.new("No station model has that name")
    row, _ = found
    record_change(request.user, f"Freight station model blocked: {row.name}")
    return 200, blocked_schema(row)
