"""One endpoint: see the function below."""

from __future__ import annotations

from django.shortcuts import get_object_or_404

from app.errors import ErrorResponse
from authentication import AuthBearer

from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _denied
from campaigns.endpoints.public import _get
from campaigns.models import BattleSource, CampaignBattle
from campaigns.services import battle_reports, battle_views


@router.delete(
    "/{slug}/battles/{battle_id}",
    response={204: None, 403: ErrorResponse, 404: None},
    auth=AuthBearer(),
)
def delete_campaign_battle_report(request, slug: str, battle_id: int):
    """Take an added battle report off. Feed battles can't be removed."""
    campaign = _get(request, slug)
    if not battle_views.may_add_report(request.user, campaign):
        return _denied(request.user)
    battle = get_object_or_404(
        CampaignBattle,
        id=battle_id,
        campaign=campaign,
        source=BattleSource.REPORT,
    )
    battle_reports.remove_report(battle)
    return 204, None
