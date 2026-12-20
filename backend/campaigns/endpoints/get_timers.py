"""One endpoint: see the function below."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthOptional

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.post_timer import TimerTokenAuth
from campaigns.endpoints.public import _get, _may_read
from campaigns.models import CampaignTimerToken
from campaigns.services import disclosure, timer_tokens, timers
from campaigns.services.discord_reports import REPORTING_STATUSES


@router.get(
    "/{slug}/timers",
    response={
        200: list[schemas.CampaignTimerOut],
        403: ErrorResponse,
        404: None,
        429: ErrorResponse,
    },
    # A campaign timer token first, so its mtt_ bearer never reaches the
    # pilot JWT check; then a pilot's login, or no login at all.
    auth=[TimerTokenAuth(), AuthOptional()],
    description=(
        "The campaign timerboard: upcoming soonest first, then done. "
        "Parties outside the alliance may read it with the campaign's "
        "timer API token (Authorization: Bearer mtt_...), "
        f"{timer_tokens.READ_RATE_LIMIT} reads an hour per token."
    ),
)
def get_campaign_timers(request, slug: str):
    """The campaign timerboard: upcoming soonest first, then done."""
    if isinstance(request.auth, CampaignTimerToken):
        return _token_timers(request.auth, slug)
    campaign = _get(request, slug)
    denied = _may_read(request, campaign, scope="timers")
    if denied:
        return denied
    return timers.campaign_timers(campaign)


def _token_timers(token: CampaignTimerToken, slug: str):
    """Every timer on the token's own campaign, under the same rules as
    sending one: its campaign only, while it takes timers. On an undisclosed
    campaign the party reads the board only when the managers share timers
    with coordinators, as its coordinators do."""
    campaign = token.campaign
    if campaign.slug != slug:
        return 403, ErrorResponse(
            detail="This token is for a different campaign."
        )
    if timer_tokens.rate_limited(token, read=True):
        return 429, ErrorResponse(
            detail=f"Too many requests: {timer_tokens.READ_RATE_LIMIT} "
            "reads an hour per token. Try again later."
        )
    timer_tokens.touch(token)
    if campaign.status not in REPORTING_STATUSES or not campaign.features.get(
        "timers"
    ):
        return 403, ErrorResponse(
            detail="This campaign isn't taking timers right now."
        )
    if campaign.undisclosed and not disclosure.coordinator_may(
        campaign, "timers"
    ):
        return 403, ErrorResponse(
            detail="This campaign's timers aren't shared with other parties."
        )
    return timers.campaign_timers(campaign)
