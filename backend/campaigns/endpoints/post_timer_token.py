"""One endpoint: see the function below."""

from __future__ import annotations

from django.shortcuts import get_object_or_404

from app.errors import ErrorResponse
from authentication import AuthBearer

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _can_manage, _denied
from campaigns.models import Campaign, CampaignParty
from campaigns.services import timer_tokens


@router.post(
    "/{slug}/timer-tokens",
    response={
        200: schemas.CampaignTimerTokenCreated,
        400: ErrorResponse,
        403: ErrorResponse,
    },
    auth=AuthBearer(),
)
def post_timer_token(
    request, slug: str, payload: schemas.CampaignTimerTokenRequest
):
    """Mint a token for an ally or third party. The response holds the
    token; it is never shown again."""
    campaign = get_object_or_404(Campaign, slug=slug)
    if not _can_manage(request.user, campaign):
        return _denied(request.user)
    party = CampaignParty.objects.filter(
        id=payload.party_id, campaign=campaign
    ).first()
    if party is None:
        return 400, ErrorResponse(detail="Pick one of the campaign's parties.")
    try:
        row, token = timer_tokens.mint(
            campaign, party, request.user, payload.label
        )
    except timer_tokens.TokenError as error:
        return 400, ErrorResponse(detail=str(error))
    out = next(
        item
        for item in timer_tokens.token_rows(campaign)
        if item["id"] == row.id
    )
    return {"token": token, "row": out}
