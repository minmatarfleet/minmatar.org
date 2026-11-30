"""GET /manage/blocked-station-types - station models and their state."""

from typing import List

from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.pricing_common import (
    BlockedStationType,
    blocked_schema,
)
from freight.models import FreightBlockedStationType

PATH = "/manage/blocked-station-types"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Blocked NPC station models",
    "auth": AuthBearer(),
    "response": {200: List[BlockedStationType], 403: ErrorResponse},
}


def get_manage_blocked_station_types(request):
    if not can_manage(request.user):
        return forbidden()
    return 200, [
        blocked_schema(row) for row in FreightBlockedStationType.objects.all()
    ]
