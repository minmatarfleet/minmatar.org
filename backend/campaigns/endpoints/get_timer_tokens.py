"""One endpoint: see the function below. Timer API tokens are in
``campaigns.services.timer_tokens``."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _can_manage, _denied
from campaigns.services import disclosure, timer_tokens


@router.get(
    "/{slug}/timer-tokens",
    response={
        200: list[schemas.CampaignTimerTokenOut],
        403: ErrorResponse,
    },
    auth=AuthBearer(),
)
def get_timer_tokens(request, slug: str):
    """The campaign's timer API tokens, live ones first."""
    campaign = disclosure.campaign_or_404(request.user, slug)
    if not _can_manage(request.user, campaign):
        return _denied(request.user)
    return timer_tokens.token_rows(campaign)
