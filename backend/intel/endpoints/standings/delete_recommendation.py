"""DELETE /standings/recommendations/{id} - undo a decision."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import NO_RECORD, endpoint
from intel.endpoints.standings.schemas import DoneResponse
from intel.standings.access import EDIT_FORBIDDEN, viewer_for
from intel.standings.recommendations import undo


@endpoint(
    "delete",
    "/recommendations/{int:decision_id}",
    summary="Undo confirming a recommendation, or saying it isn't theirs",
    auth=AuthBearer(),
    response={200: DoneResponse, 403: ErrorResponse, 404: ErrorResponse},
)
def delete_recommendation(request, decision_id: int):
    viewer = viewer_for(request.user)
    if not viewer.can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    if not undo(viewer, decision_id):
        return 404, ErrorResponse(detail=NO_RECORD)
    return {"ok": True}
