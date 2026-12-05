"""One endpoint: see the function below."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthOptional

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.public import _clamp, _get, _may_read_public
from campaigns.services import battle_views


@router.get(
    "/{slug}/battles",
    response={
        200: list[schemas.CampaignBattleOut],
        403: ErrorResponse,
        404: None,
    },
    auth=AuthOptional(),
)
def get_campaign_battles(request, slug: str, limit: int = 50):
    """The campaign's battles, newest first: fights found in the killfeed
    and battle reports coordinators added."""
    campaign = _get(request, slug)
    denied = _may_read_public(request, campaign)
    if denied:
        return denied
    return battle_views.battle_rows(campaign, request.user, _clamp(limit))
