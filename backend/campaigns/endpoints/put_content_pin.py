"""One endpoint: see the function below."""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.content_helpers import (
    RESPONSE,
    _campaign,
    content_out,
)
from posts.models import EvePost


@router.put("/{slug}/content/pin", response=RESPONSE, auth=AuthBearer())
def pin_content(request, slug: str, payload: schemas.CampaignPinRequest):
    """Pin one of the campaign's posts first, or unpin with no post."""
    campaign, denied = _campaign(request, slug)
    if denied:
        return denied
    if (
        payload.post_id is not None
        and not EvePost.objects.filter(
            id=payload.post_id, campaign=campaign
        ).exists()
    ):
        return 400, ErrorResponse.new("Attach the post before pinning it")
    campaign.pinned_post_id = payload.post_id
    campaign.save(update_fields=["pinned_post"])
    return content_out(campaign, request.user)
