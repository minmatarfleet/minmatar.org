"""Media worker tasks (the `media` queue, the `celery-media` service).

Everything that reads files or talks to B2, YouTube, Instagram or TikTok
runs here. Each task is safe to run twice: a retry continues the saved
YouTube session, publishes the saved Instagram containers or asks TikTok
about the saved upload, never a second post.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from urllib.parse import urlsplit

import requests
from celery.exceptions import SoftTimeLimitExceeded
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from app.cache import cache_set
from app.celery import app
from app.links import site_url
from app.safe_fetch import UnsafeAddress, pinned_to, public_address
from discord.outbox import on_commit_enqueue, queue_channel_message
from fleets.helpers.aar import attached_keys
from fleets.helpers.media import screenshot_keys
from publishing import (
    instagram,
    probe,
    service,
    specs,
    stats,
    storage,
    tiktok,
    youtube,
)
from publishing.credentials import NotLinked
from publishing.crypto import EncryptionNotConfigured
from publishing.models import (
    OPEN_STATUSES,
    InstagramPost,
    InstagramStatus,
    PublishingSettings,
    Submission,
    SubmissionImage,
    SubmissionKind,
    SubmissionSource,
    SubmissionStatus,
    TikTokPost,
    TikTokPrivacy,
    TikTokStatus,
    YouTubePost,
    YouTubeStatus,
)

logger = logging.getLogger(__name__)

HEARTBEAT_KEY = "publishing:media-worker"
HEARTBEAT_SECONDS = 15 * 60
UPLOAD_BUDGET_SECONDS = 40 * 60
FETCH_TIMEOUT = 60
MAX_UPLOAD_ATTEMPTS = 20
MAX_INSTAGRAM_ATTEMPTS = 10
MAX_TIKTOK_ATTEMPTS = 20
TIKTOK_PROCESSING_LIMIT = timedelta(hours=24)
STALE_DRAFT_AFTER = timedelta(days=14)


# Gate 2: the spec check ----------------------------------------------------


# A worker step only moves a submission on if nobody decided it meanwhile
# (a superuser may deny it while it is checked or fetched).
CHECK_STATES = (SubmissionStatus.UPLOADING, SubmissionStatus.CHECKING)
MAX_CHECK_ATTEMPTS = 3
STUCK_DRAFT_AFTER = timedelta(hours=2)


def _fail_check(submission: Submission, problems: list[str], fit: str):
    moved = Submission.objects.filter(
        pk=submission.pk, status__in=CHECK_STATES
    ).update(
        status=SubmissionStatus.FAILED_CHECK,
        spec_problems=problems,
        fit_line=fit[:300],
        updated_at=timezone.now(),
    )
    service.delete_files_later(submission)
    if not moved:
        return
    submission.status = SubmissionStatus.FAILED_CHECK
    # pylint: disable-next=import-outside-toplevel
    from publishing.stories import settle

    # Its siblings may all be decided now (a Short whose Reel failed).
    transaction.on_commit(lambda: settle(submission.story_id))
    service.tell_submitter(
        submission,
        "Your submission didn't pass the check",
        f"{submission.display_title}: {fit}",
    )


def _check_video(submission: Submission, bucket) -> None:
    size = bucket.size(submission.object_key)
    if size is None:
        _fail_check(
            submission,
            ["the file never arrived."],
            "Doesn't fit: the file never arrived.",
        )
        return
    etag = bucket.etag(submission.object_key)
    url = bucket.presign_get(submission.object_key)
    data = probe.probe(url)
    check = {
        SubmissionKind.CLIP: specs.check_clip,
        SubmissionKind.REEL: specs.check_reel,
    }.get(submission.kind, specs.check_video)
    result = check(data, size)
    submission.probe = {
        "format": data.get("format", {}),
        "streams": data.get("streams", []),
    }
    submission.size_bytes = size
    if not result.ok:
        Submission.objects.filter(pk=submission.pk).update(
            probe=submission.probe, size_bytes=size
        )
        _fail_check(submission, result.problems, result.fit_line())
        return
    frames = [
        probe.frame_at(url, t)
        for t in probe.frame_times(
            result.seconds, probe.SHEET_COLUMNS * probe.SHEET_ROWS
        )
    ]
    thumbnail = probe.frame_at(url, result.seconds * 0.1, width=1280)
    if bucket.etag(submission.object_key) != etag:
        _fail_check(
            submission,
            ["the file changed while it was being checked."],
            "Doesn't fit: the file changed while it was being checked.",
        )
        return
    submission.checked_etag = etag or ""
    prefix = f"derived/{submission.pk}"
    submission.thumbnail_key = storage.new_key(prefix, "jpg")
    submission.frame_sheet_key = storage.new_key(prefix, "jpg")
    bucket.write(submission.thumbnail_key, thumbnail, "image/jpeg")
    bucket.write(
        submission.frame_sheet_key, probe.frame_sheet(frames), "image/jpeg"
    )
    submission.is_short = result.is_short
    submission.fit_line = result.fit_line()
    submission.spec_problems = result.notes
    _now_waiting(
        submission,
        bucket,
        written=[submission.thumbnail_key, submission.frame_sheet_key],
        fields=[
            "probe",
            "size_bytes",
            "checked_etag",
            "thumbnail_key",
            "frame_sheet_key",
            "is_short",
            "fit_line",
            "spec_problems",
        ],
    )


def _check_screenshots(submission: Submission, bucket) -> None:
    s = specs.spec()
    images = list(submission.images.all())
    written = []
    for image in images:
        try:
            data = bucket.read(image.original_key, s["image_max_bytes"])
            picture = specs.open_image(data)
            result = specs.check_image(picture, len(data))
            problem = result.problem
            rendered = None if problem else specs.render_for_instagram(picture)
        except ValueError as e:
            problem = str(e)
        if problem:
            problem = f"image {image.position + 1}: {problem}"
            for key in written:
                bucket.delete(key)
            _fail_check(submission, [problem], f"Doesn't fit: {problem}")
            return
        out = specs.open_image(rendered)
        image.width, image.height = result.width, result.height
        image.size_bytes = len(data)
        image.rendered_key = storage.new_key(
            f"rendered/{submission.pk}", "jpg"
        )
        image.rendered_width, image.rendered_height = out.size
        image.rendered_size = len(rendered)
        bucket.write(image.rendered_key, rendered, "image/jpeg")
        written.append(image.rendered_key)
        image.save()
    submission.fit_line = specs.screenshots_fit_line(len(images), [])
    _now_waiting(submission, bucket, written=written, fields=["fit_line"])


def _now_waiting(submission: Submission, bucket, written, fields) -> None:
    values = {name: getattr(submission, name) for name in fields}
    moved = Submission.objects.filter(
        pk=submission.pk, status=SubmissionStatus.CHECKING
    ).update(
        status=SubmissionStatus.WAITING, updated_at=timezone.now(), **values
    )
    if not moved:
        # Decided while it was checked: what this run wrote goes too.
        for key in written:
            bucket.delete(key)
        return
    submission.status = SubmissionStatus.WAITING
    # Arrivals within 15 minutes are batched into one DM per superuser.
    on_commit_enqueue(notify_new_arrivals, countdown=15 * 60)


@app.task(exclusive=30 * 60, soft_time_limit=20 * 60, time_limit=25 * 60)
def check_submission(submission_id: int):
    submission = Submission.objects.filter(
        pk=submission_id, status=SubmissionStatus.CHECKING
    ).first()
    if submission is None:
        return "gone"
    Submission.objects.filter(pk=submission.pk).update(
        check_attempts=F("check_attempts") + 1, updated_at=timezone.now()
    )
    submission.check_attempts += 1
    if submission.check_attempts > MAX_CHECK_ATTEMPTS:
        _fail_check(
            submission,
            ["the check kept failing."],
            "Doesn't fit: the check couldn't read the file. Try exporting "
            "it again.",
        )
        return submission.status
    bucket = storage.storage()
    try:
        if submission.kind == SubmissionKind.SCREENSHOTS:
            _check_screenshots(submission, bucket)
        else:
            _check_video(submission, bucket)
    except (probe.ProbeError, storage.StorageError) as e:
        _fail_check(submission, [str(e)], f"Doesn't fit: {e}")
    except SoftTimeLimitExceeded:
        _fail_check(
            submission,
            ["the check took too long."],
            "Doesn't fit: the check took too long. Try a smaller file.",
        )
    return submission.status


class _Limited:
    """A response stream that stops past `limit` bytes."""

    def __init__(self, raw, limit: int):
        self.raw, self.limit, self.read_bytes = raw, limit, 0

    def read(self, size=-1):
        chunk = self.raw.read(size if size and size > 0 else 1024 * 1024)
        self.read_bytes += len(chunk or b"")
        if self.read_bytes > self.limit:
            raise storage.StorageError("The file is larger than allowed.")
        return chunk


def fetch_into_bucket(url: str, key: str, allowed: dict, limit: int, bucket):
    service.check_source_url(url)
    host = urlsplit(url).hostname
    try:
        address = public_address(host)
    except UnsafeAddress as exc:
        raise storage.StorageError(f"That host isn't public: {host}") from exc
    # Connect to the address just checked, not to a second lookup. The pin
    # ends once connected: the bucket upload below goes to another host.
    with pinned_to(host, address):
        reply = requests.get(
            url, stream=True, timeout=FETCH_TIMEOUT, allow_redirects=False
        )
    with reply:
        if reply.status_code != 200:
            raise storage.StorageError(
                f"The link answered {reply.status_code}."
            )
        content_type = (reply.headers.get("Content-Type") or "").split(";")[0]
        if content_type not in allowed:
            raise storage.StorageError(
                f"The link isn't a {', '.join(allowed)} file."
            )
        bucket.upload_stream(key, _Limited(reply.raw, limit), content_type)
        return content_type, bucket.size(key) or 0


@app.task(exclusive=60 * 60, soft_time_limit=50 * 60, time_limit=55 * 60)
def fetch_agent_media(submission_id: int):
    submission = Submission.objects.filter(
        pk=submission_id, status=SubmissionStatus.UPLOADING
    ).first()
    if submission is None:
        return "gone"
    bucket = storage.storage()
    s = specs.spec()
    try:
        if submission.kind != SubmissionKind.SCREENSHOTS:
            key = storage.new_key(f"incoming/{submission.pk}", "video")
            content_type, size = fetch_into_bucket(
                submission.source_urls[0],
                key,
                specs.VIDEO_TYPES,
                s[
                    {
                        SubmissionKind.CLIP: "clip_max_bytes",
                        SubmissionKind.REEL: "reel_max_bytes",
                    }.get(submission.kind, "video_max_bytes")
                ],
                bucket,
            )
            Submission.objects.filter(pk=submission.pk).update(
                object_key=key, content_type=content_type, size_bytes=size
            )
        else:
            for position, url in enumerate(submission.source_urls):
                key = storage.new_key(f"incoming/{submission.pk}", "img")
                content_type, size = fetch_into_bucket(
                    url, key, specs.IMAGE_TYPES, s["image_max_bytes"], bucket
                )
                SubmissionImage.objects.update_or_create(
                    submission=submission,
                    position=position,
                    defaults={
                        "original_key": key,
                        "content_type": content_type,
                        "size_bytes": size,
                    },
                )
    except (
        storage.StorageError,
        service.SubmissionError,
        requests.RequestException,
        SoftTimeLimitExceeded,
    ) as e:
        _fail_check(submission, [str(e)], f"Doesn't fit: {e}")
        return "failed"
    moved = Submission.objects.filter(
        pk=submission.pk, status=SubmissionStatus.UPLOADING
    ).update(status=SubmissionStatus.CHECKING, updated_at=timezone.now())
    if not moved:
        service.delete_files_later(submission)
        return "decided"
    check_submission.delay(submission.pk)
    return "fetched"


# Telling superusers ---------------------------------------------------------


def _queue_summary() -> str:
    waiting = Submission.objects.filter(status=SubmissionStatus.WAITING)
    # A private video with a slot goes public by itself (publish_due).
    private = Submission.objects.filter(
        status=SubmissionStatus.PRIVATE, youtube_post__publish_at__isnull=True
    )
    parts = []
    if waiting.exists():
        oldest = waiting.order_by("created_at").first()
        review = service.latest_review(oldest)
        advice = (
            f" Agent says: {review.get_recommendation_display()}."
            if review
            else " No agent review yet."
        )
        parts.append(
            f"{waiting.count()} waiting for a decision; the oldest is "
            f'"{oldest.display_title}" from '
            f"{oldest.created_at:%d %b}.{advice}"
        )
    if private.exists():
        parts.append(
            f"{private.count()} private on YouTube, waiting to be made public."
        )
    drafted = Submission.objects.filter(status=SubmissionStatus.DRAFTED)
    if drafted.exists():
        parts.append(
            f"{drafted.count()} in the TikTok drafts, waiting to be posted "
            "from the app."
        )
    return " ".join(parts)


@app.task(cooldown=10 * 60)
def notify_new_arrivals():
    """Arrivals within 15 minutes go out as one DM per superuser."""
    row = PublishingSettings.get()
    since = row.arrivals_notified_at or (timezone.now() - timedelta(days=1))
    new = Submission.objects.filter(
        status=SubmissionStatus.WAITING, updated_at__gt=since
    ).count()
    now = timezone.now()
    PublishingSettings.objects.filter(pk=row.pk).update(
        arrivals_notified_at=now
    )
    if not new:
        return 0
    service.tell_approvers(
        f"{new} new media submission{'s' if new != 1 else ''} to review",
        _queue_summary(),
        f"publishing:arrivals:{now:%Y%m%d%H%M}",
    )
    return new


@app.task(exclusive=10 * 60)
def remind_superusers():
    summary = _queue_summary()
    if not summary:
        return False
    service.tell_approvers(
        "Media waiting for you",
        summary,
        f"publishing:daily:{timezone.now():%Y%m%d}",
    )
    return True


# YouTube ----------------------------------------------------------------------


def _publishing_failed(submission: Submission, post, error: str) -> None:
    post.status = "failed"
    post.last_error = error[:500]
    post.save(update_fields=["status", "last_error", "updated_at"])
    Submission.objects.filter(pk=submission.pk).update(
        status=SubmissionStatus.FAILED
    )
    service.tell_approvers(
        "Publishing failed",
        f"{submission.display_title}: {error}. Retry or discard it on the "
        "approvals page.",
        # A Retry starts attempts again, so the time keeps each failure's
        # notice its own.
        f"publishing:failed:{submission.pk}:{post.attempts}:"
        f"{timezone.now():%Y%m%d%H%M%S}",
    )


def _file_is_the_checked_one(submission: Submission, post) -> bool:
    """False, with the post failed, when the file isn't the one checked."""
    try:
        service.require_checked_file(submission, storage.storage())
    except storage.StorageError as e:
        _publishing_failed(submission, post, str(e))
        return False
    return True


@app.task(exclusive=60 * 60, soft_time_limit=50 * 60, time_limit=55 * 60)
def upload_youtube(submission_id: int):
    post = (
        YouTubePost.objects.select_related("submission")
        .filter(submission_id=submission_id, status=YouTubeStatus.UPLOADING)
        .first()
    )
    if post is None or post.submission.status != SubmissionStatus.PUBLISHING:
        return "nothing to do"
    submission = post.submission
    if post.attempts >= MAX_UPLOAD_ATTEMPTS:
        # Every failure path ends here, including errors no branch below names.
        _publishing_failed(
            submission, post, post.last_error or "Too many upload attempts."
        )
        return "error"
    if not _file_is_the_checked_one(submission, post):
        return "error"
    post.attempts += 1
    post.save(update_fields=["attempts", "updated_at"])
    try:
        if not post.session_uri:
            post.session_uri = youtube.start_session(
                post, post.total_bytes, submission.content_type
            )
            post.save(update_fields=["session_uri", "updated_at"])
        done = youtube.upload_next_chunks(
            post,
            storage.storage(),
            submission.object_key,
            UPLOAD_BUDGET_SECONDS,
        )
    except youtube.YouTubeError as e:
        if "expired" in str(e):
            # A new session starts from the first byte; YouTube kept nothing.
            post.session_uri = ""
            post.bytes_sent = 0
        post.last_error = str(e)[:500]
        post.save(
            update_fields=[
                "session_uri",
                "bytes_sent",
                "last_error",
                "updated_at",
            ]
        )
        if not e.retry or post.attempts >= MAX_UPLOAD_ATTEMPTS:
            _publishing_failed(submission, post, str(e))
        return "error"
    except (
        NotLinked,
        EncryptionNotConfigured,
        storage.StorageError,
        storage.StorageNotConfigured,
    ) as e:
        _publishing_failed(submission, post, str(e))
        return "error"
    if not done:
        return "continuing"  # the reconciler queues the next stretch
    post.status = YouTubeStatus.PROCESSING
    post.last_error = ""
    post.save(update_fields=["status", "last_error", "updated_at"])
    return post.video_id


@app.task(exclusive=10 * 60)
def check_youtube_processing():
    """Videos YouTube is processing: once ready, a superuser takes a look."""
    done = 0
    for post in YouTubePost.objects.select_related("submission").filter(
        status=YouTubeStatus.PROCESSING
    ):
        try:
            state = youtube.processing_state(post.video_id)
        except (youtube.YouTubeError, NotLinked, EncryptionNotConfigured) as e:
            logger.warning("YouTube processing check failed: %s", e)
            continue
        post.processing_status = state
        if state == "succeeded":
            post.status = YouTubeStatus.PRIVATE
            Submission.objects.filter(pk=post.submission_id).update(
                status=SubmissionStatus.PRIVATE
            )
            done += 1
            if post.publish_at:
                # publish_due makes it public at its slot; nobody checks it.
                post.save(
                    update_fields=["processing_status", "status", "updated_at"]
                )
                continue
            service.tell_approvers(
                "A video is private on YouTube, ready to check",
                f"{post.submission.display_title}: watch it, check YouTube "
                f"Studio for copyright claims, then make it public. {post.url}",
                f"publishing:private:{post.submission_id}",
            )
        elif state in (
            "failed",
            "rejected",
            "deleted",
            "terminated",
            "missing",
        ):
            post.save(update_fields=["processing_status", "updated_at"])
            _publishing_failed(
                post.submission, post, f"YouTube processing {state}"
            )
            continue
        post.save(update_fields=["processing_status", "status", "updated_at"])
    return done


def _official_youtube_account():
    # pylint: disable=import-outside-toplevel
    from creators.models import CreatorProvider
    from creators.official import official_accounts

    return official_accounts().filter(provider=CreatorProvider.YOUTUBE).first()


@app.task(exclusive=10 * 60, soft_time_limit=5 * 60)
def make_youtube_public(submission_id: int):
    post = (
        YouTubePost.objects.select_related("submission")
        .filter(submission_id=submission_id)
        .first()
    )
    if post is None or post.status == YouTubeStatus.PUBLIC:
        return "done"
    submission = post.submission
    try:
        youtube.make_public(post)
    except (youtube.YouTubeError, NotLinked, EncryptionNotConfigured) as e:
        post.last_error = str(e)[:500]
        # A scheduled slot doesn't retry by itself every run: the video
        # waits, private, for Make public.
        post.publish_at = None
        post.save(update_fields=["last_error", "publish_at", "updated_at"])
        Submission.objects.filter(pk=submission.pk).update(
            status=SubmissionStatus.PRIVATE
        )
        service.tell_approvers(
            "Couldn't make a video public",
            f"{submission.display_title}: {e}",
            f"publishing:public-failed:{submission.pk}:{timezone.now():%H%M}",
        )
        return "error"
    post.status = YouTubeStatus.PUBLIC
    post.made_public_at = timezone.now()
    post.save(update_fields=["status", "made_public_at", "updated_at"])
    Submission.objects.filter(pk=submission.pk).update(
        status=SubmissionStatus.PUBLISHED
    )
    # YouTube confirmed: the file isn't kept.
    delete_submission_files.delay(submission.pk)
    service.tell_submitter(
        submission,
        "Your video is on the alliance's YouTube",
        f"{submission.display_title}: {post.url}",
    )
    announce_youtube_now.delay()
    return post.video_id


@app.task(cooldown=60)
def announce_youtube_now():
    """Pick up the new public video now, not at the hourly sync, so its
    Discord announcement (creators.announce) goes out at once."""
    # pylint: disable=import-outside-toplevel
    from creators.service import sync_youtube_videos

    account = _official_youtube_account()
    if account is None:
        return 0
    return sync_youtube_videos(account)


@app.task(exclusive=10 * 60, soft_time_limit=5 * 60)
def discard_youtube(submission_id: int):
    submission = Submission.objects.filter(pk=submission_id).first()
    if submission is None:
        return "gone"
    post = YouTubePost.objects.filter(submission=submission).first()
    if post and post.video_id and post.status != YouTubeStatus.DISCARDED:
        try:
            youtube.delete_video(post.video_id)
        except (youtube.YouTubeError, NotLinked, EncryptionNotConfigured) as e:
            # The reconciler tries again; the submitter hears once it's gone.
            post.last_error = str(e)[:500]
            post.save(update_fields=["last_error", "updated_at"])
            return "retry"
    if post:
        post.status = YouTubeStatus.DISCARDED
        post.save(update_fields=["status", "updated_at"])
    delete_submission_files.delay(submission.pk)
    service.tell_submitter(
        submission,
        {
            SubmissionKind.VIDEO: "Your video wasn't published",
            SubmissionKind.CLIP: "Your clip wasn't posted",
            SubmissionKind.REEL: "Your Reel wasn't posted",
        }.get(submission.kind, "Your screenshots weren't posted"),
        f"{submission.display_title}: {submission.decision_note}",
    )
    return "discarded"


# Instagram --------------------------------------------------------------------


@app.task(exclusive=15 * 60, soft_time_limit=10 * 60)
def post_instagram(submission_id: int):
    post = (
        InstagramPost.objects.select_related("submission")
        .filter(submission_id=submission_id)
        .exclude(
            status__in=[InstagramStatus.PUBLISHED, InstagramStatus.FAILED]
        )
        .first()
    )
    if post is None or post.submission.status != SubmissionStatus.PUBLISHING:
        return "nothing to do"
    submission = post.submission
    if post.attempts >= MAX_INSTAGRAM_ATTEMPTS:
        _publishing_failed(
            submission, post, post.last_error or "Too many posting attempts."
        )
        return "error"
    if submission.kind == SubmissionKind.REEL and (
        not _file_is_the_checked_one(submission, post)
    ):
        return "error"
    post.attempts += 1
    post.save(update_fields=["attempts", "updated_at"])
    try:
        bucket = storage.storage()
        state = "expired"
        if post.container_ids:
            state = instagram.publish_container(post)
        if state == "expired" and submission.kind == SubmissionKind.REEL:
            instagram.make_reel_container(
                post,
                bucket.presign_get(
                    submission.object_key, storage.INSTAGRAM_GET_SECONDS
                ),
            )
            post.status = InstagramStatus.CONTAINERS
            post.save(update_fields=["status", "updated_at"])
            state = instagram.publish_container(post)
        elif state == "expired":
            images = [
                {
                    "url": bucket.presign_get(
                        image.rendered_key, storage.INSTAGRAM_GET_SECONDS
                    ),
                    "alt_text": image.alt_text,
                }
                for image in submission.images.all()
            ]
            instagram.make_containers(post, images)
            post.status = InstagramStatus.CONTAINERS
            post.save(update_fields=["status", "updated_at"])
            state = instagram.publish_container(post)
    except instagram.InstagramError as e:
        post.last_error = str(e)[:500]
        post.save(update_fields=["last_error", "updated_at"])
        if not e.retry or post.attempts >= MAX_INSTAGRAM_ATTEMPTS:
            _publishing_failed(submission, post, str(e))
        return "error"
    except (
        NotLinked,
        EncryptionNotConfigured,
        storage.StorageError,
        storage.StorageNotConfigured,
    ) as e:
        _publishing_failed(submission, post, str(e))
        return "error"
    if state != "published":
        return state  # the reconciler tries again shortly
    post.status = InstagramStatus.PUBLISHED
    post.last_error = ""
    post.save(update_fields=["status", "last_error", "updated_at"])
    Submission.objects.filter(pk=submission.pk).update(
        status=SubmissionStatus.PUBLISHED
    )
    delete_submission_files.delay(submission.pk)
    link = post.permalink or "https://www.instagram.com/"
    channel = PublishingSettings.get().instagram_discord_channel_id.strip()
    if channel:
        queue_channel_message(
            channel,
            payload={
                # The approved caption, and nobody is pinged by the text.
                "content": (
                    f"New on Instagram, shot by {submission.credit_name}: "
                    f"**{post.caption[:200]}**\n{link}"
                ),
                "allowed_mentions": {"parse": []},
            },
            context=f"instagram post {post.pk} announcement",
        )
    service.tell_submitter(
        submission,
        (
            "Your Reel is on the alliance's Instagram"
            if submission.kind == SubmissionKind.REEL
            else "Your screenshots are on the alliance's Instagram"
        ),
        f"{submission.display_title}: {link}",
    )
    return post.media_id


# TikTok -----------------------------------------------------------------------


def _tiktok_has_it(post: TikTokPost) -> bool:
    """Ask TikTok about the saved upload before sending anything again: a
    worker killed after the last chunk must not make a second draft. Also
    moves the post on to what TikTok says it holds."""
    if not post.publish_id:
        return False
    try:
        state = tiktok.fetch_status(post.publish_id)
    except tiktok.TikTokError as e:
        if e.retry:
            raise
        state = {}  # TikTok doesn't know it: the upload never finished.
    status = state.get("status", "")
    if status in (tiktok.SEND_TO_USER_INBOX, tiktok.PUBLISH_COMPLETE):
        return True
    if status == tiktok.PROCESSING_UPLOAD and "uploaded_bytes" in state:
        uploaded = int(state.get("uploaded_bytes") or 0)
        if uploaded >= post.total_bytes:
            return True
        if post.chunk_size:
            # Resume where TikTok is, not where this row last saved.
            post.bytes_sent = (uploaded // post.chunk_size) * post.chunk_size
    elif status != tiktok.PROCESSING_UPLOAD:
        # Failed or unknown: never send chunks into it; start a new one.
        post.upload_url = ""
        post.bytes_sent = 0
    return False


@app.task(exclusive=60 * 60, soft_time_limit=50 * 60, time_limit=55 * 60)
def upload_tiktok(submission_id: int):
    """Send an approved clip to the TikTok account's drafts."""
    post = (
        TikTokPost.objects.select_related("submission")
        .filter(submission_id=submission_id, status=TikTokStatus.UPLOADING)
        .first()
    )
    if post is None or post.submission.status != SubmissionStatus.PUBLISHING:
        return "nothing to do"
    submission = post.submission
    if post.attempts >= MAX_TIKTOK_ATTEMPTS:
        _publishing_failed(
            submission, post, post.last_error or "Too many upload attempts."
        )
        return "error"
    if not _file_is_the_checked_one(submission, post):
        return "error"
    post.attempts += 1
    post.save(update_fields=["attempts", "updated_at"])
    try:
        if not _tiktok_has_it(post):
            if not tiktok.upload_fresh(post):
                tiktok.start_upload(post)
            tiktok.upload_chunks(
                post,
                storage.storage(),
                submission.object_key,
                submission.content_type,
            )
    except tiktok.TikTokError as e:
        fields = ["last_error", "updated_at"]
        if e.code in (tiktok.TOO_MANY_DRAFTS, tiktok.TOO_MANY_POSTS):
            # TikTok's daily caps: waiting isn't a failed attempt.
            post.attempts -= 1
            fields.append("attempts")
        if e.code == "restart":
            # TikTok lost the upload or its URL expired: start a new one.
            post.upload_url = ""
            post.bytes_sent = 0
            fields += ["upload_url", "bytes_sent"]
        post.last_error = str(e)[:500]
        post.save(update_fields=fields)
        if not e.retry or post.attempts >= MAX_TIKTOK_ATTEMPTS:
            _publishing_failed(submission, post, str(e))
        return "error"
    except (
        NotLinked,
        EncryptionNotConfigured,
        storage.StorageError,
        storage.StorageNotConfigured,
    ) as e:
        _publishing_failed(submission, post, str(e))
        return "error"
    post.status = TikTokStatus.PROCESSING
    post.bytes_sent = post.total_bytes
    post.uploaded_at = timezone.now()
    post.last_error = ""
    post.save(
        update_fields=[
            "status",
            "bytes_sent",
            "uploaded_at",
            "last_error",
            "updated_at",
        ]
    )
    return post.publish_id


def _now_in_drafts(post: TikTokPost) -> None:
    """In the account's drafts, or posted privately: either way a person
    finishes it in the app and pastes the link."""
    now = timezone.now()
    moved = Submission.objects.filter(
        pk=post.submission_id, status=SubmissionStatus.PUBLISHING
    ).update(status=SubmissionStatus.DRAFTED, updated_at=now)
    if moved:
        post.status = (
            TikTokStatus.AWAITING_LINK
            if post.direct
            else TikTokStatus.IN_DRAFTS
        )
        post.in_drafts_at = now
        post.save(
            update_fields=[
                "status",
                "tiktok_status",
                "in_drafts_at",
                "updated_at",
            ]
        )
        # TikTok has the file: the bucket's copy goes.
        delete_submission_files.delay(post.submission_id)
        if post.direct and post.privacy_level == TikTokPrivacy.ONLY_ME:
            service.tell_approvers(
                "A clip is on TikTok, private",
                f"{post.submission.display_title}: TikTok posted it for "
                "the account only. Make it public in the TikTok app, then "
                "paste its link on the approvals page.",
                f"publishing:drafted:{post.submission_id}",
            )
        elif post.direct:
            service.tell_approvers(
                "A clip is on TikTok without its link",
                f"{post.submission.display_title}: TikTok posted it but "
                "hasn't given its link. Copy it from the TikTok app and "
                "paste it on the approvals page.",
                f"publishing:drafted:{post.submission_id}",
            )
        else:
            service.tell_approvers(
                "A clip is in the TikTok drafts",
                f"{post.submission.display_title}: post it from the TikTok "
                "app with the caption on the approvals page, then paste its "
                "link there.",
                f"publishing:drafted:{post.submission_id}",
            )


def _published(post: TikTokPost, state: dict) -> bool:
    """TikTok finished a direct post. True once it is settled: live with
    its link, or private (or public with no link in time), waiting for a
    person."""
    url = tiktok.public_post_url(post, state)
    if url:
        post.save(update_fields=["tiktok_status"])
        if service.tiktok_published(post.submission_id, url):
            delete_submission_files.delay(post.submission_id)
        return True
    if (
        post.privacy_level != TikTokPrivacy.ONLY_ME
        and not _processing_too_long(post)
    ):
        # Public posts show their id once TikTok's checks pass.
        post.save(update_fields=["tiktok_status"])
        return False
    _now_in_drafts(post)
    return True


def _processing_too_long(post: TikTokPost) -> bool:
    started = post.uploaded_at or post.updated_at
    return timezone.now() - started > TIKTOK_PROCESSING_LIMIT


@app.task(exclusive=10 * 60)
def check_tiktok_status():
    """Uploaded clips TikTok is processing: a direct post goes live with
    its link; a draft, or a private post, waits for a superuser to finish
    it in the app."""
    done = 0
    for post in TikTokPost.objects.select_related("submission").filter(
        status=TikTokStatus.PROCESSING
    ):
        try:
            state = tiktok.fetch_status(post.publish_id)
        except (tiktok.TikTokError, NotLinked, EncryptionNotConfigured) as e:
            logger.warning("TikTok status check failed: %s", e)
            if _processing_too_long(post):
                _publishing_failed(
                    post.submission, post, f"TikTok status unknown: {e}"
                )
            continue
        status = state.get("status", "")
        post.tiktok_status = status[:32]
        if post.direct and status == tiktok.PUBLISH_COMPLETE:
            done += _published(post, state)
        elif not post.direct and status in (
            tiktok.SEND_TO_USER_INBOX,
            tiktok.PUBLISH_COMPLETE,
        ):
            _now_in_drafts(post)
            done += 1
        elif status == tiktok.FAILED:
            post.save(update_fields=["tiktok_status", "updated_at"])
            _publishing_failed(
                post.submission,
                post,
                f"TikTok failed the clip ({state.get('fail_reason') or 'no reason given'})",
            )
        elif _processing_too_long(post):
            post.save(update_fields=["tiktok_status"])
            _publishing_failed(
                post.submission, post, "TikTok never finished processing it"
            )
        else:
            post.save(update_fields=["tiktok_status"])
    return done


@app.task(exclusive=60 * 60)
def refresh_tiktok_token():
    """Daily: new tokens, and a warning before the refresh token ends."""
    try:
        credential = tiktok.refresh(force=True)
    except NotLinked:
        return "not linked"
    except (tiktok.TikTokError, EncryptionNotConfigured) as e:
        if getattr(e, "retry", False):
            raise  # TikTok was down; tomorrow's run or the next upload retries.
        service.tell_superusers(
            "The TikTok sign-in needs linking again",
            f"{e}. Press Connect under TikTok on the publishing setup page.",
            f"publishing:tt-refresh:{timezone.now():%Y%m%d}",
        )
        raise
    if tiktok.refresh_ends_soon(credential):
        service.tell_superusers(
            "Link TikTok again soon",
            "The TikTok sign-in ends on "
            f"{credential.refresh_expires_at:%d %b %Y}. Press Connect under "
            "TikTok on the publishing setup page before then.",
            f"publishing:tt-ending:{credential.refresh_expires_at:%Y%m%d}",
        )
    return "ok"


@app.task(exclusive=60 * 60)
def flag_stale_tiktok_drafts():
    """Drafts nobody posted in 14 days: superusers hear once."""
    now = timezone.now()
    flagged = 0
    for post in TikTokPost.objects.select_related("submission").filter(
        status__in=[TikTokStatus.IN_DRAFTS, TikTokStatus.AWAITING_LINK],
        submission__status=SubmissionStatus.DRAFTED,
        in_drafts_at__lt=now - STALE_DRAFT_AFTER,
        stale_flagged_at__isnull=True,
    ):
        TikTokPost.objects.filter(pk=post.pk).update(stale_flagged_at=now)
        service.tell_approvers(
            "A TikTok draft has waited 14 days",
            f"{post.submission.display_title}: post it from the TikTok app "
            "and paste its link, or press Not posting it.",
            f"publishing:tt-stale:{post.submission_id}",
        )
        flagged += 1
    return flagged


# Stories ----------------------------------------------------------------------


@app.task(exclusive=4 * 60)
def publish_due():
    """Send what an approved story scheduled for now or earlier: Instagram
    posts and TikTok drafts start, processed videos go public, and the
    #news version posts. Each is claimed under a row lock, so a second run
    never sends one twice."""
    # pylint: disable=import-outside-toplevel
    from publishing import stories

    stories.adopt_orphans()
    now = timezone.now()
    sent = 0
    for submission_id in list(stories.due_submissions(now)):
        sent += stories.start_due_submission(submission_id)
    for submission_id in list(stories.due_videos(now)):
        sent += stories.start_due_video(submission_id)
    for story_id in list(stories.due_discord(now)):
        sent += stories.send_due_discord(story_id)
    return sent


# Upkeep -----------------------------------------------------------------------


@app.task(exclusive=9 * 60)
def reconcile_publishing():
    """Resume what a deploy or a killed worker left half done."""
    stale = timezone.now() - timedelta(minutes=5)
    queued = 0
    for submission_id in YouTubePost.objects.filter(
        status=YouTubeStatus.UPLOADING,
        submission__status=SubmissionStatus.PUBLISHING,
        updated_at__lt=stale,
    ).values_list("submission_id", flat=True):
        upload_youtube.delay(submission_id)
        queued += 1
    for submission_id in InstagramPost.objects.filter(
        status__in=[InstagramStatus.PENDING, InstagramStatus.CONTAINERS],
        submission__status=SubmissionStatus.PUBLISHING,
        updated_at__lt=stale,
    ).values_list("submission_id", flat=True):
        post_instagram.delay(submission_id)
        queued += 1
    for submission_id in (
        TikTokPost.objects.filter(
            status=TikTokStatus.UPLOADING,
            submission__status=SubmissionStatus.PUBLISHING,
            updated_at__lt=stale,
        )
        # At TikTok's draft cap: try hourly, not every 10 minutes.
        .exclude(
            last_error__contains=tiktok.DRAFT_CAP_MESSAGE,
            updated_at__gt=timezone.now() - timedelta(hours=1),
        ).values_list("submission_id", flat=True)
    ):
        upload_tiktok.delay(submission_id)
        queued += 1
    for submission_id in Submission.objects.filter(
        status=SubmissionStatus.CHECKING, updated_at__lt=stale
    ).values_list("pk", flat=True):
        check_submission.delay(submission_id)
        queued += 1
    # Make public was pressed but the task was lost: the post is still private.
    for submission_id in YouTubePost.objects.filter(
        status__in=[YouTubeStatus.PRIVATE],
        submission__status=SubmissionStatus.PUBLISHING,
        updated_at__lt=stale,
    ).values_list("submission_id", flat=True):
        make_youtube_public.delay(submission_id)
        queued += 1
    # Discarded, but YouTube's delete failed: try it again.
    for submission_id in (
        YouTubePost.objects.filter(
            submission__status=SubmissionStatus.DISCARDED,
            updated_at__lt=stale,
        )
        .exclude(status=YouTubeStatus.DISCARDED)
        .exclude(video_id="")
        .values_list("submission_id", flat=True)
    ):
        discard_youtube.delay(submission_id)
        queued += 1
    # An agent draft whose fetch died without failing it.
    for submission in Submission.objects.filter(
        status=SubmissionStatus.UPLOADING,
        source=SubmissionSource.AGENT,
        updated_at__lt=timezone.now() - STUCK_DRAFT_AFTER,
    ):
        _fail_check(
            submission,
            ["the media links couldn't be fetched."],
            "Doesn't fit: the media links couldn't be fetched.",
        )
    return queued


@app.task(soft_time_limit=5 * 60)
def delete_submission_files(submission_id: int):
    submission = Submission.objects.filter(pk=submission_id).first()
    if submission is None:
        return 0
    bucket = storage.storage()
    keys = service.file_keys(submission)
    if submission.object_key and service.file_still_used(submission):
        # A Short's other channels still need the upload.
        keys.remove(submission.object_key)
    for key in keys:
        bucket.delete(key)
    Submission.objects.filter(pk=submission.pk).update(
        files_deleted_at=timezone.now()
    )
    return len(keys)


@app.task(exclusive=60 * 60)
def auto_deny_stale():
    """Waiting 30 days: denied, with a warning a week before. A story left
    with nothing to decide closes too."""
    # pylint: disable=import-outside-toplevel
    from publishing import stories

    now = timezone.now()
    denied = 0
    for submission in Submission.objects.filter(
        status=SubmissionStatus.WAITING,
        created_at__lt=now - service.AUTO_DENY_AFTER,
    ):
        try:
            service.deny(
                submission.pk,
                None,
                "Nobody decided within 30 days, so it was closed. You're "
                "welcome to send it again.",
            )
            denied += 1
        except service.SubmissionError:
            continue
        stories.settle(submission.story_id)
    stories.close_stale(now - service.AUTO_DENY_AFTER)
    warn = Submission.objects.filter(
        status=SubmissionStatus.WAITING,
        created_at__lt=now - service.AUTO_DENY_WARNING,
        auto_deny_warned_at__isnull=True,
    )
    for submission in warn:
        with transaction.atomic():
            Submission.objects.filter(pk=submission.pk).update(
                auto_deny_warned_at=now
            )
            service.tell_submitter(
                submission,
                "Your submission closes in a week",
                f"{submission.display_title} is still waiting for a decision.",
            )
        service.tell_approvers(
            "A submission closes in a week",
            f"{submission.display_title} has waited 23 days.",
            f"publishing:warn:{submission.pk}",
        )
    return denied


@app.task(exclusive=60 * 60, soft_time_limit=20 * 60)
def sweep_orphan_files():
    """Objects older than 30 days with no open submission are deleted. A
    fleet keeps the screenshots its pilots shared and its report's."""
    bucket = storage.storage()
    live = {*attached_keys(), *screenshot_keys()}
    for submission in Submission.objects.filter(
        status__in=OPEN_STATUSES
    ).prefetch_related("images"):
        live.update(service.file_keys(submission))
    deleted = 0
    for key in bucket.keys_older_than(storage.stale_cutoff(30)):
        if key not in live:
            bucket.delete(key)
            deleted += 1
    return deleted


@app.task(exclusive=60 * 60)
def refresh_instagram_token():
    """Weekly check that the Instagram sign-in still works (Unified login
    tokens can't be refreshed; a failing one is linked again)."""
    try:
        instagram.check_token()
    except NotLinked:
        return "not linked"
    except (instagram.InstagramError, EncryptionNotConfigured) as e:
        service.tell_superusers(
            "The Instagram sign-in needs linking again",
            f"{e}. Press Connect under Instagram on the publishing setup page.",
            f"publishing:ig-refresh:{timezone.now():%Y%m%d}",
        )
        raise
    return "ok"


@app.task(exclusive=30 * 60, soft_time_limit=20 * 60, time_limit=25 * 60)
def read_post_stats():
    """Views, likes and comments of the published posts that are due."""
    return stats.read_due()


@app.task(expires=5 * 60)
def media_worker_heartbeat():
    """Proves the media worker runs, and with ffmpeg (setup page step 3)."""
    cache_set(
        HEARTBEAT_KEY,
        {"at": timezone.now().isoformat(), "ffmpeg": probe.ffmpeg_version()},
        HEARTBEAT_SECONDS,
    )
    return True


def approvals_url() -> str:
    return site_url(service.APPROVALS_PATH)
