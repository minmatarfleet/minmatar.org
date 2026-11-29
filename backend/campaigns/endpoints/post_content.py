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
    visible_posts,
)


@router.post("/{slug}/content", response=RESPONSE, auth=AuthBearer())
def attach_content(
    request, slug: str, payload: schemas.CampaignContentRequest
):
    """Attach a published post to the campaign."""
    campaign, denied = _campaign(request, slug)
    if denied:
        return denied
    post = visible_posts(request.user).filter(id=payload.post_id).first()
    if not post or post.state != "published":
        return 400, ErrorResponse.new("Only a published post can be attached")
    if post.campaign_id and post.campaign_id != campaign.id:
        return 400, ErrorResponse.new("That post belongs to another campaign")
    post.campaign = campaign
    post.save(update_fields=["campaign"])
    return content_out(campaign, request.user)
