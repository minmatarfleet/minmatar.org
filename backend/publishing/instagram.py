"""Instagram: link the account (Instagram Login), post single images and
carousels, keep the 60-day token fresh.

The Instagram API with Instagram Login (`graph.instagram.com`) needs no
Facebook Page. Instagram fetches each JPEG itself, from a one-hour signed
B2 link. A post is made in two steps: containers (one per image, plus a
carousel container), then `media_publish`. The container ids are saved on
the `InstagramPost` before publishing, and `publish` checks the container's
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

AUTHORIZE_URL = "https://www.instagram.com/oauth/authorize"
TOKEN_URL = "https://api.instagram.com/oauth/access_token"
GRAPH = "https://graph.instagram.com"
SCOPES = ("instagram_business_basic", "instagram_business_content_publish")
TIMEOUT = 30
CONTAINER_LIFETIME = timedelta(hours=23)


class InstagramError(Exception):
    def __init__(self, message: str, *, retry: bool = False):
        super().__init__(message)
        self.retry = retry


def http(method: str, url: str, **kwargs) -> requests.Response:
    """The one door to Instagram (tests replace it)."""
    timeout = kwargs.pop("timeout", TIMEOUT)
    return requests.request(method, url, timeout=timeout, **kwargs)


def configured() -> bool:
    return bool(settings.INSTAGRAM_APP_ID and settings.INSTAGRAM_APP_SECRET)


def redirect_url() -> str:
    return settings.PUBLISHING_INSTAGRAM_REDIRECT_URL


def _versioned(path: str) -> str:
    return f"{GRAPH}/{settings.INSTAGRAM_GRAPH_VERSION}{path}"


def authorize_url(state: str) -> str:
    params = {
        "client_id": settings.INSTAGRAM_APP_ID,
        "redirect_uri": redirect_url(),
        "response_type": "code",
        "scope": ",".join(SCOPES),
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def _reason(reply: requests.Response) -> str:
    try:
        body = reply.json()
    except ValueError:
        return f"HTTP {reply.status_code}"
    error = body.get("error")
    if isinstance(error, dict):
        return error.get("message") or f"HTTP {reply.status_code}"
    return body.get("error_message") or error or f"HTTP {reply.status_code}"


def _call(method: str, url: str, **kwargs) -> dict:
    try:
        reply = http(method, url, **kwargs)
    except requests.RequestException as e:
        raise InstagramError("Instagram is unreachable", retry=True) from e
    if reply.status_code >= 400:
        raise InstagramError(
            f"Instagram refused ({_reason(reply)})",
            retry=reply.status_code >= 500 or reply.status_code == 429,
        )
    return reply.json()


def _expiry(body: dict):
    seconds = int(body.get("expires_in") or 60 * 24 * 3600)
    return timezone.now() + timedelta(seconds=seconds)


def link(code: str, user):
    """Exchange the sign-in code for a long-lived token and store it."""
    short = _call(
        "POST",
        TOKEN_URL,
        data={
            "client_id": settings.INSTAGRAM_APP_ID,
            "client_secret": settings.INSTAGRAM_APP_SECRET,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_url(),
            "code": code,
        },
    )
    granted = short.get("permissions") or []
    if isinstance(granted, str):
        granted = granted.split(",")
    if granted and any(s not in granted for s in SCOPES):
        raise InstagramError("Allow every permission Instagram asks for")
    long_lived = _call(
        "GET",
        f"{GRAPH}/access_token",
        params={
            "grant_type": "ig_exchange_token",
            "client_secret": settings.INSTAGRAM_APP_SECRET,
            "access_token": short["access_token"],
        },
    )
    token = long_lived["access_token"]
    me = _me(token)
    return credentials.save(
        Platform.INSTAGRAM,
        account_id=str(me.get("user_id") or me.get("id")),
        account_name=me.get("username", ""),
        access=token,
        expires_at=_expiry(long_lived),
        scopes=list(granted or SCOPES),
        user=user,
    )


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _me(token: str) -> dict:
    return _call(
        "GET",
        _versioned("/me"),
        params={"fields": "user_id,username"},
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


def refresh_token() -> None:
    """Extend the 60-day token. Run weekly; Instagram refuses a refresh in
    the token's first day."""
    credential, token = _token()
    try:
        body = _call(
            "GET",
            f"{GRAPH}/refresh_access_token",
            params={"grant_type": "ig_refresh_token", "access_token": token},
        )
    except InstagramError as e:
        credentials.mark_error(credential, str(e))
        raise
    credentials.store_access(credential, body["access_token"], _expiry(body))
    credentials.mark_ok(credential)


def test_connection() -> str:
    try:
        credential, token = _token()
        me = _me(token)
    except (InstagramError, credentials.NotLinked) as e:
        return str(e)
    except EncryptionNotConfigured as e:
        return str(e)
    if str(me.get("user_id") or me.get("id")) != credential.account_id:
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
        raise InstagramError("Instagram couldn't read an image")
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
