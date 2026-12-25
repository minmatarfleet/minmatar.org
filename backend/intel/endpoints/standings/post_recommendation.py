"""POST /standings/{kind}/{eve_id}/recommendations - theirs, or not."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import (
    NO_GROUP,
    NOT_RECOMMENDED,
    endpoint,
)
from intel.endpoints.standings.schemas import (
    DoneResponse,
    RecommendationRequest,
)
from intel.standings.access import EDIT_FORBIDDEN, viewer_for
from intel.standings.groups import saved_group
from intel.standings.recommendations import NotRecommended, decide


@endpoint(
    "post",
    "/{kind}/{int:eve_id}/recommendations",
    summary="Confirm a recommendation, or say it isn't theirs",
    auth=AuthBearer(),
    response={
        200: DoneResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
)
def post_recommendation(
    request, kind: str, eve_id: int, payload: RecommendationRequest
):
    viewer = viewer_for(request.user)
    if not viewer.can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    entity = saved_group(kind, eve_id)
    if entity is None:
        return 404, ErrorResponse(detail=NO_GROUP)
    try:
        decide(request.user, viewer, entity, payload.key, payload.verdict)
    except NotRecommended:
        return 409, ErrorResponse(detail=NOT_RECOMMENDED)
    return {"ok": True}
