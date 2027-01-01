"""YouTube: link the channel for uploads, upload privately, make public.

Uses the creators app's Google OAuth client (a new client can't refresh
tokens issued to the old one). The scopes are `youtube.upload` for the
upload and `youtube.force-ssl` for reading the channel and making a video
public or deleting it: `youtube.upload` alone can't change a video.

The upload is resumable: the session URI and the bytes YouTube confirmed
are saved on the `YouTubePost`, and a retry always continues that session.
`upload_next_chunks` sends at most `budget_seconds` of chunks, read from B2
in ranges, so a file is never held in memory and no task runs long.
"""

from __future__ import annotations

import time
from datetime import timedelta
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.utils import timezone

from publishing import credentials
from publishing.crypto import EncryptionNotConfigured
from publishing.models import Platform, YouTubePost

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
)
# A multiple of 256 KiB, as resumable uploads require.
CHUNK_BYTES = 32 * 1024 * 1024
TIMEOUT = 30
CHUNK_TIMEOUT = 300
GAMING_CATEGORY = "20"
# videos.list takes at most this many ids.
STATS_BATCH = 50


class YouTubeError(Exception):
    def __init__(self, message: str, *, retry: bool = False):
        super().__init__(message)
        self.retry = retry


def http(method: str, url: str, **kwargs) -> requests.Response:
    """The one door to Google (tests replace it)."""
    timeout = kwargs.pop("timeout", TIMEOUT)
    return requests.request(method, url, timeout=timeout, **kwargs)


def redirect_url() -> str:
    return settings.PUBLISHING_YOUTUBE_REDIRECT_URL


def authorize_url(state: str) -> str:
    params = {
        "client_id": getattr(settings, "YOUTUBE_CLIENT_ID", ""),
        "redirect_uri": redirect_url(),
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "state": state,
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def _token_request(data: dict) -> dict:
    try:
        reply = http(
            "POST",
            TOKEN_URL,
            data={
                "client_id": getattr(settings, "YOUTUBE_CLIENT_ID", ""),
                "client_secret": getattr(
                    settings, "YOUTUBE_CLIENT_SECRET", ""
                ),
                **data,
            },
        )
    except requests.RequestException as e:
        raise YouTubeError("Google is unreachable", retry=True) from e
    if reply.status_code != 200:
        raise YouTubeError(
            f"Google refused the sign-in ({_reason(reply)})",
            retry=reply.status_code >= 500 or reply.status_code == 429,
        )
    return reply.json()


def _reason(reply: requests.Response) -> str:
    try:
        body = reply.json()
    except ValueError:
        return f"HTTP {reply.status_code}"
    error = body.get("error")
    if isinstance(error, dict):
        return error.get("message") or f"HTTP {reply.status_code}"
    return body.get("error_description") or error or f"{reply.status_code}"


def link(code: str, user):
    """Exchange the sign-in code and store the channel's credential."""
    tokens = _token_request(
        {
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_url(),
        }
    )
    if not tokens.get("refresh_token"):
        raise YouTubeError(
            "Google sent no refresh token; remove the site's access in your "
            "Google account and connect again"
        )
    granted = (tokens.get("scope") or "").split()
    missing = [s for s in SCOPES if s not in granted]
    if missing:
        raise YouTubeError("Tick every permission Google asks for")
    channel = _mine(tokens["access_token"])
    return credentials.save(
        Platform.YOUTUBE,
        account_id=channel["id"],
        account_name=channel["snippet"]["title"],
        access=tokens["access_token"],
        refresh=tokens["refresh_token"],
        expires_at=_expiry(tokens),
        scopes=granted,
        user=user,
    )


def _expiry(tokens: dict):
    seconds = int(tokens.get("expires_in") or 3600)
    return timezone.now() + timedelta(seconds=max(seconds - 60, 60))


def _mine(access: str) -> dict:
    reply = _api(
        "GET", "/channels", access, params={"part": "snippet", "mine": "true"}
    )
    items = reply.get("items") or []
    if not items:
        raise YouTubeError("That Google account has no YouTube channel")
    return items[0]


def access_token() -> str:
    credential = credentials.get(Platform.YOUTUBE)
    if (
        credential.token_expires_at
        and credential.token_expires_at > timezone.now()
    ):
        return credentials.access_token(credential)
    try:
        tokens = _token_request(
            {
                "refresh_token": credentials.refresh_token(credential),
                "grant_type": "refresh_token",
            }
        )
    except YouTubeError as e:
        # Google being down says nothing about the sign-in itself.
        if not e.retry:
            credentials.mark_error(credential, str(e))
        raise
    credentials.store_access(
        credential, tokens["access_token"], _expiry(tokens)
    )
    return tokens["access_token"]


def _api(method: str, path: str, access: str, **kwargs) -> dict:
    try:
        reply = http(
            method,
            f"{API}{path}",
            headers={"Authorization": f"Bearer {access}"},
            **kwargs,
        )
    except requests.RequestException as e:
        raise YouTubeError("YouTube is unreachable", retry=True) from e
    if reply.status_code == 204:
        return {}
    if reply.status_code >= 400:
        raise YouTubeError(
            f"YouTube refused ({_reason(reply)})",
            retry=reply.status_code >= 500 or reply.status_code == 429,
        )
    try:
        return reply.json()
    except ValueError as e:
        raise YouTubeError(
            "YouTube sent an answer that isn't JSON", retry=True
        ) from e


def test_connection() -> str:
    """Read the linked channel. "" when it works, else the problem."""
    try:
        channel = _mine(access_token())
    except (YouTubeError, credentials.NotLinked) as e:
        return str(e)
    except EncryptionNotConfigured as e:
        return str(e)
    credential = credentials.get(Platform.YOUTUBE)
    if channel["id"] != credential.account_id:
        return "The token now reads a different channel; link it again"
    credentials.mark_ok(credential)
    return ""


# The upload -----------------------------------------------------------------


def _status(post: YouTubePost, privacy: str) -> dict:
    """The `status` part, the same for the upload and for Make public:
    `videos.update` resets what it isn't sent, and without `embeddable` a
    public video can't play in Discord or on other sites."""
    return {
        "privacyStatus": privacy,
        "embeddable": True,
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": post.contains_synthetic_media,
    }


def start_session(post: YouTubePost, total: int, content_type: str) -> str:
    access = access_token()
    body = {
        "snippet": {
            "title": post.title,
            "description": post.description,
            "tags": post.tags,
            "categoryId": GAMING_CATEGORY,
        },
        "status": _status(post, "private"),
    }
    try:
        reply = http(
            "POST",
            UPLOAD_URL,
            params={"uploadType": "resumable", "part": "snippet,status"},
            headers={
                "Authorization": f"Bearer {access}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(total),
                "X-Upload-Content-Type": content_type or "video/*",
            },
            json=body,
        )
    except requests.RequestException as e:
        raise YouTubeError("YouTube is unreachable", retry=True) from e
    if reply.status_code != 200 or not reply.headers.get("Location"):
        raise YouTubeError(
            f"YouTube refused the upload ({_reason(reply)})",
            retry=reply.status_code >= 500,
        )
    return reply.headers["Location"]


def _progress(reply: requests.Response) -> tuple[int, str]:
    """(bytes YouTube holds, video id once done)."""
    if reply.status_code in (200, 201):
        return -1, reply.json()["id"]
    if reply.status_code == 308:
        held = reply.headers.get("Range", "")
        if held.startswith("bytes=") and "-" in held:
            return int(held.split("-")[1]) + 1, ""
        return 0, ""
    if reply.status_code in (404, 410):
        raise YouTubeError("The upload session expired")
    raise YouTubeError(
        f"YouTube refused a chunk ({_reason(reply)})",
        retry=reply.status_code >= 500 or reply.status_code == 429,
    )


def query_session(session_uri: str, total: int) -> tuple[int, str]:
    try:
        reply = http(
            "PUT",
            session_uri,
            headers={
                "Content-Length": "0",
                "Content-Range": f"bytes */{total}",
            },
        )
    except requests.RequestException as e:
        raise YouTubeError("YouTube is unreachable", retry=True) from e
    return _progress(reply)


def send_chunk(
    session_uri: str, data: bytes, start: int, total: int
) -> tuple[int, str]:
    end = start + len(data) - 1
    try:
        reply = http(
            "PUT",
            session_uri,
            data=data,
            headers={
                "Content-Length": str(len(data)),
                "Content-Range": f"bytes {start}-{end}/{total}",
            },
            timeout=CHUNK_TIMEOUT,
        )
    except requests.RequestException as e:
        raise YouTubeError("YouTube is unreachable", retry=True) from e
    return _progress(reply)


def upload_next_chunks(
    post: YouTubePost, bucket, key: str, budget_seconds: float
) -> bool:
    """Continue the post's upload for up to `budget_seconds`. Returns True
    once YouTube has the whole file (and `post.video_id` is set)."""
    started = time.monotonic()
    if post.video_id:
        return True
    # Always ask YouTube where it is: a worker killed after sending a chunk
    # but before saving bytes_sent must not send it twice or skip ahead.
    held, video_id = query_session(post.session_uri, post.total_bytes)
    while not video_id:
        end = min(held + CHUNK_BYTES, post.total_bytes) - 1
        data = bucket.read_range(key, held, end)
        held, video_id = send_chunk(
            post.session_uri, data, held, post.total_bytes
        )
        if video_id:
            break
        post.bytes_sent = held
        post.save(update_fields=["bytes_sent", "updated_at"])
        # At least one chunk per run, so every run makes progress.
        if time.monotonic() - started > budget_seconds:
            return False
    post.video_id = video_id
    post.bytes_sent = post.total_bytes
    post.save(update_fields=["video_id", "bytes_sent", "updated_at"])
    return True


def processing_state(video_id: str) -> str:
    """succeeded, processing, failed, rejected, terminated or missing."""
    reply = _api(
        "GET",
        "/videos",
        access_token(),
        params={"part": "status,processingDetails", "id": video_id},
    )
    items = reply.get("items") or []
    if not items:
        return "missing"
    item = items[0]
    upload_status = item.get("status", {}).get("uploadStatus", "")
    if upload_status in ("failed", "rejected", "deleted"):
        return upload_status
    return item.get("processingDetails", {}).get(
        "processingStatus", "processing"
    )


def make_public(post: YouTubePost) -> None:
    _api(
        "PUT",
        "/videos",
        access_token(),
        params={"part": "status"},
        json={
            "id": post.video_id,
            "status": _status(post, "public"),
        },
    )


def delete_video(video_id: str) -> None:
    try:
        _api("DELETE", "/videos", access_token(), params={"id": video_id})
    except YouTubeError as e:
        if "not found" not in str(e).lower():
            raise


def read_stats(video_ids: list[str]) -> dict[str, dict]:
    """{video id: its statistics}, at most STATS_BATCH ids, 1 quota unit. A
    video YouTube no longer has is left out."""
    reply = _api(
        "GET",
        "/videos",
        access_token(),
        params={
            "part": "statistics",
            "id": ",".join(video_ids),
            "maxResults": STATS_BATCH,
        },
    )
    return {
        item["id"]: item.get("statistics") or {}
        for item in reply.get("items") or []
    }
