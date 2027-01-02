"""DELETE /standings/coalitions/{id} - break it up."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import NO_GROUP, endpoint
from intel.endpoints.standings.schemas import DoneResponse
from intel.standings.access import EDIT_FORBIDDEN, viewer_for
from intel.standings.coalitions import CoalitionError, break_up
from intel.standings.groups import entity_for


@endpoint(
    "delete",
    "/coalitions/{int:coalition_id}",
    summary="Break up a coalition",
    description=(
        "Its alliances have no standing any more. Its agreements go on with "
        "each of them, and its notes go to the first."
    ),
    auth=AuthBearer(),
    response={
        200: DoneResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def delete_coalition(request, coalition_id: int):
    if not viewer_for(request.user).can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    coalition = entity_for("coalition", coalition_id)
    if coalition is None:
        return 404, ErrorResponse(detail=NO_GROUP)
    try:
        break_up(coalition)
    except CoalitionError as error:
        return 400, ErrorResponse(detail=str(error))
    return {"ok": True}
