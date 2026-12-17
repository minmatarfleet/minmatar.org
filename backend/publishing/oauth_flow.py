"""Linking YouTube, Instagram and TikTok by signing in on their own pages.

The setup page sends the browser to /api/publishing/connect/<platform>
with the pilot's token; the platform sends it back to the callback, which
stores the credential encrypted and returns to the setup page.
"""

from __future__ import annotations

import logging
import secrets

from django.contrib.auth.models import User

from app.links import site_url
from groups.helpers.feature_access import can_use_feature
from publishing import instagram, tiktok, youtube
from publishing.credentials import NotLinked
from publishing.crypto import EncryptionNotConfigured
from publishing.models import Platform
from publishing.service import SETUP_PATH
from users.redirects import oauth_redirect

logger = logging.getLogger(__name__)

STATE_KEY = "publishing_oauth_state"
PLATFORM_KEY = "publishing_oauth_platform"
USER_KEY = "publishing_oauth_user"
APPROVE = "publishing.approve"


def setup_url(**query) -> str:
    url = site_url(SETUP_PATH)
    if query:
        url += "?" + "&".join(f"{k}={v}" for k, v in query.items())
    return url


def begin(request, platform: str, user) -> str:
    """The platform's sign-in URL; remembers who asked in the session."""
    if platform not in Platform.values:
        raise ValueError("unknown_platform")
    if platform == Platform.INSTAGRAM and not instagram.configured():
        raise ValueError("instagram_app_not_set")
    if platform == Platform.TIKTOK and not tiktok.configured():
        raise ValueError("tiktok_app_not_set")
    state = secrets.token_urlsafe(24)
    request.session[STATE_KEY] = state
    request.session[PLATFORM_KEY] = platform
    request.session[USER_KEY] = user.pk
    request.session.modified = True
    if platform == Platform.YOUTUBE:
        return youtube.authorize_url(state)
    if platform == Platform.TIKTOK:
        return tiktok.authorize_url(state)
    return instagram.authorize_url(state)


def finish(request, platform: str, code, state, error):
    expected = request.session.pop(STATE_KEY, None)
    asked = request.session.pop(PLATFORM_KEY, None)
    user_id = request.session.pop(USER_KEY, None)
    request.session.modified = True

    def back(**query):
        return oauth_redirect(setup_url(**query))

    if error:
        return back(error="denied" if "denied" in error else "oauth_error")
    if not code or not expected or state != expected or asked != platform:
        return back(error="state_mismatch")
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if user is None or not can_use_feature(user, APPROVE):
        return back(error="not_allowed")
    try:
        if platform == Platform.YOUTUBE:
            youtube.link(code, user)
        elif platform == Platform.TIKTOK:
            tiktok.link(code, user)
        else:
            instagram.link(code, user)
    except (
        youtube.YouTubeError,
        instagram.InstagramError,
        tiktok.TikTokError,
        EncryptionNotConfigured,
        NotLinked,
    ) as e:
        logger.warning("Publishing link failed for %s: %s", platform, e)
        return back(error="link_failed", platform=platform)
    return back(connected=platform)
