"""POST /standings/{kind}/{eve_id}/records - save what we know."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import ESI_DOWN, NO_GROUP, endpoint
from intel.endpoints.standings.schemas import RecordOut, RecordRequest
from intel.models import IntelRecord
from intel.standings.access import add_refusal, viewer_for
from intel.standings.groups import EsiUnavailable, entity_for
from intel.standings.records import RecordError, records_out, save


@endpoint(
    "post",
    "/{kind}/{int:eve_id}/records",
    summary="Save a structure, staging, ship cache, agreement, contact or note",
    auth=AuthBearer(),
    response={
        200: RecordOut,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def post_record(request, kind: str, eve_id: int, payload: RecordRequest):
    viewer = viewer_for(request.user)
    if refusal := add_refusal(viewer, payload.kind, payload.audience):
        return 403, ErrorResponse(detail=refusal)
    entity = entity_for(kind, eve_id)
    if entity is None:
        return 404, ErrorResponse(detail=NO_GROUP)
    record = IntelRecord(
        entity=entity,
        kind=payload.kind,
        created_by=request.user,
        updated_by=request.user,
    )
    try:
        save(record, payload)
    except RecordError as error:
        return 400, ErrorResponse(detail=str(error))
    except EsiUnavailable:
        return 400, ErrorResponse(detail=ESI_DOWN)
    return records_out([record], viewer)[0]
