"""DELETE /manage/blocked-station-types/{id} - unblock a station model."""

from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.pricing_common import (
    BlockedStationType,
    blocked_schema,
)
from freight.models import FreightBlockedStationType
from manage_hub.changes import saving

PATH = "/manage/blocked-station-types/{blocked_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Unblock an NPC station model",
    "auth": AuthBearer(),
    "response": {
        200: BlockedStationType,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def delete_manage_blocked_station_type(request, blocked_id: int):
    if not can_manage(request.user):
        return forbidden()
    row = FreightBlockedStationType.objects.filter(pk=blocked_id).first()
    if row is None:
        return 404, ErrorResponse.new("Station model not found")
    if row.active:
        row.active = False
        summary = f"Freight station model unblocked: {row.name}"
        with saving(request.user, row, summary):
            row.save(update_fields=["active"])
    return 200, blocked_schema(row)
