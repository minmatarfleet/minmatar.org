"""POST /api/alliance/health/status/bulk — promote, put on leave, or
restore many pilots at once. Each permitted change is queued."""

from alliance.endpoints.health.helpers import require_health_view
from alliance.endpoints.health.schemas import (
    HealthBulkStatusRequest,
    HealthBulkStatusResponse,
    HealthBulkStatusRow,
)
from alliance.helpers.bulk_status import (
    BULK_MAX,
    REASON_MAX,
    bulk_change_status,
    parse_lines,
)
from app.errors import ErrorResponse
from authentication import AuthBearer

PATH = "status/bulk"
METHOD = "post"

ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: HealthBulkStatusResponse,
        400: ErrorResponse,
        403: ErrorResponse,
    },
}


def post_health_status_bulk(request, payload: HealthBulkStatusRequest):
    denied = require_health_view(request.user)
    if denied:
        return denied
    reason = payload.reason.strip()
    if not reason:
        return 400, ErrorResponse(detail="Say why, for the status history")
    if len(reason) > REASON_MAX:
        return 400, ErrorResponse(
            detail=f"Keep the reason under {REASON_MAX} characters"
        )
    lines = parse_lines(payload.names)
    if not payload.user_ids and not lines:
        return 400, ErrorResponse(detail="Pick pilots or paste their names")
    if len(payload.user_ids) + len(lines) > BULK_MAX:
        return 400, ErrorResponse(
            detail=f"At most {BULK_MAX} pilots at a time"
        )
    rows = bulk_change_status(
        request.user,
        payload.action,
        reason,
        payload.user_ids,
        lines,
    )
    return HealthBulkStatusResponse(
        action=payload.action,
        queued=sum(1 for row in rows if row.outcome == "queued"),
        results=[
            HealthBulkStatusRow(
                entry=row.entry,
                user_id=row.user_id,
                pilot=row.pilot,
                outcome=row.outcome,
                detail=row.detail,
            )
            for row in rows
        ],
    )
