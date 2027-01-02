"""GET /standings/coalitions/options?ids=1,2 - what the form offers."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import endpoint
from intel.endpoints.standings.schemas import CoalitionOptionsResponse
from intel.standings.access import EDIT_FORBIDDEN, viewer_for
from intel.standings.coalitions import MAX_ALLIANCES, options


@endpoint(
    "get",
    "/coalitions/options",
    summary="Alliances to add to a coalition, with these picked so far",
    auth=AuthBearer(),
    response={200: CoalitionOptionsResponse, 403: ErrorResponse},
)
def get_coalition_options(request, ids: str = ""):
    viewer = viewer_for(request.user)
    if not viewer.can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    picked = [int(i) for i in ids.split(",") if i.isascii() and i.isdigit()]
    return options(viewer, picked[:MAX_ALLIANCES])
