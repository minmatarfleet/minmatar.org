"""One endpoint: see the function below."""

from __future__ import annotations

from django.shortcuts import get_object_or_404

from app.errors import ErrorResponse
from authentication import AuthBearer

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _can_manage, _denied
from campaigns.models import CampaignTimerToken
from campaigns.services import disclosure, timer_tokens


@router.delete(
    "/{slug}/timer-tokens/{token_id}",
    response={200: schemas.CampaignTimerTokenOut, 403: ErrorResponse},
    auth=AuthBearer(),
)
def delete_timer_token(request, slug: str, token_id: int):
    """Revoke a token. Its timers stay on the board, still marked as the
    party's."""
    campaign = disclosure.campaign_or_404(request.user, slug)
    if not _can_manage(request.user, campaign):
        return _denied(request.user)
    row = get_object_or_404(CampaignTimerToken, id=token_id, campaign=campaign)
    timer_tokens.revoke(row, request.user)
    return next(
        item
        for item in timer_tokens.token_rows(campaign)
        if item["id"] == row.id
    )
