"""TikTok: link the alliance account, post approved clips or send them to
its drafts.

With PublishingSettings.tiktok_direct_post on and the account linked with
`video.publish`, a clip is posted directly (Direct Post) with what the
approver chose on the approvals page (who sees it, comments, duets,
stitches, commercial disclosure; TikTok wants a person to pick these): the
creator info is read first, the privacy level must be one TikTok offers the
account, and the post carries the caption and TikTok's AI-generated label
(`is_aigc`). Until TikTok audits the app, direct posts are private
(SELF_ONLY), and TikTok may refuse them for a public account; any such
refusal sends the clip to the drafts instead.

Otherwise it is the draft upload (scope `video.upload`): the clip lands in
the account's TikTok inbox and the account holder posts it from the app,
where TikTok's own posting screen sets the caption, privacy and comments.

The upload is a chunked FILE_UPLOAD read from B2 in ranges. The publish_id
is saved before the first chunk, and a retry asks TikTok about that
publish_id first, so a clip TikTok already has is never sent again.

Access tokens last hours and refresh tokens 180 days to a year (each
answer says which; without one we assume the shorter); a refresh
returns a new refresh token and the old one stops working, so a refresh
runs under a row lock and stores both.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from urllib.parse import urlencode, urlsplit

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from publishing import credentials, crypto
from publishing.crypto import EncryptionNotConfigured
from publishing.models import (
    Platform,
    PublishingCredential,
    PublishingSettings,
    TikTokPost,
)

AUTHORIZE_URL = "https://www.tiktok.com/v2/auth/authorize/"
API = "https://open.tiktokapis.com/v2"
TOKEN_URL = f"{API}/oauth/token/"
# Asked for at sign-in; every one in REQUIRED_SCOPES must be granted.
# Without video.publish clips go to the drafts.
PUBLISH_SCOPE = "video.publish"
REQUIRED_SCOPES = ("user.info.basic", "video.upload")
SCOPES = (*REQUIRED_SCOPES, PUBLISH_SCOPE)
TIMEOUT = 30
CHUNK_TIMEOUT = 300
# TikTok's chunks are 5 to 64 MB and the last may be up to 128 MB; these
# sizes are inside those limits whether TikTok's MB means 10^6 or 2^20.
WHOLE_FILE_MAX = 64_000_000
CHUNK_BYTES = 20_000_000
# The upload URL lasts an hour; past this a new upload is started.
UPLOAD_URL_LIFETIME = timedelta(minutes=50)
REFRESH_WARNING = timedelta(days=14)
POST_HOSTS = ("tiktok.com", "www.tiktok.com", "vm.tiktok.com", "vt.tiktok.com")

# TikTok's states for an upload (status/fetch).
PROCESSING_UPLOAD = "PROCESSING_UPLOAD"
SEND_TO_USER_INBOX = "SEND_TO_USER_INBOX"
PUBLISH_COMPLETE = "PUBLISH_COMPLETE"
FAILED = "FAILED"
TOO_MANY_DRAFTS = "spam_risk_too_many_pending_share"
TOO_MANY_POSTS = "spam_risk_too_many_posts"
# Direct-post refusals that send the clip to the drafts instead of failing.
DRAFTS_INSTEAD = (
    "unaudited_client_can_only_post_to_private_accounts",
    "privacy_level_option_mismatch",
    "scope_not_authorized",
    "scope_permission_missed",
    "url_ownership_unverified",
)
DRAFT_CAP_MESSAGE = (
    "the account holds 5 unposted drafts from the last 24 hours; post or "
    "delete some in the TikTok app"
)


class TikTokError(Exception):
    def __init__(self, message: str, *, retry: bool = False, code: str = ""):
        super().__init__(message)
        self.retry = retry
        self.code = code


# TikTok's docs give 180 days and a year; assume the shorter when an
# answer leaves refresh_expires_in out, so the warning comes early.
REFRESH_FALLBACK_SECONDS = 180 * 86400


def http(method: str, url: str, **kwargs) -> requests.Response:
    """The one door to TikTok (tests replace it)."""
    timeout = kwargs.pop("timeout", TIMEOUT)
    return requests.request(method, url, timeout=timeout, **kwargs)


def configured() -> bool:
    return bool(
        getattr(settings, "TIKTOK_CLIENT_KEY", "")
        and getattr(settings, "TIKTOK_CLIENT_SECRET", "")
    )


def sandbox() -> bool:
    """A sandbox app's key ("sb..."): uploads reach only its test users,
    never the alliance account."""
    return getattr(settings, "TIKTOK_CLIENT_KEY", "").startswith("sb")


def redirect_url() -> str:
    return settings.PUBLISHING_TIKTOK_REDIRECT_URL


def authorize_url(state: str) -> str:
    params = {
        "client_key": settings.TIKTOK_CLIENT_KEY,
        "scope": ",".join(SCOPES),
        "response_type": "code",
        "redirect_uri": redirect_url(),
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def _body(reply: requests.Response) -> dict:
    try:
        body = reply.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _token_request(data: dict) -> dict:
    try:
        reply = http(
            "POST",
            TOKEN_URL,
            data={
                "client_key": settings.TIKTOK_CLIENT_KEY,
                "client_secret": settings.TIKTOK_CLIENT_SECRET,
                **data,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
    except requests.RequestException as e:
        raise TikTokError("TikTok is unreachable", retry=True) from e
    body = _body(reply)
    # The OAuth endpoint answers errors flat: {"error", "error_description"}.
    if (
        reply.status_code != 200
        or body.get("error")
        or not body.get("access_token")
    ):
        reason = (
            body.get("error_description")
            or body.get("error")
            or f"HTTP {reply.status_code}"
        )
        raise TikTokError(
            f"TikTok refused the sign-in ({reason})",
            retry=reply.status_code >= 500,
        )
    return body


def _expiry(seconds, fallback: int) -> datetime:
    seconds = int(seconds or fallback)
    return timezone.now() + timedelta(seconds=max(seconds - 60, 60))


def link(code: str, user) -> PublishingCredential:
    """Exchange the sign-in code and store the account's credential."""
    tokens = _token_request(
        {
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_url(),
        }
    )
    granted = [s for s in (tokens.get("scope") or "").split(",") if s]
    if any(scope not in granted for scope in REQUIRED_SCOPES):
        raise TikTokError("Tick every permission TikTok asks for")
    if not tokens.get("refresh_token"):
        raise TikTokError("TikTok sent no refresh token; connect again")
    account = user_info(tokens["access_token"])
    credential = credentials.save(
        Platform.TIKTOK,
        account_id=account.get("open_id") or tokens.get("open_id") or "",
        account_name=account.get("display_name") or "",
        access=tokens["access_token"],
        refresh=tokens["refresh_token"],
        expires_at=_expiry(tokens.get("expires_in"), 2 * 3600),
        scopes=granted,
        user=user,
    )
    credential.refresh_expires_at = _expiry(
        tokens.get("refresh_expires_in"), REFRESH_FALLBACK_SECONDS
    )
    credential.save(update_fields=["refresh_expires_at"])
    return credential


def refresh(force: bool = False) -> PublishingCredential:
    """Swap the refresh token for new tokens, under a lock: TikTok ends the
    old refresh token as soon as it issues a new one. Without `force`, a
    worker that waited on the lock uses the tokens the first one stored."""
    refused = None
    with transaction.atomic():
        credential = (
            PublishingCredential.objects.select_for_update()
            .filter(platform=Platform.TIKTOK)
            .first()
        )
        if credential is None:
            raise credentials.NotLinked("TikTok isn't linked yet")
        if (
            not force
            and credential.token_expires_at
            and credential.token_expires_at
            > timezone.now() + timedelta(minutes=5)
        ):
            return credential
        try:
            tokens = _token_request(
                {
                    "grant_type": "refresh_token",
                    "refresh_token": credentials.refresh_token(credential),
                }
            )
        except TikTokError as e:
            refused = e
        else:
            _store_tokens(credential, tokens)
    if refused is not None:
        if not refused.retry:
            credentials.mark_error(credential, str(refused))
        raise refused
    return credential


def _store_tokens(credential: PublishingCredential, tokens: dict) -> None:
    credential.access_token_encrypted = crypto.encrypt(tokens["access_token"])
    credential.token_expires_at = _expiry(tokens.get("expires_in"), 2 * 3600)
    if tokens.get("refresh_token"):
        credential.refresh_token_encrypted = crypto.encrypt(
            tokens["refresh_token"]
        )
        credential.refresh_expires_at = _expiry(
            tokens.get("refresh_expires_in"), REFRESH_FALLBACK_SECONDS
        )
    credential.save(
        update_fields=[
            "access_token_encrypted",
            "token_expires_at",
            "refresh_token_encrypted",
            "refresh_expires_at",
        ]
    )


def access_token() -> str:
    credential = credentials.get(Platform.TIKTOK)
    if (
        credential.token_expires_at
        and credential.token_expires_at > timezone.now()
    ):
        return credentials.access_token(credential)
    return credentials.access_token(refresh())


def refresh_ends_soon(credential: PublishingCredential) -> bool:
    return bool(
        credential.refresh_expires_at
        and credential.refresh_expires_at - timezone.now() < REFRESH_WARNING
    )


def _api(path: str, access: str, *, method="POST", **kwargs) -> dict:
    """Content Posting and user endpoints answer {"data", "error"}; an
    error code other than "ok" is a refusal."""
    try:
        reply = http(
            method,
            f"{API}{path}",
            headers={
                "Authorization": f"Bearer {access}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            **kwargs,
        )
    except requests.RequestException as e:
        raise TikTokError("TikTok is unreachable", retry=True) from e
    body = _body(reply)
    error = body.get("error") or {}
    code = error.get("code", "") if isinstance(error, dict) else ""
    if reply.status_code >= 400 or (code and code != "ok"):
        message = error.get("message") if isinstance(error, dict) else ""
        retry = reply.status_code >= 500 or reply.status_code == 429
        if code == TOO_MANY_DRAFTS:
            message = DRAFT_CAP_MESSAGE
            retry = True
        elif code == TOO_MANY_POSTS:
            message = "the account has posted the most TikTok allows today"
            retry = True
        raise TikTokError(
            f"TikTok refused ({message or code or reply.status_code})",
            retry=retry,
            code=code,
        )
    return body.get("data") or {}


def user_info(access: str) -> dict:
    data = _api(
        "/user/info/",
        access,
        method="GET",
        params={"fields": "open_id,display_name"},
    )
    return data.get("user") or {}


def test_connection() -> str:
    """Read the linked account. "" when it works, else the problem."""
    try:
        account = user_info(access_token())
    except (TikTokError, credentials.NotLinked, EncryptionNotConfigured) as e:
        return str(e)
    credential = credentials.get(Platform.TIKTOK)
    if account.get("open_id") and account["open_id"] != credential.account_id:
        return "The token now reads a different account; link it again"
    credentials.mark_ok(credential)
    return ""


# The upload -----------------------------------------------------------------


def chunk_plan(total: int) -> tuple[int, int]:
    """(chunk size, chunk count) under TikTok's rules: a small file goes
    whole; otherwise equal chunks, the last one taking the remainder."""
    if total <= WHOLE_FILE_MAX:
        return total, 1
    return CHUNK_BYTES, total // CHUNK_BYTES


def chunk_range(post: TikTokPost, index: int, count: int) -> tuple[int, int]:
    start = index * post.chunk_size
    end = (
        post.total_bytes - 1
        if index == count - 1
        else start + post.chunk_size - 1
    )
    return start, end


def direct_on() -> bool:
    """Direct posting is switched on and the account was linked with
    video.publish."""
    if not PublishingSettings.get().tiktok_direct_post:
        return False
    credential = PublishingCredential.objects.filter(
        platform=Platform.TIKTOK
    ).first()
    return bool(credential and PUBLISH_SCOPE in (credential.scopes or []))


def creator_info(access: str | None = None) -> dict:
    """The account as TikTok lets it post now: nickname, username, avatar,
    privacy options, which interactions it turned off, the longest clip.
    TikTok refuses (spam_risk_...) when the account can't post now."""
    return _api(
        "/post/publish/creator_info/query/", access or access_token(), json={}
    )


def direct_post_info(post: TikTokPost, access: str, seconds: float = 0):
    """The post_info for a direct post, or (None, why it goes to the
    drafts). (None, "") when direct posting is off."""
    if not PublishingSettings.get().tiktok_direct_post:
        return None, ""
    if not direct_on():
        return None, "TikTok is linked without video.publish; connect again"
    privacy = post.privacy_level
    if not privacy:
        return None, "Nobody chose who sees it when approving"
    creator = creator_info(access)
    if privacy not in (creator.get("privacy_level_options") or []):
        return None, f"TikTok doesn't offer the account {privacy}"
    longest = int(creator.get("max_video_post_duration_sec") or 0)
    if longest and seconds > longest:
        return None, f"TikTok lets the account post at most {longest} s"
    post.account_username = (creator.get("creator_username") or "")[:100]
    return {
        "title": post.caption,
        "privacy_level": privacy,
        # The approver's choices; what the account turned off stays off.
        "disable_comment": bool(
            creator.get("comment_disabled") or not post.allow_comment
        ),
        "disable_duet": bool(
            creator.get("duet_disabled") or not post.allow_duet
        ),
        "disable_stitch": bool(
            creator.get("stitch_disabled") or not post.allow_stitch
        ),
        "brand_organic_toggle": post.brand_organic,
        "brand_content_toggle": post.brand_content,
        "is_aigc": post.submission.ai_generated,
    }, ""


def start_upload(post: TikTokPost) -> None:
    """Ask TikTok for an upload, posted directly when allowed, else to the
    drafts; saves the publish_id, its URL and which it was."""
    size, count = chunk_plan(post.total_bytes)
    source = {
        "source": "FILE_UPLOAD",
        "video_size": post.total_bytes,
        "chunk_size": size,
        "total_chunk_count": count,
    }
    access = access_token()
    seconds = float(
        ((post.submission.probe or {}).get("format") or {}).get("duration")
        or 0
    )
    data = None
    try:
        info, reason = direct_post_info(post, access, seconds)
        if info is not None:
            data = _api(
                "/post/publish/video/init/",
                access,
                json={"post_info": info, "source_info": source},
            )
    except TikTokError as e:
        if e.code not in DRAFTS_INSTEAD:
            raise
        info, reason = None, str(e)
    if info is None:
        data = _api(
            "/post/publish/inbox/video/init/",
            access,
            json={"source_info": source},
        )
    if not data.get("publish_id") or not data.get("upload_url"):
        raise TikTokError("TikTok gave no upload address", retry=True)
    post.publish_id = data["publish_id"]
    post.upload_url = data["upload_url"]
    post.upload_started_at = timezone.now()
    post.chunk_size = size
    post.bytes_sent = 0
    post.direct = info is not None
    post.ai_label = bool(info and info["is_aigc"])
    post.drafts_reason = reason[:300]
    post.save(
        update_fields=[
            "publish_id",
            "upload_url",
            "upload_started_at",
            "chunk_size",
            "bytes_sent",
            "direct",
            "ai_label",
            "account_username",
            "drafts_reason",
            "updated_at",
        ]
    )


def upload_fresh(post: TikTokPost) -> bool:
    return bool(
        post.upload_url
        and post.upload_started_at
        and timezone.now() - post.upload_started_at < UPLOAD_URL_LIFETIME
    )


def send_chunk(
    post: TikTokPost, data: bytes, start: int, end: int, content_type: str
) -> bool:
    """PUT one chunk. True once TikTok has the whole file (201)."""
    try:
        reply = http(
            "PUT",
            post.upload_url,
            data=data,
            headers={
                "Content-Type": content_type or "video/mp4",
                "Content-Length": str(len(data)),
                "Content-Range": f"bytes {start}-{end}/{post.total_bytes}",
            },
            timeout=CHUNK_TIMEOUT,
        )
    except requests.RequestException as e:
        raise TikTokError("TikTok is unreachable", retry=True) from e
    if reply.status_code == 201:
        return True
    if reply.status_code == 206:
        return False
    if reply.status_code >= 500:
        raise TikTokError("TikTok failed a chunk", retry=True)
    # 403: the URL expired. 400/404/416: TikTok lost track of the upload.
    raise TikTokError(
        f"TikTok refused a chunk (HTTP {reply.status_code})",
        retry=True,
        code="restart",
    )


def upload_chunks(post: TikTokPost, bucket, key: str, content_type: str):
    """Send every chunk from where the post left off. True when done."""
    count = max(post.total_bytes // post.chunk_size, 1)
    index = post.bytes_sent // post.chunk_size if post.bytes_sent else 0
    while index < count:
        start, end = chunk_range(post, index, count)
        done = send_chunk(
            post, bucket.read_range(key, start, end), start, end, content_type
        )
        post.bytes_sent = end + 1
        post.save(update_fields=["bytes_sent", "updated_at"])
        if done:
            return True
        index += 1
    # Every chunk went and TikTok never said 201: start again.
    raise TikTokError(
        "TikTok didn't confirm the upload", retry=True, code="restart"
    )


def fetch_status(publish_id: str) -> dict:
    """{"status", "fail_reason", "uploaded_bytes",
    "publicaly_available_post_id"} for an upload (TikTok's spelling)."""
    return _api(
        "/post/publish/status/fetch/",
        access_token(),
        json={"publish_id": publish_id},
    )


def public_post_url(post: TikTokPost, state: dict) -> str:
    """The link to a direct post once TikTok shows it publicly, else ""."""
    ids = state.get("publicaly_available_post_id") or []
    if not ids or not post.account_username:
        return ""
    return f"https://www.tiktok.com/@{post.account_username}/video/{ids[0]}"


def post_url(url: str) -> str:
    """The post's link without its tracking query, or "" when it isn't
    an https tiktok.com post link."""
    parts = urlsplit((url or "").strip())
    if (
        parts.scheme != "https"
        or (parts.hostname or "") not in POST_HOSTS
        or not parts.path.strip("/")
    ):
        return ""
    clean = f"https://{parts.hostname}{parts.path}"
    return clean if len(clean) <= 200 else ""
