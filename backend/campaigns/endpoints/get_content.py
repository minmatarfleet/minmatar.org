"""One endpoint: see the function below."""

from __future__ import annotations

from authentication import AuthBearer
from campaigns.endpoints.base import router
from campaigns.endpoints.content_helpers import (
    RESPONSE,
    _campaign,
    content_out,
)


@router.get("/{slug}/content", response=RESPONSE, auth=AuthBearer())
def get_content(request, slug: str):
    """The campaign's posts, the pin, and posts that could be attached."""
    campaign, denied = _campaign(request, slug)
    if denied:
        return denied
    return content_out(campaign, request.user)
