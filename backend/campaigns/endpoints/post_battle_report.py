"""One endpoint: see the function below."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _denied
from campaigns.endpoints.public import _get
from campaigns.services import battle_reports, battle_views


@router.post(
    "/{slug}/battles/reports",
    response={
        200: schemas.CampaignBattleOut,
        400: ErrorResponse,
        403: ErrorResponse,
        404: None,
    },
    auth=AuthBearer(),
)
def post_campaign_battle_report(
    request, slug: str, payload: schemas.CampaignBattleReportRequest
):
    """Add a br.evetools or zKillboard related battle report. Its kills are
    pulled from zKillboard in the background and count toward the war."""
    campaign = _get(request, slug)
    if not battle_views.may_add_report(request.user, campaign):
        return _denied(request.user)
    try:
        battle = battle_reports.add_report(campaign, payload.url, request.user)
    except battle_reports.ReportError as error:
        return 400, {"detail": str(error)}
    return battle_views.battle_rows_for([battle], campaign, request.user)[0]
