"""GET /standings/agreements - every agreement that holds."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import endpoint
from intel.endpoints.standings.schemas import StandingAgreementsResponse
from intel.standings.access import VIEW_FORBIDDEN, viewer_for
from intel.standings.page import agreements_list


@endpoint(
    "get",
    "/agreements",
    summary="Every agreement that holds and this pilot may see",
    auth=AuthBearer(),
    response={200: StandingAgreementsResponse, 403: ErrorResponse},
)
def get_standing_agreements(request):
    viewer = viewer_for(request.user)
    if not viewer.can_view:
        return 403, ErrorResponse(detail=VIEW_FORBIDDEN)
    return {"agreements": agreements_list(viewer)}
