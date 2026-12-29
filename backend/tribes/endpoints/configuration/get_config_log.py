"""Get config log (tribe configuration)."""

from typing import Optional

from ninja import Router

from app.errors import ErrorResponse
from app.paging import clamp_offset
from tribes.endpoints.configuration import schemas
from tribes.endpoints.configuration.helpers import (
    AUTH,
    MAX_LOG_PAGE,
    _refuse_unless_configure,
)
from tribes.helpers import config

router = Router()


@router.get(
    "/config-log",
    summary="The configuration log, newest first (tribes.configure).",
    response={200: schemas.ConfigLogSchema, 403: ErrorResponse},
    auth=AUTH,
)
def get_config_log(
    request,
    tribe_id: Optional[int] = None,
    group_id: Optional[int] = None,
    limit: int = 50,
    offset: int = 0,
):
    if refused := _refuse_unless_configure(request):
        return refused
    limit = max(1, min(limit, MAX_LOG_PAGE))
    total, rows = config.config_log(
        tribe_id=tribe_id,
        group_id=group_id,
        limit=limit,
        offset=clamp_offset(offset),
    )
    return 200, {
        "total": total,
        "changes": [
            {
                "id": row.pk,
                "created_at": row.created_at,
                # Blank when the site did it, not a person.
                "user_name": row.user_name or "Automatic",
                "action": row.action,
                "summary": row.summary,
                "tribe_id": row.tribe_id,
                "tribe_group_id": row.tribe_group_id,
                "before": row.before,
                "after": row.after,
            }
            for row in rows
        ],
    }
