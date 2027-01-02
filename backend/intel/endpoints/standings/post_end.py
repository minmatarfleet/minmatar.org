"""POST /standings/records/{id}/end - an agreement no longer holds."""

from __future__ import annotations

from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import NO_RECORD, endpoint
from intel.endpoints.standings.schemas import DoneResponse
from intel.models import IntelRecord
from intel.standings.access import (
    EDIT_FORBIDDEN,
    viewer_for,
    visible_records,
)
from intel.standings.agreements import ended_on


@endpoint(
    "post",
    "/records/{int:record_id}/end",
    summary="End an agreement",
    description="It is kept, with the day it ended.",
    auth=AuthBearer(),
    response={200: DoneResponse, 403: ErrorResponse, 404: ErrorResponse},
)
def post_end(request, record_id: int):
    viewer = viewer_for(request.user)
    if not viewer.can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    record = (
        visible_records(viewer)
        .filter(pk=record_id, kind=IntelRecord.Kind.AGREEMENT)
        .first()
    )
    if record is None:
        return 404, ErrorResponse(detail=NO_RECORD)
    if ended_on(record) is None:
        record.ended_at = timezone.now()
        record.updated_by = request.user
        # Only these: it may be moving to a coalition right now.
        record.save(update_fields=["ended_at", "updated_by", "updated_at"])
    return {"ok": True}
