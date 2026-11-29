"""One endpoint: see the function below."""

from __future__ import annotations

from authentication import AuthBearer
from campaigns.endpoints.base import router
from campaigns.endpoints.content_helpers import (
    RESPONSE,
    _campaign,
    content_out,
)
from posts.models import EvePost


@router.delete(
    "/{slug}/content/{post_id}", response=RESPONSE, auth=AuthBearer()
)
def detach_content(request, slug: str, post_id: int):
    """Take a post off the campaign; a pinned one is unpinned too."""
    campaign, denied = _campaign(request, slug)
    if denied:
        return denied
    EvePost.objects.filter(id=post_id, campaign=campaign).update(campaign=None)
    if campaign.pinned_post_id == post_id:
        campaign.pinned_post = None
        campaign.save(update_fields=["pinned_post"])
    return content_out(campaign, request.user)
