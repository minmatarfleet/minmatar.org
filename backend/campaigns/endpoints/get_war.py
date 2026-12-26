"""One endpoint: see the function below."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthOptional

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.public import _get, _may_read_public
from campaigns.services import battle_views


@router.get(
    "/{slug}/war",
    response={200: schemas.CampaignWarOut, 403: ErrorResponse, 404: None},
    auth=AuthOptional(),
)
def get_campaign_war(request, slug: str):
    """The war's totals by side: every kill in the campaign's scope and
    every added battle report, one of our pilots on it or not."""
    campaign = _get(request, slug)
    denied = _may_read_public(request, campaign)
    if denied:
        return denied
    return battle_views.war(campaign, request.user)
