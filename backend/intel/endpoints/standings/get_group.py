"""GET /standings/{kind}/{eve_id} - one group's page."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import NO_GROUP, endpoint
from intel.endpoints.standings.schemas import GroupPageResponse
from intel.standings.access import VIEW_FORBIDDEN, viewer_for
from intel.standings.groups import entity_for
from intel.standings.page import group_page


@endpoint(
    "get",
    "/{kind}/{int:eve_id}",
    summary="Where we stand with a group, and what we know about it",
    description=(
        "Only what this pilot may see. The first time a Fleet Commander, "
        "Diplomat or Recon opens a group, its kill history is queued to be "
        "read."
    ),
    auth=AuthBearer(),
    response={
        200: GroupPageResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def get_standing_group(request, kind: str, eve_id: int):
    viewer = viewer_for(request.user)
    if not viewer.can_view:
        return 403, ErrorResponse(detail=VIEW_FORBIDDEN)
    # An assistant may open many groups in a row, which would fill the kill
    # history queue: for one, looking saves and queues nothing.
    person = not getattr(request, "from_assistant", False)
    entity = entity_for(kind, eve_id, save=viewer.can_fill and person)
    if entity is None:
        return 404, ErrorResponse(detail=NO_GROUP)
    return group_page(request.user, viewer, entity, queue=person)
