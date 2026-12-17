"""Media worker tasks (the `media` queue, the `celery-media` service).

Everything that reads files or talks to B2, YouTube or Instagram runs
here. Each task is safe to run twice: a retry continues the saved YouTube
session or publishes the saved Instagram containers, never a second post.
"""

from __future__ import annotations

import logging
from datetime import timedelta

import requests
from django.db import transaction
from django.utils import timezone

from app.cache import cache_set
from app.celery import app
from app.links import site_url
from discord.outbox import on_commit_enqueue, queue_channel_message
from publishing import instagram, probe, service, specs, storage, youtube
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
    SubmissionStatus,
    YouTubePost,
    YouTubeStatus,
)

logger = logging.getLogger(__name__)

HEARTBEAT_KEY = "publishing:media-worker"
HEARTBEAT_SECONDS = 15 * 60
UPLOAD_BUDGET_SECONDS = 40 * 60
FETCH_TIMEOUT = 60
MAX_UPLOAD_ATTEMPTS = 20


# Gate 2: the spec check ----------------------------------------------------


def _fail_check(submission: Submission, problems: list[str], fit: str):
    submission.status = SubmissionStatus.FAILED_CHECK
    submission.spec_problems = problems
    submission.fit_line = fit
    submission.save(
        update_fields=["status", "spec_problems", "fit_line", "updated_at"]
    )
    service.delete_files_later(submission)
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
    try:
        url = bucket.presign_get(submission.object_key)
        data = probe.probe(url)
    except probe.ProbeError as e:
        _fail_check(submission, [str(e)], f"Doesn't fit: {e}")
        return
    result = specs.check_video(data, size)
    submission.probe = {
        "format": data.get("format", {}),
        "streams": data.get("streams", []),
    }
    submission.size_bytes = size
    if not result.ok:
        submission.save(update_fields=["probe", "size_bytes"])
        _fail_check(submission, result.problems, result.fit_line())
        return
    frames = [
        probe.frame_at(url, t)
        for t in probe.frame_times(
            result.seconds, probe.SHEET_COLUMNS * probe.SHEET_ROWS
        )
    ]
    thumbnail = probe.frame_at(url, result.seconds * 0.1, width=1280)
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
    _now_waiting(submission)


def _check_screenshots(submission: Submission, bucket) -> None:
    s = specs.spec()
    images = list(submission.images.all())
    for image in images:
        try:
            data = bucket.read(image.original_key, s["image_max_bytes"])
            picture = specs.open_image(data)
        except (storage.StorageError, ValueError) as e:
            problem = f"image {image.position + 1}: {e}"
            _fail_check(submission, [problem], f"Doesn't fit: {problem}")
            return
        result = specs.check_image(picture, len(data))
        if result.problem:
            problem = f"image {image.position + 1}: {result.problem}"
            _fail_check(submission, [problem], f"Doesn't fit: {problem}")
            return
        try:
            rendered = specs.render_for_instagram(picture)
        except ValueError as e:
            problem = f"image {image.position + 1}: {e}"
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
        image.save()
    submission.fit_line = specs.screenshots_fit_line(len(images), [])
    _now_waiting(submission)


def _now_waiting(submission: Submission) -> None:
    submission.status = SubmissionStatus.WAITING
    submission.save()
    # Arrivals within 15 minutes are batched into one DM per superuser.
    on_commit_enqueue(notify_new_arrivals, countdown=15 * 60)


@app.task(exclusive=30 * 60, soft_time_limit=20 * 60, time_limit=25 * 60)
def check_submission(submission_id: int):
    submission = Submission.objects.filter(
        pk=submission_id, status=SubmissionStatus.CHECKING
    ).first()
    if submission is None:
        return "gone"
    bucket = storage.storage()
    if submission.kind == SubmissionKind.VIDEO:
        _check_video(submission, bucket)
    else:
        _check_screenshots(submission, bucket)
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


def _fetch_into_bucket(url: str, key: str, allowed: dict, limit: int, bucket):
    service.check_source_url(url)
    with requests.get(
        url, stream=True, timeout=FETCH_TIMEOUT, allow_redirects=False
    ) as reply:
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
        if submission.kind == SubmissionKind.VIDEO:
            key = storage.new_key(f"incoming/{submission.pk}", "mp4")
            content_type, size = _fetch_into_bucket(
                submission.source_urls[0],
                key,
                specs.VIDEO_TYPES,
                s["video_max_bytes"],
                bucket,
            )
            submission.object_key = key
            submission.content_type = content_type
            submission.size_bytes = size
            submission.save()
        else:
            for position, url in enumerate(submission.source_urls):
                key = storage.new_key(f"incoming/{submission.pk}", "img")
                content_type, size = _fetch_into_bucket(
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
    ) as e:
        _fail_check(submission, [str(e)], f"Doesn't fit: {e}")
        return "failed"
    submission.status = SubmissionStatus.CHECKING
    submission.save(update_fields=["status", "updated_at"])
    check_submission.delay(submission.pk)
    return "fetched"


# Telling superusers ---------------------------------------------------------


def _queue_summary() -> str:
    waiting = Submission.objects.filter(status=SubmissionStatus.WAITING)
    private = Submission.objects.filter(status=SubmissionStatus.PRIVATE)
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
    service.tell_superusers(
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
    service.tell_superusers(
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
    service.tell_superusers(
        "Publishing failed",
        f"{submission.display_title}: {error}. Retry or discard it on the "
        "approvals page.",
        f"publishing:failed:{submission.pk}:{post.attempts}",
    )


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
    except (NotLinked, EncryptionNotConfigured, storage.StorageError) as e:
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
            service.tell_superusers(
                "A video is private on YouTube, ready to check",
                f"{post.submission.display_title}: watch it, check YouTube "
                f"Studio for copyright claims, then make it public. {post.url}",
                f"publishing:private:{post.submission_id}",
            )
            done += 1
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
        post.save(update_fields=["last_error", "updated_at"])
        Submission.objects.filter(pk=submission.pk).update(
            status=SubmissionStatus.PRIVATE
        )
        service.tell_superusers(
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
            post.last_error = str(e)[:500]
            post.save(update_fields=["last_error", "updated_at"])
            raise
    if post:
        post.status = YouTubeStatus.DISCARDED
        post.save(update_fields=["status", "updated_at"])
    delete_submission_files.delay(submission.pk)
    service.tell_submitter(
        submission,
        "Your video wasn't published",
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
    post.attempts += 1
    post.save(update_fields=["attempts", "updated_at"])
    bucket = storage.storage()
    try:
        state = "expired"
        if post.container_ids:
            state = instagram.publish_container(post)
        if state == "expired":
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
        if not e.retry or post.attempts >= 10:
            _publishing_failed(submission, post, str(e))
        return "error"
    except (NotLinked, EncryptionNotConfigured) as e:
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
            message=(
                f"New on Instagram, shot by {submission.credit_name}: "
                f"**{submission.caption[:200]}**\n{link}"
            ),
            context=f"instagram post {post.pk} announcement",
        )
    service.tell_submitter(
        submission,
        "Your screenshots are on the alliance's Instagram",
        f"{submission.display_title}: {link}",
    )
    return post.media_id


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
    for submission_id in Submission.objects.filter(
        status=SubmissionStatus.CHECKING, updated_at__lt=stale
    ).values_list("pk", flat=True):
        check_submission.delay(submission_id)
        queued += 1
    return queued


@app.task(soft_time_limit=5 * 60)
def delete_submission_files(submission_id: int):
    submission = Submission.objects.filter(pk=submission_id).first()
    if submission is None:
        return 0
    bucket = storage.storage()
    keys = service.file_keys(submission)
    for key in keys:
        bucket.delete(key)
    Submission.objects.filter(pk=submission.pk).update(
        files_deleted_at=timezone.now()
    )
    return len(keys)


@app.task(exclusive=60 * 60)
def auto_deny_stale():
    """Waiting 30 days: denied, with a warning a week before."""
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
        service.tell_superusers(
            "A submission closes in a week",
            f"{submission.display_title} has waited 23 days.",
            f"publishing:warn:{submission.pk}",
        )
    return denied


@app.task(exclusive=60 * 60, soft_time_limit=20 * 60)
def sweep_orphan_files():
    """Objects older than 30 days with no open submission are deleted."""
    bucket = storage.storage()
    live = set()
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
    try:
        instagram.refresh_token()
    except NotLinked:
        return "not linked"
    except (instagram.InstagramError, EncryptionNotConfigured) as e:
        service.tell_superusers(
            "The Instagram sign-in couldn't be refreshed",
            f"{e}. Link Instagram again on the publishing setup page before "
            "it expires.",
            f"publishing:ig-refresh:{timezone.now():%Y%m%d}",
        )
        raise
    return "refreshed"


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
