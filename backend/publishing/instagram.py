"""Instagram: link the account (Unified login), post single images and
carousels.

Meta apps made since late 2026 only offer the Instagram API with Unified
login: Facebook Login for Business with a configuration (`config_id`), on
`graph.facebook.com`. The configuration holds the permissions, so the
sign-in sends no scopes. The code comes back as a business system user
token owned by the business portfolio; it lasts as long as the
configuration says (usually forever) and has no refresh, so the weekly task
only checks it still reads the account. No Facebook Page is needed.

Instagram fetches each JPEG itself, from a one-hour signed B2 link. A post
is made in two steps: containers (one per image, plus a carousel
container), then `media_publish`. The container ids are saved on the
`InstagramPost` before publishing, and `publish` checks the container's
status first, so a retry never posts twice. Containers expire after 24
hours: an older set is thrown away and made again.

The API can't delete a post: a bad one is deleted in the Instagram app.
"""

from __future__ import annotations

from datetime import timedelta
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.utils import timezone

from publishing import credentials
from publishing.crypto import EncryptionNotConfigured
from publishing.models import InstagramPost, Platform

DIALOG = "https://www.facebook.com"
GRAPH = "https://graph.facebook.com"
# What a configuration made for publishing grants (recorded, not sent).
SCOPES = ("instagram_basic", "instagram_content_publish")
INSIGHT_METRICS = ("views", "reach", "saved")
TIMEOUT = 30
CONTAINER_LIFETIME = timedelta(hours=23)
# The weekly check warns this long before a sign-in with an end date ends.
EXPIRY_WARNING = timedelta(days=14)


class InstagramError(Exception):
    def __init__(self, message: str, *, retry: bool = False, code: int = 0):
        super().__init__(message)
        self.retry = retry
        self.code = code  # the Graph API's error code, 0 when it gave none


def http(method: str, url: str, **kwargs) -> requests.Response:
    """The one door to Instagram (tests replace it)."""
    timeout = kwargs.pop("timeout", TIMEOUT)
    return requests.request(method, url, timeout=timeout, **kwargs)


def configured() -> bool:
    return bool(
        settings.INSTAGRAM_APP_ID
        and settings.INSTAGRAM_APP_SECRET
        and settings.INSTAGRAM_CONFIG_ID
    )


def redirect_url() -> str:
    return settings.PUBLISHING_INSTAGRAM_REDIRECT_URL


def _versioned(path: str) -> str:
    return f"{GRAPH}/{settings.INSTAGRAM_GRAPH_VERSION}{path}"


def authorize_url(state: str) -> str:
    params = {
        "client_id": settings.INSTAGRAM_APP_ID,
        "config_id": settings.INSTAGRAM_CONFIG_ID,
        "redirect_uri": redirect_url(),
        "response_type": "code",
        "state": state,
    }
    return (
        f"{DIALOG}/{settings.INSTAGRAM_GRAPH_VERSION}/dialog/oauth?"
        f"{urlencode(params)}"
    )


def _reason(reply: requests.Response) -> str:
    try:
        body = reply.json()
    except ValueError:
        return f"HTTP {reply.status_code}"
    error = body.get("error")
    if isinstance(error, dict):
        return error.get("message") or f"HTTP {reply.status_code}"
    return body.get("error_message") or error or f"HTTP {reply.status_code}"


def _code(reply: requests.Response) -> int:
    try:
        error = reply.json().get("error")
    except ValueError:
        return 0
    return int(error.get("code") or 0) if isinstance(error, dict) else 0


def _call(method: str, url: str, **kwargs) -> dict:
    try:
        reply = http(method, url, **kwargs)
    except requests.RequestException as e:
        raise InstagramError("Instagram is unreachable", retry=True) from e
    if reply.status_code >= 400:
        raise InstagramError(
            f"Instagram refused ({_reason(reply)})",
            retry=reply.status_code >= 500 or reply.status_code == 429,
            code=_code(reply),
        )
    try:
        return reply.json()
    except ValueError as e:
        raise InstagramError(
            "Instagram sent an answer that isn't JSON", retry=True
        ) from e


def _expiry(body: dict):
    """When the token ends, or None for one that doesn't (expires_in 0 or
    missing)."""
    seconds = int(body.get("expires_in") or 0)
    if seconds <= 0:
        return None
    return timezone.now() + timedelta(seconds=seconds)


def link(code: str, user):
    """Exchange the sign-in code for the token and store the one Instagram
    account it was given."""
    body = _call(
        "GET",
        _versioned("/oauth/access_token"),
        params={
            "client_id": settings.INSTAGRAM_APP_ID,
            "client_secret": settings.INSTAGRAM_APP_SECRET,
            "redirect_uri": redirect_url(),
            "code": code,
        },
    )
    token = body["access_token"]
    expires_at = _expiry(body)
    if expires_at and expires_at - timezone.now() < EXPIRY_WARNING:
        # A configuration set to "User access token" gives one that ends
        # within hours: posting would fail soon after linking.
        raise InstagramError(
            "The sign-in gave a short-lived token; set the configuration's "
            "token type to System-user access token"
        )
    accounts = _call(
        "GET",
        _versioned("/me/assigned_instagram_accounts"),
        params={"fields": "id,username", "limit": 100},
        headers=_auth(token),
    ).get("data", [])
    if not accounts:
        raise InstagramError(
            "The sign-in gave no Instagram account; choose the alliance "
            "account when Meta asks"
        )
    if len(accounts) > 1:
        raise InstagramError(
            f"The sign-in gave {len(accounts)} Instagram accounts; choose "
            "only the alliance account"
        )
    account = accounts[0]
    return credentials.save(
        Platform.INSTAGRAM,
        account_id=str(account["id"]),
        account_name=account.get("username", ""),
        access=token,
        expires_at=expires_at,
        scopes=list(SCOPES),
        user=user,
    )


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _account(account_id: str, token: str) -> dict:
    return _call(
        "GET",
        _versioned(f"/{account_id}"),
        params={"fields": "id,username"},
        headers=_auth(token),
    )


def _token():
    credential = credentials.get(Platform.INSTAGRAM)
    if (
        credential.token_expires_at
        and credential.token_expires_at <= timezone.now()
    ):
        raise credentials.NotLinked(
            "The Instagram sign-in expired; link it again"
        )
    return credential, credentials.access_token(credential)


def check_token() -> None:
    """Weekly: the token still reads the account, and doesn't end within
    two weeks. A system user token can't be refreshed, only linked again."""
    credential, token = _token()
    try:
        _account(credential.account_id, token)
        ends = credential.token_expires_at
        if ends and ends - timezone.now() < EXPIRY_WARNING:
            raise InstagramError(
                f"The Instagram sign-in ends on {ends:%Y-%m-%d}"
            )
    except InstagramError as e:
        credentials.mark_error(credential, str(e))
        raise
    credentials.mark_ok(credential)


def test_connection() -> str:
    try:
        credential, token = _token()
        account = _account(credential.account_id, token)
    except (InstagramError, credentials.NotLinked) as e:
        return str(e)
    except EncryptionNotConfigured as e:
        return str(e)
    if str(account.get("id")) != credential.account_id:
        return "The token now reads a different account; link it again"
    credentials.mark_ok(credential)
    return ""


# Posting ------------------------------------------------------------------


def _container_state(container_id: str, token: str) -> str:
    body = _call(
        "GET",
        _versioned(f"/{container_id}"),
        params={"fields": "status_code"},
        headers=_auth(token),
    )
    return body.get("status_code", "")


def make_containers(post: InstagramPost, images: list[dict]) -> None:
    """One container per image (plus the carousel's), saved on the post.

    `images` is [{"url", "alt_text"}] in order."""
    credential, token = _token()
    account = credential.account_id
    carousel = len(images) > 1
    ids = []
    for image in images:
        data = {"image_url": image["url"]}
        if image.get("alt_text"):
            data["alt_text"] = image["alt_text"]
        if carousel:
            data["is_carousel_item"] = "true"
        else:
            data["caption"] = post.caption
        body = _call(
            "POST",
            _versioned(f"/{account}/media"),
            data=data,
            headers=_auth(token),
        )
        ids.append(body["id"])
    parent = ""
    if carousel:
        body = _call(
            "POST",
            _versioned(f"/{account}/media"),
            data={
                "media_type": "CAROUSEL",
                "children": ",".join(ids),
                "caption": post.caption,
            },
            headers=_auth(token),
        )
        parent = body["id"]
    post.container_ids = ids
    post.carousel_container_id = parent
    post.containers_created_at = timezone.now()
    post.save(
        update_fields=[
            "container_ids",
            "carousel_container_id",
            "containers_created_at",
            "updated_at",
        ]
    )


def make_reel_container(post: InstagramPost, video_url: str) -> None:
    """One REELS container from the video's link, shared to the feed too.
    Instagram fetches the file itself; publish_container waits for it."""
    credential, token = _token()
    body = _call(
        "POST",
        _versioned(f"/{credential.account_id}/media"),
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": post.caption,
            "share_to_feed": "true",
        },
        headers=_auth(token),
    )
    post.container_ids = [body["id"]]
    post.carousel_container_id = ""
    post.containers_created_at = timezone.now()
    post.save(
        update_fields=[
            "container_ids",
            "carousel_container_id",
            "containers_created_at",
            "updated_at",
        ]
    )


def publish_container(post: InstagramPost) -> str:
    """Publish the saved container once. Returns the state:
    "published", "waiting" (Instagram is still fetching), or "expired"
    (make new containers)."""
    credential, token = _token()
    creation_id = post.carousel_container_id or (post.container_ids or [""])[0]
    if not creation_id:
        return "expired"
    old = bool(
        post.containers_created_at
        and timezone.now() - post.containers_created_at > CONTAINER_LIFETIME
    )
    # Ask first, whatever the age: a publish that went through but whose
    # answer was lost must never be posted again from new containers.
    try:
        state = _container_state(creation_id, token)
    except InstagramError:
        if old:
            return "expired"
        raise
    if state == "PUBLISHED":
        # An earlier attempt published it and stopped before saving.
        _record_published(post, _find_recent_media(credential, token, post))
        return "published"
    if state == "EXPIRED" or old:
        return "expired"
    if state == "ERROR":
        raise InstagramError("Instagram couldn't read the image or video")
    if state != "FINISHED":
        return "waiting"
    body = _call(
        "POST",
        _versioned(f"/{credential.account_id}/media_publish"),
        data={"creation_id": creation_id},
        headers=_auth(token),
    )
    _record_published(post, body["id"])
    return "published"


def _find_recent_media(credential, token, post: InstagramPost) -> str:
    body = _call(
        "GET",
        _versioned(f"/{credential.account_id}/media"),
        params={"fields": "id,caption", "limit": 10},
        headers=_auth(token),
    )
    for media in body.get("data", []):
        if (media.get("caption") or "").strip() == post.caption.strip():
            return media["id"]
    return ""


def _record_published(post: InstagramPost, media_id: str) -> None:
    post.media_id = media_id
    post.published_at = timezone.now()
    if media_id:
        try:
            _, token = _token()
            body = _call(
                "GET",
                _versioned(f"/{media_id}"),
                params={"fields": "permalink"},
                headers=_auth(token),
            )
            post.permalink = body.get("permalink", "")
        except InstagramError:
            post.permalink = ""
    post.save(
        update_fields=["media_id", "published_at", "permalink", "updated_at"]
    )


# Stats --------------------------------------------------------------------


def read_counts(media_id: str) -> dict:
    """like_count and comments_count, which instagram_basic allows."""
    _, token = _token()
    return _call(
        "GET",
        _versioned(f"/{media_id}"),
        params={"fields": "like_count,comments_count"},
        headers=_auth(token),
    )


def read_insights(media_id: str) -> dict[str, int]:
    """views, reach and saved, whichever Instagram has. Needs
    instagram_manage_insights in the Unified login configuration."""
    _, token = _token()
    body = _call(
        "GET",
        _versioned(f"/{media_id}/insights"),
        params={"metric": ",".join(INSIGHT_METRICS)},
        headers=_auth(token),
    )
    out = {}
    for metric in body.get("data") or []:
        values = metric.get("values") or []
        if values and values[0].get("value") is not None:
            out[metric["name"]] = values[0]["value"]
    return out
