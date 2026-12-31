"""PATCH /standings/records/{id} - change what was saved."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import ESI_DOWN, NO_RECORD, endpoint
from intel.endpoints.standings.schemas import RecordFields, RecordOut
from intel.standings.access import (
    FILL_FORBIDDEN,
    change_refusal,
    viewer_for,
    visible_records,
)
from intel.standings.groups import EsiUnavailable
from intel.standings.records import RecordError, records_out, save


@endpoint(
    "patch",
    "/records/{int:record_id}",
    summary="Change something saved about a group",
    description="Send the whole form; what it is can't change.",
    auth=AuthBearer(),
    response={
        200: RecordOut,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def patch_record(request, record_id: int, payload: RecordFields):
    viewer = viewer_for(request.user)
    if not viewer.can_fill:
        return 403, ErrorResponse(detail=FILL_FORBIDDEN)
    record = visible_records(viewer).filter(pk=record_id).first()
    if record is None:
        return 404, ErrorResponse(detail=NO_RECORD)
    if refusal := change_refusal(viewer, record, payload.audience):
        return 403, ErrorResponse(detail=refusal)
    record.updated_by = request.user
    try:
        save(record, payload)
    except RecordError as error:
        return 400, ErrorResponse(detail=str(error))
    except EsiUnavailable:
        return 400, ErrorResponse(detail=ESI_DOWN)
    return records_out([record], viewer)[0]
