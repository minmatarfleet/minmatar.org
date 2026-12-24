"""POST /standings/campaign - start from a campaign's sides."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from intel.endpoints.standings.common import endpoint
from intel.endpoints.standings.schemas import (
    CampaignStandingsRequest,
    CampaignStandingsResponse,
)
from intel.standings.access import EDIT_FORBIDDEN, viewer_for
from intel.standings.campaign import add_standings, starting_campaign


@endpoint(
    "post",
    "/campaign",
    summary="Add the groups on a campaign's sides",
    auth=AuthBearer(),
    response={
        200: CampaignStandingsResponse,
        400: ErrorResponse,
        403: ErrorResponse,
    },
)
def post_campaign_standings(request, payload: CampaignStandingsRequest):
    if not viewer_for(request.user).can_edit:
        return 403, ErrorResponse(detail=EDIT_FORBIDDEN)
    campaign = starting_campaign()
    if campaign is None or campaign["id"] != payload.campaign_id:
        return 400, ErrorResponse(
            detail="The campaign has changed. Load the page again."
        )
    return {"added": add_standings(campaign["groups"], request.user)}
