"""Shared by the campaign news endpoints: the posts attached to a campaign
and the one pinned first.

Managers and holders of the ``campaigns.content`` feature (Thinkspeak)
attach a published post, take one off, and pin one to the top of the
Overview. Attaching here works on a campaign of any status, unlike the post
editor's campaign field, which only offers scheduled and active ones.
"""

from __future__ import annotations

from django.http import Http404

from app.errors import ErrorResponse
from campaigns.endpoints import schemas
from campaigns.endpoints.manage import _can_manage
from campaigns.endpoints.public import _get, _may_read
from campaigns.models import Campaign

from groups.helpers.feature_access import can_use_feature, feature_denied_body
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
    """The campaign at ``slug`` if this viewer may curate its news.

    Managers curate any campaign they manage. A Thinkspeak curator only gets
    campaigns they can already read: drafts and undisclosed campaigns stay
    hidden (404), so attaching a post never spells an undisclosed
    campaign's slug onto a public post.
    """
    user = request.user
    try:
        campaign = _get(request, slug)
    except Http404:
        # A manager curates their own draft too.
        campaign = Campaign.objects.filter(slug=slug).first()
        if campaign is None or not _can_manage(user, campaign):
            raise
    if _can_manage(user, campaign):
        return campaign, None
    if not can_manage_content(user, campaign):
        return campaign, (
            403,
            feature_denied_body(user, CONTENT_FEATURE),
        )
    if campaign.undisclosed:
        raise Http404
    denied = _may_read(request, campaign)
    if denied:
        return campaign, denied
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
    attached = (
        visible_posts(user).filter(campaign=campaign).order_by("-date_posted")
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
