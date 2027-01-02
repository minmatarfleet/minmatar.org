"""POST /standings/{kind}/{eve_id}/read - read their kill history again."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import NO_GROUP, endpoint
from intel.endpoints.standings.schemas import DoneResponse
from intel.standings.access import EDIT_FORBIDDEN, viewer_for
from intel.standings.groups import entity_for, read_history
from intel.standings.members import is_coalition


@endpoint(
    "post",
    "/{kind}/{int:eve_id}/read",
    summary="Read a group's kill history again",
    auth=AuthBearer(),
    response={200: DoneResponse, 403: ErrorResponse, 404: ErrorResponse},
)
def post_read_history(request, kind: str, eve_id: int):
    if not viewer_for(request.user).can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    entity = entity_for(kind, eve_id)
    if entity is None or is_coalition(entity):
        return 404, ErrorResponse(detail=NO_GROUP)
    read_history(entity, again=True)
    return {"ok": True}
