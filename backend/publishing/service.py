"""A submission's life: upload slots, the checks, decisions and publishing.

Endpoints and MCP tools call these; anything that talks to B2, YouTube,
Instagram or TikTok runs in `publishing.tasks` (never in a web request).
"""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlsplit

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone

from app.links import site_url
from discord.outbox import on_commit_enqueue
from notifications.service import notify_user, notify_users
from notifications.types.publishing import QUEUE_KEY, SUBMISSION_KEY
from publishing import crypto, specs, storage, tiktok
from publishing.models import (
    TERMS_VERSION,
    InstagramPost,
    Music,
    Platform,
    PublishingCredential,
    PublishingSettings,
    Story,
    StoryStatus,
    Submission,
    SubmissionImage,
    SubmissionKind,
    SubmissionSource,
    SubmissionStatus,
    MOVING_KINDS,
    OPEN_STATUSES,
    SHORT,
    SubmitterQuota,
    TikTokPost,
    TikTokPrivacy,
    TikTokStatus,
    YouTubePost,
)

SUBMIT_PATH = "/media/submit/"
MY_SUBMISSIONS_PATH = "/media/submissions/"
APPROVALS_PATH = "/media/approvals/"
SETUP_PATH = "/media/setup/"
AUTO_DENY_AFTER = timedelta(days=30)
AUTO_DENY_WARNING = timedelta(days=23)
AGENT_DRAFTS_PER_DAY = 20


class SubmissionError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


# Readiness ----------------------------------------------------------------


def platform_for(kind: str) -> str:
    if kind == SubmissionKind.VIDEO:
        return Platform.YOUTUBE
    if kind == SubmissionKind.CLIP:
        return Platform.TIKTOK
    return Platform.INSTAGRAM


def open_for(kind: str) -> str:
    """ "" when this kind can be submitted, else why not (cheap: no network)."""
    if not storage.configured():
        return "Storage isn't set up yet."
    if not crypto.is_configured():
        return "The encryption key isn't set yet."
    if kind == SHORT:
        return "" if short_kinds() else "No platform is linked yet."
    platform = platform_for(kind)
    if not PublishingCredential.objects.filter(platform=platform).exists():
        return f"{Platform(platform).label} isn't linked yet."
    return ""


# Creating -------------------------------------------------------------------


@dataclass
class UploadTarget:
    key: str
    url: str
    content_type: str
    size: int


def _check_files(kind: str, files: list[dict]) -> None:
    s = specs.spec()
    if kind == SubmissionKind.VIDEO:
        if len(files) != 1:
            raise SubmissionError("Send one video file.")
        f = files[0]
        if f["content_type"] not in specs.VIDEO_TYPES:
            raise SubmissionError("The video must be MP4 or MOV.")
        if not 0 < f["size"] <= s["video_max_bytes"]:
            raise SubmissionError("The video must be 5 GB or less.")
        return
    if kind in (SubmissionKind.CLIP, SubmissionKind.REEL, SHORT):
        if len(files) != 1:
            raise SubmissionError("Send one clip.")
        f = files[0]
        if f["content_type"] not in specs.VIDEO_TYPES:
            raise SubmissionError("The clip must be MP4 or MOV.")
        # A Short goes to Instagram too, which takes 300 MB at most.
        limit, words = (
            (s["clip_max_bytes"], "500 MB")
            if kind == SubmissionKind.CLIP
            else (s["reel_max_bytes"], "300 MB")
        )
        if not 0 < f["size"] <= limit:
            raise SubmissionError(f"The clip must be {words} or less.")
        return
    if not 1 <= len(files) <= s["images_max"]:
        raise SubmissionError("Send 1 to 10 screenshots.")
    for f in files:
        if f["content_type"] not in specs.IMAGE_TYPES:
            raise SubmissionError("Screenshots must be PNG or JPEG.")
        if not 0 < f["size"] <= s["image_max_bytes"]:
            raise SubmissionError("Each screenshot must be 30 MB or less.")


def _check_details(kind: str, details: dict) -> None:
    if kind == SubmissionKind.VIDEO:
        if not (details.get("title") or "").strip():
            raise SubmissionError("Give the video a title.")
        if not (details.get("summary") or "").strip():
            raise SubmissionError("Add a one-sentence summary.")
    elif not (details.get("caption") or "").strip():
        raise SubmissionError("Add a one-sentence caption.")
    if kind == SHORT and not (details.get("title") or "").strip():
        raise SubmissionError("Give the short a title for YouTube.")
    if kind in MOVING_KINDS + (SHORT,):
        music = details.get("music") or Music.NONE
        if music not in Music.values:
            raise SubmissionError("Say what music the video has.")
        if (
            music == Music.LICENSED
            and not (details.get("music_source") or "").strip()
        ):
            raise SubmissionError(
                "Outside music needs its source and licence."
            )
    link = (details.get("original_link") or "").strip()
    if link and urlsplit(link).scheme not in ("http", "https"):
        raise SubmissionError("The original link must be a web address.")


def _within_quota(user: User) -> None:
    limit = PublishingSettings.get().daily_submissions
    try:
        with transaction.atomic():
            SubmitterQuota.objects.get_or_create(user=user)
    except IntegrityError:
        pass  # A second request made it at the same moment.
    # Lock the submitter's row while counting, so two uploads at once can't
    # both get through.
    SubmitterQuota.objects.select_for_update().get(user=user)
    since = timezone.now() - timedelta(hours=24)
    # A Short is one upload however many channels it goes to.
    used = (
        Submission.objects.filter(submitter=user, created_at__gte=since)
        .values("story_id")
        .distinct()
        .count()
    )
    if used >= limit:
        raise SubmissionError(
            f"You've sent {limit} in the last 24 hours, the most allowed.",
            status=429,
        )


def _new_submission(kind, source, details, story=None, **extra) -> Submission:
    if story is None:
        # A submission on its own is a one-channel story.
        story = Story.objects.create(
            title=(
                (details.get("title") or "").strip()
                or (details.get("caption") or "").strip()[:80]
                or "Untitled"
            )[:200],
            source=source,
            created_by=extra.get("submitter"),
            agent_key=extra.get("agent_key"),
            proposed_for=extra.get("scheduled_for"),
        )
    return Submission.objects.create(
        kind=kind,
        source=source,
        story=story,
        title=(details.get("title") or "").strip()[:100],
        summary=(details.get("summary") or "").strip()[:500],
        caption=(details.get("caption") or "").strip()[:2200],
        chapters=(details.get("chapters") or "").strip()[:5000],
        credit_name=(details.get("credit_name") or "").strip()[:100],
        original_link=(details.get("original_link") or "").strip()[:200],
        music=details.get("music") or Music.NONE,
        music_source=(details.get("music_source") or "").strip()[:300],
        ai_generated=bool(details.get("ai_generated")),
        terms_version=TERMS_VERSION,
        **extra,
    )


@transaction.atomic
def create_member_submission(
    user: User, kind: str, files: list[dict], details: dict
) -> tuple[Submission, list[UploadTarget]]:
    """Make the row and the presigned PUTs the browser uploads to.

    `files` is [{"content_type", "size", "alt_text"}] in order."""
    if kind not in SubmissionKind.values and kind != SHORT:
        raise SubmissionError(
            "Choose a video, a short, a clip or screenshots."
        )
    closed = open_for(kind)
    if closed:
        raise SubmissionError(f"Submissions are closed: {closed}", 503)
    if not details.get("accept_terms"):
        raise SubmissionError("Tick the submission terms.")
    _check_files(kind, files)
    _check_details(kind, details)
    _within_quota(user)
    if not (details.get("credit_name") or "").strip():
        details = {**details, "credit_name": _main_character_name(user)}
    if kind == SHORT:
        return _create_member_short(user, files[0], details)
    submission = _new_submission(
        kind, SubmissionSource.MEMBER, details, submitter=user
    )
    bucket = storage.storage()
    targets = []
    if kind in MOVING_KINDS:
        f = files[0]
        key = storage.new_key(
            f"incoming/{submission.pk}", specs.VIDEO_TYPES[f["content_type"]]
        )
        submission.object_key = key
        submission.content_type = f["content_type"]
        submission.size_bytes = f["size"]
        submission.save(
            update_fields=["object_key", "content_type", "size_bytes"]
        )
        targets.append(
            UploadTarget(
                key,
                bucket.presign_put(key, f["content_type"], f["size"]),
                f["content_type"],
                f["size"],
            )
        )
    else:
        for position, f in enumerate(files):
            key = storage.new_key(
                f"incoming/{submission.pk}",
                specs.IMAGE_TYPES[f["content_type"]],
            )
            SubmissionImage.objects.create(
                submission=submission,
                position=position,
                original_key=key,
                content_type=f["content_type"],
                size_bytes=f["size"],
                alt_text=(f.get("alt_text") or "").strip()[:1000],
            )
            targets.append(
                UploadTarget(
                    key,
                    bucket.presign_put(key, f["content_type"], f["size"]),
                    f["content_type"],
                    f["size"],
                )
            )
    return submission, targets


def short_kinds() -> list[str]:
    """The channels a Short goes to: each whose platform is linked."""
    return [
        kind
        for kind in (
            SubmissionKind.VIDEO,
            SubmissionKind.CLIP,
            SubmissionKind.REEL,
        )
        if not open_for(kind)
    ]


def _create_member_short(
    user: User, f: dict, details: dict
) -> tuple[Submission, list[UploadTarget]]:
    """One vertical upload, one story, a channel per linked platform: a
    YouTube Short, a TikTok and an Instagram Reel. The channels share the
    file, which is deleted once none of them needs it."""
    kinds = short_kinds()
    title = (details.get("title") or details.get("caption") or "").strip()
    story = Story.objects.create(
        title=title[:200] or "Untitled short",
        source=SubmissionSource.MEMBER,
        created_by=user,
    )
    first = None
    key = ""
    for kind in kinds:
        submission = _new_submission(
            kind,
            SubmissionSource.MEMBER,
            {
                **details,
                "title": title[:100] if kind == SubmissionKind.VIDEO else "",
                "summary": details.get("summary") or details.get("caption"),
            },
            story=story,
            submitter=user,
        )
        if first is None:
            first = submission
            key = storage.new_key(
                f"incoming/{submission.pk}",
                specs.VIDEO_TYPES[f["content_type"]],
            )
        Submission.objects.filter(pk=submission.pk).update(
            object_key=key,
            content_type=f["content_type"],
            size_bytes=f["size"],
        )
    first.refresh_from_db()
    bucket = storage.storage()
    return first, [
        UploadTarget(
            key,
            bucket.presign_put(key, f["content_type"], f["size"]),
            f["content_type"],
            f["size"],
        )
    ]


def _main_character_name(user: User) -> str:
    # pylint: disable=import-outside-toplevel
    from eveonline.helpers.characters.characters import user_primary_character

    character = user_primary_character(user)
    return character.character_name if character else user.username


def mark_uploaded(submission: Submission, user: User) -> None:
    """The browser says every file is in the bucket: check them."""
    if submission.submitter_id != user.pk:
        raise SubmissionError("Not your submission.", 404)
    if submission.status != SubmissionStatus.UPLOADING:
        raise SubmissionError("This submission was already sent.", 409)
    _start_check(submission)
    # A Short's other channels share the file: check them too.
    if submission.story_id and submission.object_key:
        for sibling in Submission.objects.filter(
            story_id=submission.story_id,
            object_key=submission.object_key,
            status=SubmissionStatus.UPLOADING,
        ).exclude(pk=submission.pk):
            _start_check(sibling)


def _start_check(submission: Submission) -> None:
    # pylint: disable=import-outside-toplevel
    from publishing.tasks import check_submission

    moved = Submission.objects.filter(
        pk=submission.pk, status=SubmissionStatus.UPLOADING
    ).update(status=SubmissionStatus.CHECKING)
    if moved:
        on_commit_enqueue(check_submission, (submission.pk,))


def _private_address(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, 443)
    except OSError:
        return True
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global:
            return True
    return False


def require_checked_file(submission: Submission, bucket) -> None:
    """Refuse a file that changed since it passed the check.

    Files checked before the ETag was recorded have none and pass.
    """
    if not (submission.checked_etag and submission.object_key):
        return
    if bucket.etag(submission.object_key) != submission.checked_etag:
        raise storage.StorageError(
            "The file changed after it was checked. Ask for a new upload."
        )


def check_source_url(url: str) -> str:
    """Agents give media by link. Only public HTTPS hosts."""
    parts = urlsplit(url or "")
    if parts.scheme != "https" or not parts.hostname:
        raise SubmissionError(f"Not an https link: {url[:100]}")
    if parts.port not in (None, 443):
        raise SubmissionError("Media links use the standard https port.")
    if _private_address(parts.hostname):
        raise SubmissionError(f"That host isn't public: {parts.hostname}")
    return url


def agent_upload_prefix(*, user: User | None = None, agent_key=None) -> str:
    """Where an agent's own uploads go: one folder per pilot or key, so a
    draft can only name files its caller sent."""
    owner = f"u{user.pk}" if user else f"k{agent_key.pk}"
    return f"agent/{owner}/"


def start_agent_upload(
    files: list[dict], *, user: User | None = None, agent_key=None
) -> list[UploadTarget]:
    """Presigned PUTs for files an agent made itself, the same links the
    browser gets for a member's upload. Nothing is queued until draft_post
    names the keys; a key no draft uses is swept after 30 days."""
    s = specs.spec()
    if not isinstance(files, list) or not 1 <= len(files) <= s["images_max"]:
        raise SubmissionError("files lists 1 to 10 files")
    if not storage.configured():
        raise SubmissionError("Publishing storage isn't set up yet", 503)
    prefix = agent_upload_prefix(user=user, agent_key=agent_key)
    bucket = storage.storage()
    targets = []
    for f in files:
        content_type = (f or {}).get("content_type")
        size = (f or {}).get("size")
        if content_type in specs.VIDEO_TYPES:
            extension = specs.VIDEO_TYPES[content_type]
            limit, words = s["video_max_bytes"], "5 GB"
        elif content_type in specs.IMAGE_TYPES:
            extension = specs.IMAGE_TYPES[content_type]
            limit, words = s["image_max_bytes"], "30 MB"
        else:
            raise SubmissionError(
                "content_type must be video/mp4, video/quicktime, image/png "
                "or image/jpeg"
            )
        if not isinstance(size, int) or not 0 < size <= limit:
            raise SubmissionError(f"size must be 1 byte to {words}")
        key = storage.new_key(prefix.rstrip("/"), extension)
        targets.append(
            UploadTarget(
                key,
                bucket.presign_put(key, content_type, size),
                content_type,
                size,
            )
        )
    return targets


def _uploaded(keys: list[str], *, user, agent_key) -> list[tuple]:
    """(key, content type, size) for each of the caller's uploaded keys."""
    prefix = agent_upload_prefix(user=user, agent_key=agent_key)
    types = {
        v: k for k, v in {**specs.VIDEO_TYPES, **specs.IMAGE_TYPES}.items()
    }
    if len(set(keys)) != len(keys):
        raise SubmissionError("Each upload_key can be named once")
    bucket = storage.storage() if keys else None
    found = []
    for key in keys:
        extension = key.rsplit(".", 1)[-1]
        if not key.startswith(prefix) or ".." in key or extension not in types:
            raise SubmissionError(f"Not one of your uploads: {key[:100]}", 404)
        try:
            size = bucket.size(key)
        except storage.StorageError as e:
            raise SubmissionError(
                f"Couldn't read {key[:100]}: {e}", 503
            ) from e
        if not size:
            raise SubmissionError(
                f"{key[:100]} isn't in the bucket yet: PUT the file to its "
                "upload link first"
            )
        found.append((key, types[extension], size))
    return found


@transaction.atomic
def create_agent_draft(
    kind: str,
    media_urls: list[str],
    details: dict,
    *,
    user: User | None = None,
    agent_key=None,
    story_id: int | None = None,
    scheduled_for=None,
    upload_keys: list[str] | None = None,
) -> Submission:
    """An agent's draft post, checked like a member's, that waits for an
    approver. The media is either public links a task fetches into the
    bucket, or `upload_keys` the agent already PUT there (start_upload).
    With `story_id` it is one channel's version of that story."""
    if kind not in SubmissionKind.values:
        raise SubmissionError("kind must be video, clip, reel or screenshots")
    closed = open_for(kind)
    if closed:
        raise SubmissionError(f"Submissions are closed: {closed}", 503)
    media_urls = list(media_urls or [])
    upload_keys = list(upload_keys or [])
    if bool(media_urls) == bool(upload_keys):
        raise SubmissionError("Give media_urls or upload_keys, not both")
    count = len(media_urls or upload_keys)
    if kind in MOVING_KINDS and count != 1:
        raise SubmissionError(f"A {kind} draft takes one file")
    if kind == SubmissionKind.SCREENSHOTS and not 1 <= count <= 10:
        raise SubmissionError("A screenshot draft takes 1 to 10 files")
    for url in media_urls:
        check_source_url(url)
    uploads = _uploaded(upload_keys, user=user, agent_key=agent_key)
    if not (details.get("credit_name") or "").strip():
        raise SubmissionError("credit_name is required (who made it)")
    _check_details(kind, details)
    since = timezone.now() - timedelta(hours=24)
    recent = Submission.objects.filter(
        source=SubmissionSource.AGENT, created_at__gte=since
    )
    recent = (
        recent.filter(submitter=user)
        if user
        else recent.filter(agent_key=agent_key)
    )
    if recent.count() >= AGENT_DRAFTS_PER_DAY:
        raise SubmissionError("Too many drafts in the last 24 hours", 429)
    story = (
        _agent_story(story_id, kind, user=user, agent_key=agent_key)
        if story_id is not None
        else None
    )
    if scheduled_for is not None and scheduled_for <= timezone.now():
        raise SubmissionError("scheduled_for must be in the future")
    submission = _new_submission(
        kind,
        SubmissionSource.AGENT,
        details,
        story=story,
        submitter=user,
        agent_key=agent_key,
        source_urls=media_urls,
        scheduled_for=scheduled_for,
    )
    if uploads:
        _attach_uploads(submission, uploads)
        _start_check(submission)
        return submission
    # pylint: disable=import-outside-toplevel
    from publishing.tasks import fetch_agent_media

    on_commit_enqueue(fetch_agent_media, (submission.pk,))
    return submission


def _attach_uploads(submission: Submission, uploads: list[tuple]) -> None:
    if submission.kind in MOVING_KINDS:
        key, content_type, size = uploads[0]
        if content_type not in specs.VIDEO_TYPES:
            raise SubmissionError(f"A {submission.kind} needs an MP4 or MOV")
        Submission.objects.filter(pk=submission.pk).update(
            object_key=key, content_type=content_type, size_bytes=size
        )
        return
    for position, (key, content_type, size) in enumerate(uploads):
        if content_type not in specs.IMAGE_TYPES:
            raise SubmissionError("Screenshots must be PNG or JPEG")
        # Only a Short's channels share a file (file_still_used); a
        # screenshot is deleted with its post, so it can't be in two.
        if SubmissionImage.objects.filter(
            original_key=key, submission__status__in=OPEN_STATUSES
        ).exists():
            raise SubmissionError(f"{key[:100]} is already in another draft")
        SubmissionImage.objects.create(
            submission=submission,
            position=position,
            original_key=key,
            content_type=content_type,
            size_bytes=size,
        )


def _agent_story(story_id: int, kind: str, *, user, agent_key) -> Story:
    """The open story a draft joins: drafted by the same pilot or key, and
    with no version for this channel yet."""
    story = Story.objects.select_for_update().filter(pk=story_id).first()
    mine = story is not None and (
        story.created_by_id == user.pk
        if user
        else story.agent_key_id == getattr(agent_key, "pk", None)
    )
    if not mine:
        raise SubmissionError("No such story of yours", 404)
    if story.status != StoryStatus.OPEN:
        raise SubmissionError("That story was already approved or sent back")
    taken = story.submissions.filter(kind=kind).exclude(
        status__in=[SubmissionStatus.FAILED_CHECK, SubmissionStatus.DENIED]
    )
    if taken.exists():
        raise SubmissionError(f"That story already has a {kind} version")
    return story


# Copy ---------------------------------------------------------------------


def _credit(submission: Submission) -> str:
    return submission.credit_name or "a Minmatar Fleet pilot"


def default_description(submission: Submission, settings_row=None) -> str:
    settings_row = settings_row or PublishingSettings.get()
    credit = _credit(submission)
    original = (
        f", original: {submission.original_link}"
        if submission.original_link
        else ""
    )
    chapters = (
        f"{submission.chapters.strip()}\n\n" if submission.chapters else ""
    )
    return settings_row.description_template.format(
        summary=submission.summary,
        credit=credit,
        original=original,
        chapters=chapters,
        site=site_url(),
        hashtags=settings_row.youtube_hashtags,
        notice=settings_row.notice.format(credit=credit),
    ).strip()[:5000]


def default_caption(submission: Submission, settings_row=None) -> str:
    settings_row = settings_row or PublishingSettings.get()
    credit = _credit(submission)
    ai = ", AI-altered" if submission.ai_generated else ""
    hashtags = (
        settings_row.tiktok_hashtags
        if submission.kind == SubmissionKind.CLIP
        else settings_row.instagram_hashtags
    )
    return settings_row.caption_template.format(
        caption=submission.caption,
        credit=credit,
        ai=ai,
        hashtags=hashtags,
        notice=settings_row.notice.format(credit=credit),
    ).strip()[:2200]


def latest_review(submission: Submission):
    prefetched = getattr(submission, "_prefetched_objects_cache", {})
    if "reviews" in prefetched:
        # The list pages prefetch reviews: pick the newest without a query.
        reviews = list(prefetched["reviews"])
        return max(reviews, key=lambda r: (r.created_at, r.id), default=None)
    return submission.reviews.order_by("-created_at", "-id").first()


def draft_copy(submission: Submission, settings_row=None, review=None) -> dict:
    """What the approval form starts from: the newest review's copy, else
    the templates."""
    if review is None:
        review = latest_review(submission)
    if submission.kind == SubmissionKind.VIDEO:
        return {
            "title": (
                review.title if review and review.title else submission.title
            ),
            "description": (
                review.description
                if review and review.description
                else default_description(submission, settings_row)
            ),
            "tags": list(review.tags) if review and review.tags else [],
            "caption": "",
        }
    return {
        "title": "",
        "description": "",
        "tags": [],
        "caption": (
            review.caption
            if review and review.caption
            else default_caption(submission, settings_row)
        ),
    }


# Decisions ------------------------------------------------------------------


def touched(story_id: int | None, count: int = 1) -> None:
    """A person did something besides Approve or Send back (Out counts
    these; the goal is none)."""
    if story_id:
        Story.objects.filter(pk=story_id).update(
            human_touches=F("human_touches") + count
        )


def _locked(submission_id: int) -> Submission:
    submission = (
        Submission.objects.select_for_update().filter(pk=submission_id).first()
    )
    if submission is None:
        raise SubmissionError("Submission not found.", 404)
    return submission


def tiktok_choices(copy: dict) -> dict:
    """The approver's choices for a direct TikTok post. TikTok wants a
    person to pick who sees it, with nothing preset, so with direct posting
    on a clip isn't approved without one."""
    if not tiktok.direct_on():
        return {}
    privacy = (copy.get("tiktok_privacy") or "").strip()
    if privacy not in TikTokPrivacy.values:
        raise SubmissionError("Choose who can see the TikTok post.")
    brand_content = bool(copy.get("tiktok_brand_content"))
    if brand_content and privacy == TikTokPrivacy.ONLY_ME:
        raise SubmissionError("Branded content can't be private on TikTok.")
    return {
        "privacy_level": privacy,
        "allow_comment": bool(copy.get("tiktok_comment")),
        "allow_duet": bool(copy.get("tiktok_duet")),
        "allow_stitch": bool(copy.get("tiktok_stitch")),
        "brand_organic": bool(copy.get("tiktok_brand_organic")),
        "brand_content": brand_content,
    }


@transaction.atomic
def approve(
    submission_id: int,
    user: User,
    copy: dict,
    *,
    at=None,
    private_first: bool = True,
) -> Submission:
    """Approve one channel. `at` is when it goes out (None: now). A video
    uploads as private at once either way; it goes public at `at` by
    itself unless `private_first`, which waits for Make public."""
    # pylint: disable=import-outside-toplevel
    from publishing.tasks import post_instagram, upload_tiktok, upload_youtube

    submission = _locked(submission_id)
    if submission.status != SubmissionStatus.WAITING:
        raise SubmissionError("This submission isn't waiting.", 409)
    if open_for(submission.kind):
        raise SubmissionError(open_for(submission.kind), 503)
    now = timezone.now()
    at = at if at is not None and at > now else now
    later = at > now
    if submission.kind == SubmissionKind.VIDEO:
        title = (copy.get("title") or "").strip()
        if not title or len(title) > 100:
            raise SubmissionError("The title must be 1 to 100 characters.")
        if "<" in title or ">" in title:
            raise SubmissionError("YouTube titles can't contain < or >.")
        YouTubePost.objects.create(
            submission=submission,
            title=title,
            description=(copy.get("description") or "").strip()[:5000],
            tags=[
                t.strip()[:100] for t in copy.get("tags") or [] if t.strip()
            ][:30],
            contains_synthetic_media=submission.ai_generated,
            approved_by=user,
            approved_at=now,
            total_bytes=submission.size_bytes,
            publish_at=None if private_first else at,
        )
        on_commit_enqueue(upload_youtube, (submission.pk,))
    elif submission.kind == SubmissionKind.CLIP:
        caption = (copy.get("caption") or "").strip()
        if not caption or len(caption) > 2200:
            raise SubmissionError("The caption must be 1 to 2,200 characters.")
        TikTokPost.objects.create(
            submission=submission,
            caption=caption,
            approved_by=user,
            approved_at=now,
            total_bytes=submission.size_bytes,
            **tiktok_choices(copy),
        )
        if not later:
            on_commit_enqueue(upload_tiktok, (submission.pk,))
    else:
        caption = (copy.get("caption") or "").strip()
        if not caption or len(caption) > 2200:
            raise SubmissionError("The caption must be 1 to 2,200 characters.")
        if caption.count("#") > 30:
            raise SubmissionError("Instagram allows at most 30 hashtags.")
        InstagramPost.objects.create(
            submission=submission,
            caption=caption,
            approved_by=user,
            approved_at=now,
        )
        if not later:
            on_commit_enqueue(post_instagram, (submission.pk,))
    # Videos upload now, so they are ready by their slot.
    waits = later and submission.kind != SubmissionKind.VIDEO
    submission.status = (
        SubmissionStatus.SCHEDULED if waits else SubmissionStatus.PUBLISHING
    )
    submission.scheduled_for = at
    submission.decided_by = user
    submission.decided_at = now
    submission.save(
        update_fields=[
            "status",
            "scheduled_for",
            "decided_by",
            "decided_at",
            "updated_at",
        ]
    )
    return submission


@transaction.atomic
def deny(submission_id: int, user: User | None, note: str) -> Submission:
    note = (note or "").strip()
    if not note:
        raise SubmissionError("Say why, for the submitter.")
    submission = _locked(submission_id)
    if submission.status not in (
        SubmissionStatus.WAITING,
        SubmissionStatus.CHECKING,
        SubmissionStatus.UPLOADING,
    ):
        raise SubmissionError("This submission can't be denied now.", 409)
    submission.status = SubmissionStatus.DENIED
    submission.decided_by = user
    submission.decided_at = timezone.now()
    submission.decision_note = note[:500]
    submission.save(
        update_fields=[
            "status",
            "decided_by",
            "decided_at",
            "decision_note",
            "updated_at",
        ]
    )
    delete_files_later(submission)
    tell_submitter(
        submission,
        "Your submission was denied",
        f"{submission.display_title}: {note}",
    )
    return submission


@transaction.atomic
def request_make_public(submission_id: int, user: User) -> Submission:
    # pylint: disable=import-outside-toplevel
    from publishing.tasks import make_youtube_public

    submission = _locked(submission_id)
    if submission.status != SubmissionStatus.PRIVATE:
        raise SubmissionError("The video isn't private and ready.", 409)
    post = submission.youtube_post
    post.made_public_by = user
    post.save(update_fields=["made_public_by", "updated_at"])
    submission.status = SubmissionStatus.PUBLISHING
    submission.save(update_fields=["status", "updated_at"])
    on_commit_enqueue(make_youtube_public, (submission.pk,))
    touched(submission.story_id)
    return submission


@transaction.atomic
def request_discard(submission_id: int, user: User, note: str) -> Submission:
    # pylint: disable=import-outside-toplevel
    from publishing.tasks import discard_youtube

    note = (note or "").strip()
    if not note:
        raise SubmissionError("Say why, for the submitter.")
    submission = _locked(submission_id)
    if submission.status not in (
        SubmissionStatus.PRIVATE,
        SubmissionStatus.DRAFTED,
        SubmissionStatus.FAILED,
    ):
        raise SubmissionError(
            "Only a private, drafted or failed post is discarded.", 409
        )
    # A TikTok draft can't be deleted from here: it stays in the app's
    # inbox until the account holder deletes it there.
    TikTokPost.objects.filter(submission=submission).update(
        status=TikTokStatus.DISCARDED
    )
    submission.decided_by = user
    submission.decision_note = note[:500]
    submission.status = SubmissionStatus.DISCARDED
    submission.save(
        update_fields=["decided_by", "decision_note", "status", "updated_at"]
    )
    on_commit_enqueue(discard_youtube, (submission.pk,))
    return submission


@transaction.atomic
def retry_publishing(submission_id: int) -> Submission:
    # pylint: disable=import-outside-toplevel
    from publishing.tasks import post_instagram, upload_tiktok, upload_youtube

    submission = _locked(submission_id)
    if submission.status != SubmissionStatus.FAILED:
        raise SubmissionError("Only a failed post is retried.", 409)
    submission.status = SubmissionStatus.PUBLISHING
    submission.save(update_fields=["status", "updated_at"])
    touched(submission.story_id)
    if submission.kind == SubmissionKind.VIDEO:
        # A video_id means the upload finished and YouTube's processing
        # failed it, so the upload starts over; otherwise it resumes.
        post = YouTubePost.objects.get(submission=submission)
        restart = (
            {"video_id": "", "session_uri": "", "bytes_sent": 0}
            if post.video_id
            else {}
        )
        YouTubePost.objects.filter(pk=post.pk).update(
            status="uploading",
            last_error="",
            attempts=0,
            processing_status="",
            **restart,
        )
        on_commit_enqueue(upload_youtube, (submission.pk,))
    elif submission.kind == SubmissionKind.CLIP:
        # The publish_id stays: upload_tiktok asks TikTok about it first,
        # so an upload that landed late isn't sent a second time.
        TikTokPost.objects.filter(submission=submission).update(
            status=TikTokStatus.UPLOADING,
            last_error="",
            attempts=0,
            tiktok_status="",
            upload_url="",
            upload_started_at=None,
            bytes_sent=0,
        )
        on_commit_enqueue(upload_tiktok, (submission.pk,))
    else:
        InstagramPost.objects.filter(submission=submission).update(
            status="pending", last_error="", attempts=0
        )
        on_commit_enqueue(post_instagram, (submission.pk,))
    return submission


@transaction.atomic
def mark_tiktok_posted(submission_id: int, user: User, url: str) -> Submission:
    """The account holder posted the draft (or made a private direct post
    public): record its link, tell the member and announce it. TikTok
    doesn't report this itself."""
    url = tiktok.post_url(url)
    if not url:
        raise SubmissionError("Paste the post's tiktok.com link.")
    submission = _locked(submission_id)
    if submission.status != SubmissionStatus.DRAFTED:
        raise SubmissionError("This clip isn't in the TikTok drafts.", 409)
    _tiktok_live(submission, url, user)
    touched(submission.story_id)
    return submission


@transaction.atomic
def tiktok_published(submission_id: int, url: str) -> bool:
    """A direct post TikTok shows publicly: the same as Mark as posted,
    with no person. False when it was already recorded."""
    submission = _locked(submission_id)
    if submission.status != SubmissionStatus.PUBLISHING:
        return False
    _tiktok_live(submission, url, None)
    return True


def _tiktok_live(submission: Submission, url: str, user) -> None:
    # pylint: disable=import-outside-toplevel
    from discord.outbox import queue_channel_message

    now = timezone.now()
    caption = (
        TikTokPost.objects.filter(submission=submission)
        .values_list("caption", flat=True)
        .first()
    ) or ""
    TikTokPost.objects.filter(submission=submission).update(
        status=TikTokStatus.POSTED,
        posted_url=url,
        posted_by=user,
        posted_at=now,
    )
    submission.status = SubmissionStatus.PUBLISHED
    submission.save(update_fields=["status", "updated_at"])
    channel = PublishingSettings.get().tiktok_discord_channel_id.strip()
    if channel:
        queue_channel_message(
            channel,
            payload={
                # The approved caption, and nobody is pinged by the text.
                "content": (
                    f"New on TikTok, from {_credit(submission)}: "
                    f"**{caption[:200]}**\n{url}"
                ),
                "allowed_mentions": {"parse": []},
            },
            context=f"tiktok post {submission.pk} announcement",
        )
    tell_submitter(
        submission,
        "Your clip is on the alliance's TikTok",
        f"{submission.display_title}: {url}",
    )


# Files and messages ---------------------------------------------------------


def file_keys(submission: Submission) -> list[str]:
    keys = [
        submission.object_key,
        submission.thumbnail_key,
        submission.frame_sheet_key,
    ]
    for image in submission.images.all():
        keys += [image.original_key, image.rendered_key]
    return [k for k in keys if k]


def file_still_used(submission: Submission) -> bool:
    """Another channel of the same Short still needs this upload."""
    # A clip in the TikTok drafts and a private video are already on
    # their platform: they don't need the upload any more.
    return (
        Submission.objects.filter(object_key=submission.object_key)
        .exclude(pk=submission.pk)
        .filter(status__in=OPEN_STATUSES)
        .exclude(
            status__in=[SubmissionStatus.DRAFTED, SubmissionStatus.PRIVATE]
        )
        .exists()
    )


def delete_files_later(submission: Submission) -> None:
    # pylint: disable=import-outside-toplevel
    from publishing.tasks import delete_submission_files

    on_commit_enqueue(delete_submission_files, (submission.pk,))


def tell_submitter(submission: Submission, title: str, message: str) -> None:
    if submission.submitter_id is None:
        return
    notify_user(
        submission.submitter,
        SUBMISSION_KEY,
        {
            "title": title,
            "message": message,
            "url": site_url(MY_SUBMISSIONS_PATH),
        },
        idempotency_key=f"publishing:{submission.pk}:{title}",
    )


def superusers():
    return User.objects.filter(is_superuser=True, is_active=True)


def tell_superusers(title: str, message: str, key: str) -> None:
    """Setup notices (sign-ins to link again): superusers only."""
    notify_users(
        superusers(),
        QUEUE_KEY,
        {"title": title, "message": message, "url": site_url(SETUP_PATH)},
        idempotency_key=key,
    )


def approvers():
    """Superusers and whoever holds the approve permission (the Media
    Editors group)."""
    holds = Q(
        groups__permissions__codename="approve_submission",
        groups__permissions__content_type__app_label="publishing",
    ) | Q(
        user_permissions__codename="approve_submission",
        user_permissions__content_type__app_label="publishing",
    )
    return (
        User.objects.filter(is_active=True)
        .filter(Q(is_superuser=True) | holds)
        .distinct()
    )


def tell_approvers(title: str, message: str, key: str) -> None:
    notify_users(
        approvers(),
        QUEUE_KEY,
        {"title": title, "message": message, "url": site_url(APPROVALS_PATH)},
        idempotency_key=key,
    )
