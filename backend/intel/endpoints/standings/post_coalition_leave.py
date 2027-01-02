"""POST /standings/coalitions/{id}/leave - take one alliance out."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import NO_GROUP, endpoint
from intel.endpoints.standings.schemas import (
    CoalitionMemberRequest,
    DoneResponse,
)
from intel.standings.access import EDIT_FORBIDDEN, viewer_for
from intel.standings.coalitions import CoalitionError, take_out
from intel.standings.groups import entity_for


@endpoint(
    "post",
    "/coalitions/{int:coalition_id}/leave",
    summary="Take an alliance out of a coalition",
    description="It has no standing until someone gives it one.",
    auth=AuthBearer(),
    response={
        200: DoneResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def post_coalition_leave(
    request, coalition_id: int, payload: CoalitionMemberRequest
):
    if not viewer_for(request.user).can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    coalition = entity_for("coalition", coalition_id)
    alliance = entity_for("alliance", payload.alliance_id, save=False)
    if coalition is None or alliance is None or not alliance.pk:
        return 404, ErrorResponse(detail=NO_GROUP)
    try:
        take_out(coalition, alliance)
    except CoalitionError as error:
        return 400, ErrorResponse(detail=str(error))
    return {"ok": True}
