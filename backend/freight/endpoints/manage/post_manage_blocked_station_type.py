"""POST /manage/blocked-station-types - block a station model."""

from django.db import transaction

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
from manage_hub.changes import added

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


@transaction.atomic
def post_manage_blocked_station_type(
    request, payload: BlockStationTypeRequest
):
    if not can_manage(request.user):
        return forbidden()
    found = block_station_type(payload.name, payload.note, request.user)
    if found is None:
        return 404, ErrorResponse.new("No station model has that name")
    row, created = found
    summary = f"Freight station model blocked: {row.name}"
    if created:
        added(request.user, row, summary)
    else:
        record_change(request.user, summary, screen="freight_routes")
    return 200, blocked_schema(row)
