"""GET /manage/changelog - who changed a route or a setting."""

from typing import Optional

from ninja import Query
from pydantic import BaseModel, Field

from authentication import AuthBearer
from app.errors import ErrorResponse
from app.paging import MAX_OFFSET
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.discount_common import user_names
from freight.endpoints.manage.settings_common import (
    FreightChangeLogPage,
    change_log_entry,
)
from freight.models import FreightChangeLog

PATH = "/manage/changelog"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Freight route and settings change log",
    "auth": AuthBearer(),
    "response": {200: FreightChangeLogPage, 403: ErrorResponse},
}


class ChangeLogQuery(BaseModel):
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0, le=MAX_OFFSET)
    target: Optional[str] = Field(default=None, pattern="^(route|settings)$")


def get_manage_changelog(request, params: ChangeLogQuery = Query(...)):
    if not can_manage(request.user):
        return forbidden()
    rows = FreightChangeLog.objects.select_related("user")
    if params.target:
        rows = rows.filter(target=params.target)
    total = rows.count()
    page = list(rows[params.offset : params.offset + params.limit])
    names = user_names([row.user for row in page])
    return 200, FreightChangeLogPage(
        entries=[change_log_entry(row, names) for row in page],
        total=total,
    )
