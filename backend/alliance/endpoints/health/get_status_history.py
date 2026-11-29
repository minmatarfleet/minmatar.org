"""GET /api/alliance/health/status/history — one pilot's status changes."""

from django.contrib.auth.models import User

from alliance.endpoints.health.helpers import (
    require_health_view,
    viewer_context,
)
from alliance.endpoints.health.schemas import (
    HealthStatusHistoryEntry,
    HealthStatusHistoryResponse,
)
from alliance.helpers.access import can_mutate_status, can_put_on_leave
from alliance.helpers.bulk_status import status_history
from app.errors import ErrorResponse
from authentication import AuthBearer

PATH = "status/history"
METHOD = "get"

ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: HealthStatusHistoryResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def get_health_status_history(request, user_id: int):
    denied = require_health_view(request.user)
    if denied:
        return denied
    target = User.objects.filter(pk=user_id).first()
    if target is None:
        return 404, ErrorResponse(detail="User not found")
    # Alliance-wide viewers see everyone; a CEO or officer, their own
    # corporation's pilots (the ones they could change).
    if not (
        viewer_context(request.user).alliance_wide
        or can_mutate_status(request.user, target)
        or can_put_on_leave(request.user, target)
    ):
        return 403, ErrorResponse(
            detail="Not allowed to see this member's status history"
        )
    return HealthStatusHistoryResponse(
        user_id=target.id,
        entries=[
            HealthStatusHistoryEntry(**entry)
            for entry in status_history(target)
        ],
    )
