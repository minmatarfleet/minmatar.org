"""DELETE /standings/records/{id} - remove what was saved."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import NO_RECORD, endpoint
from intel.endpoints.standings.schemas import DoneResponse
from intel.standings.access import (
    EDIT_FORBIDDEN,
    viewer_for,
    visible_records,
)


@endpoint(
    "delete",
    "/records/{int:record_id}",
    summary="Remove something saved about a group",
    auth=AuthBearer(),
    response={200: DoneResponse, 403: ErrorResponse, 404: ErrorResponse},
)
def delete_record(request, record_id: int):
    viewer = viewer_for(request.user)
    if not viewer.can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    record = visible_records(viewer).filter(pk=record_id).first()
    if record is None:
        return 404, ErrorResponse(detail=NO_RECORD)
    record.delete()
    return {"ok": True}
