"""A campaign's news: the posts attached to it, and the one pinned first.

Managers and holders of the ``campaigns.content`` feature (Thinkspeak)
attach a published post, take one off, and pin one to the top of the
Overview. Attaching here works on a campaign of any status, unlike the post
editor's campaign field, which only offers scheduled and active ones.
"""

from __future__ import annotations

from django.shortcuts import get_object_or_404

from app.errors import ErrorResponse
from authentication import AuthBearer
from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _can_manage
from campaigns.models import Campaign

# Route order matters: "/{slug}/content/pin" is registered before
# "/{slug}/content/{post_id}", or the id route would swallow "pin".
from groups.helpers.feature_access import can_use_feature
from posts.models import EvePost

CONTENT_FEATURE = "campaigns.content"
CANDIDATES = 50

RESPONSE = {
    200: schemas.CampaignContentOut,
    400: ErrorResponse,
    403: ErrorResponse,
    404: None,
}


def can_manage_content(user, campaign: Campaign) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    return _can_manage(user, campaign) or can_use_feature(
        user, CONTENT_FEATURE
    )


def _campaign(request, slug: str):
    campaign = get_object_or_404(Campaign, slug=slug)
    if not can_manage_content(request.user, campaign):
        return campaign, (
            403,
            {"detail": "feature_denied", "feature": CONTENT_FEATURE},
        )
    return campaign, None


def _row(post: EvePost) -> dict:
    return {
        "post_id": post.id,
        "title": post.title,
        "state": post.state,
        "date_posted": post.date_posted,
    }


def content_out(campaign: Campaign) -> dict:
    attached = EvePost.objects.filter(campaign=campaign).order_by(
        "-date_posted"
    )
    candidates = EvePost.objects.filter(
        campaign__isnull=True, state="published"
    ).order_by("-date_posted")[:CANDIDATES]
    return {
        "pinned_post_id": campaign.pinned_post_id,
        "attached": [_row(post) for post in attached],
        "candidates": [_row(post) for post in candidates],
    }


@router.get("/{slug}/content", response=RESPONSE, auth=AuthBearer())
def get_content(request, slug: str):
    """The campaign's posts, the pin, and posts that could be attached."""
    campaign, denied = _campaign(request, slug)
    if denied:
        return denied
    return content_out(campaign)


@router.post("/{slug}/content", response=RESPONSE, auth=AuthBearer())
def attach_content(
    request, slug: str, payload: schemas.CampaignContentRequest
):
    """Attach a published post to the campaign."""
    campaign, denied = _campaign(request, slug)
    if denied:
        return denied
    post = EvePost.objects.filter(id=payload.post_id).first()
    if not post or post.state != "published":
        return 400, ErrorResponse.new("Only a published post can be attached")
    if post.campaign_id and post.campaign_id != campaign.id:
        return 400, ErrorResponse.new("That post belongs to another campaign")
    post.campaign = campaign
    post.save(update_fields=["campaign"])
    return content_out(campaign)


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
    return content_out(campaign)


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
    return content_out(campaign)
