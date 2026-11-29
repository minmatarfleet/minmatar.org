"""Shared by the campaign news endpoints: the posts attached to a campaign
and the one pinned first.

Managers and holders of the ``campaigns.content`` feature (Thinkspeak)
attach a published post, take one off, and pin one to the top of the
Overview. Attaching here works on a campaign of any status, unlike the post
editor's campaign field, which only offers scheduled and active ones.
"""

from __future__ import annotations

from django.shortcuts import get_object_or_404

from app.errors import ErrorResponse
from campaigns.endpoints import schemas
from campaigns.endpoints.manage import _can_manage
from campaigns.models import Campaign

from groups.helpers.feature_access import can_use_feature
from posts.models import EvePost
from posts.router import _visible_posts_q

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


def visible_posts(user):
    """Posts this curator may read: members-only group posts stay with
    their group's members, as on the posts list."""
    return EvePost.objects.filter(_visible_posts_q(user))


def content_out(campaign: Campaign, user) -> dict:
    attached = EvePost.objects.filter(campaign=campaign).order_by(
        "-date_posted"
    )
    candidates = (
        visible_posts(user)
        .filter(campaign__isnull=True, state="published")
        .order_by("-date_posted")[:CANDIDATES]
    )
    return {
        "pinned_post_id": campaign.pinned_post_id,
        "attached": [_row(post) for post in attached],
        "candidates": [_row(post) for post in candidates],
    }
