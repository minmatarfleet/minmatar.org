"""GET /standings - every group we have a standing with."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import endpoint
from intel.endpoints.standings.schemas import StandingsResponse
from intel.standings.access import VIEW_FORBIDDEN, viewer_for
from intel.standings.page import standings_list


@endpoint(
    "get",
    "",
    summary="Every group we have a standing with",
    auth=AuthBearer(),
    response={200: StandingsResponse, 403: ErrorResponse},
)
def get_standings(request):
    viewer = viewer_for(request.user)
    if not viewer.can_view:
        return 403, ErrorResponse(detail=VIEW_FORBIDDEN)
    return standings_list(request.user, viewer)
