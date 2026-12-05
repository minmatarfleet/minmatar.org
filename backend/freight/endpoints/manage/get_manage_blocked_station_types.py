"""GET /manage/blocked-station-types - station models and their state."""

from typing import List

from django.db.models import Count
from eveuniverse.models import EveStation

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
    rows = list(FreightBlockedStationType.objects.all())
    counts = dict(
        EveStation.objects.filter(
            eve_type_id__in=[row.type_id for row in rows if row.type_id]
        )
        .values("eve_type_id")
        .annotate(n=Count("id"))
        .values_list("eve_type_id", "n")
    )
    return 200, [
        blocked_schema(row, counts.get(row.type_id, 0)) for row in rows
    ]
