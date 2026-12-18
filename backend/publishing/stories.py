"""Stories: one story, every channel's version, one approval.

A story groups its submissions (YouTube, Instagram, TikTok) and a Discord
#news announcement. Approving it approves every channel that is switched
on, each at its time; `publish_due` sends what is due. People only approve,
send back, and (for exceptions) move or pull back; docs/media/README.md.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone as dt_timezone

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from publishing import service
from publishing.models import (
    InstagramPost,
    PublishingSettings,
    Story,
    StoryStatus,
    Submission,
    SubmissionKind,
    SubmissionSource,
    SubmissionStatus,
    TikTokPost,
    YouTubePost,
    YouTubeStatus,
)
from publishing.service import SubmissionError

DISCORD_LIMIT = 1800
# Copy that sends people to a link: Instagram captions aren't clickable.
LINK_WORDS = re.compile(
    r"https?://|www\.|\b(?:link below|click (?:the )?link|on our website|"
    r"full story (?:at|on)|read more at)\b",
    re.I,
)
# Not yet decided, or decided but not yet out.
BUSY = (SubmissionStatus.UPLOADING, SubmissionStatus.CHECKING)
PENDING = (SubmissionStatus.SCHEDULED,)
OUT_DAYS = 30


def copy_warnings(kind: str, caption: str) -> list[str]:
    """What the approver should fix before it goes out."""
    if kind in (
        SubmissionKind.SCREENSHOTS,
        SubmissionKind.REEL,
    ) and LINK_WORDS.search(caption or ""):
        return [
            "Instagram captions can't hold links: say 'link in bio' or "
            "drop the call to action."
        ]
    return []


def _locked_story(story_id: int) -> Story:
    story = Story.objects.select_for_update().filter(pk=story_id).first()
    if story is None:
        raise SubmissionError("Story not found.", 404)
    return story


def parse_when(value) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError as e:
            raise SubmissionError(
                "Times are ISO 8601, e.g. 2026-12-19T13:00"
            ) from e
    if timezone.is_naive(value):
        # The site works in EVE time.
        value = value.replace(tzinfo=dt_timezone.utc)
    return value


def _edited(submission: Submission, copy: dict) -> bool:
    draft = service.draft_copy(submission)
    if submission.kind == SubmissionKind.VIDEO:
        return (copy.get("title") or "").strip() != draft["title"].strip() or (
            copy.get("description") or ""
        ).strip() != draft["description"].strip()
    return (copy.get("caption") or "").strip() != draft["caption"].strip()


def _leave_out(submission: Submission, user: User) -> None:
    """A channel switched off at approval: closed, files deleted."""
    submission.status = SubmissionStatus.DISCARDED
    submission.decided_by = user
    submission.decided_at = timezone.now()
    submission.decision_note = "Left out when the story was approved."
    submission.save(
        update_fields=[
            "status",
            "decided_by",
            "decided_at",
            "decision_note",
            "updated_at",
        ]
    )
    service.delete_files_later(submission)
    if submission.source == SubmissionSource.MEMBER:
        service.tell_submitter(
            submission,
            "Your submission wasn't used",
            f"{submission.display_title}: it was left out of this story.",
        )


@transaction.atomic
def approve(story_id: int, user: User, payload: dict) -> Story:
    """Approve and schedule every channel that is switched on.

    payload: {"channels": [{"id", "include", "scheduled_for", "title",
    "description", "tags", "caption"}], "discord": {"include", "text",
    "scheduled_for"}, "private_first": bool}. Every waiting channel must be
    named, so nothing that arrived after the page loaded goes out unseen.
    """
    story = _locked_story(story_id)
    if story.status != StoryStatus.OPEN:
        raise SubmissionError("This story was already decided.", 409)
    waiting = {
        s.pk: s
        for s in story.submissions.select_for_update().filter(
            status=SubmissionStatus.WAITING
        )
    }
    if story.submissions.filter(status__in=BUSY).exists():
        raise SubmissionError("A channel is still being checked.", 409)
    channels = {int(c["id"]): c for c in payload.get("channels") or []}
    if set(channels) != set(waiting):
        raise SubmissionError("The story changed: reload it.", 409)
    discord = payload.get("discord") or {}
    discord_text = (discord.get("text") or "").strip()
    discord_on = bool(discord.get("include")) and bool(discord_text)
    if not discord_on and not any(c.get("include") for c in channels.values()):
        raise SubmissionError(
            "Switch on at least one channel, or send the story back."
        )
    if discord_on:
        if len(discord_text) > DISCORD_LIMIT:
            raise SubmissionError(
                f"The Discord post can be {DISCORD_LIMIT} characters at most."
            )
        if not PublishingSettings.get().news_discord_channel_id.strip():
            raise SubmissionError(
                "Set the #news channel on the publishing setup page first."
            )
    private_first = bool(payload.get("private_first"))
    edits = 0
    for submission_id, channel in channels.items():
        submission = waiting[submission_id]
        if not channel.get("include"):
            _leave_out(submission, user)
            continue
        at = (
            parse_when(channel.get("scheduled_for"))
            or submission.scheduled_for
            or story.proposed_for
        )
        edits += _edited(submission, channel)
        service.approve(
            submission_id, user, channel, at=at, private_first=private_first
        )
    now = timezone.now()
    if discord_on:
        at = (
            parse_when(discord.get("scheduled_for"))
            or story.proposed_for
            or now
        )
        story.discord_text = discord_text
        story.discord_scheduled_for = max(at, now)
    else:
        story.discord_scheduled_for = None
    story.status = StoryStatus.APPROVED
    story.approved_by = user
    story.approved_at = now
    story.private_first = private_first
    story.human_touches += 1 if edits else 0
    story.save()
    return story


@transaction.atomic
def send_back(story_id: int, user: User, note: str) -> Story:
    """Return it to whoever drafted it, with a one-line note. Its channels
    are closed (files deleted, as a denial); the agent drafts again."""
    note = (note or "").strip()
    if not note:
        raise SubmissionError("Say what to change, in a line.")
    story = _locked_story(story_id)
    if story.status != StoryStatus.OPEN:
        raise SubmissionError("This story was already decided.", 409)
    for submission_id in story.submissions.filter(
        status__in=(SubmissionStatus.WAITING, *BUSY)
    ).values_list("pk", flat=True):
        service.deny(submission_id, user, note)
    story.status = StoryStatus.SENT_BACK
    story.sent_back_note = note[:500]
    story.sent_back_at = timezone.now()
    story.save(
        update_fields=[
            "status",
            "sent_back_note",
            "sent_back_at",
            "updated_at",
        ]
    )
    return story


def _pending_times(story: Story) -> list[datetime]:
    times = [
        s.scheduled_for
        for s in story.submissions.filter(status__in=PENDING)
        if s.scheduled_for
    ]
    times += [
        p.publish_at
        for p in YouTubePost.objects.filter(
            submission__story=story, publish_at__isnull=False
        ).exclude(status__in=[YouTubeStatus.PUBLIC, YouTubeStatus.DISCARDED])
    ]
    if story.discord_scheduled_for and not story.discord_sent_at:
        times.append(story.discord_scheduled_for)
    return times


@transaction.atomic
def move(story_id: int, user: User, when) -> Story:
    """Move what hasn't gone out yet, keeping each channel's spacing: the
    earliest of them goes out at `when`."""
    when = parse_when(when)
    if when is None or when <= timezone.now():
        raise SubmissionError("Choose a time in the future.")
    story = _locked_story(story_id)
    times = _pending_times(story)
    if story.status != StoryStatus.APPROVED or not times:
        raise SubmissionError(
            "Nothing in this story is waiting to go out.", 409
        )
    shift = when - min(times)
    for submission in story.submissions.select_for_update().filter(
        status__in=PENDING
    ):
        submission.scheduled_for += shift
        submission.save(update_fields=["scheduled_for", "updated_at"])
    for post in (
        YouTubePost.objects.select_for_update()
        .filter(submission__story=story, publish_at__isnull=False)
        .exclude(status__in=[YouTubeStatus.PUBLIC, YouTubeStatus.DISCARDED])
    ):
        post.publish_at += shift
        post.save(update_fields=["publish_at", "updated_at"])
        Submission.objects.filter(pk=post.submission_id).update(
            scheduled_for=post.publish_at
        )
    if story.discord_scheduled_for and not story.discord_sent_at:
        story.discord_scheduled_for += shift
    story.human_touches += 1
    story.save(
        update_fields=["discord_scheduled_for", "human_touches", "updated_at"]
    )
    return story


@transaction.atomic
def pull_back(story_id: int, user: User) -> Story:
    """Stop what hasn't gone out: scheduled channels wait for approval
    again. A video already on YouTube stays private for Make public or
    Discard."""
    story = _locked_story(story_id)
    if story.status != StoryStatus.APPROVED or not _pending_times(story):
        raise SubmissionError(
            "Nothing in this story is waiting to go out.", 409
        )
    reopened = 0
    for submission in story.submissions.select_for_update().filter(
        status__in=PENDING
    ):
        InstagramPost.objects.filter(submission=submission).delete()
        TikTokPost.objects.filter(submission=submission).delete()
        submission.status = SubmissionStatus.WAITING
        submission.decided_by = None
        submission.decided_at = None
        submission.save(
            update_fields=["status", "decided_by", "decided_at", "updated_at"]
        )
        reopened += 1
    YouTubePost.objects.filter(submission__story=story).exclude(
        status__in=[YouTubeStatus.PUBLIC, YouTubeStatus.DISCARDED]
    ).update(publish_at=None)
    discord_pending = bool(
        story.discord_scheduled_for and not story.discord_sent_at
    )
    if discord_pending:
        story.discord_scheduled_for = None
    if reopened or discord_pending:
        story.status = StoryStatus.OPEN
    story.private_first = True
    story.human_touches += 1
    story.save()
    return story


# Keeping a story's status in step ------------------------------------------

DECIDED = (
    SubmissionStatus.SCHEDULED,
    SubmissionStatus.PUBLISHING,
    SubmissionStatus.PRIVATE,
    SubmissionStatus.DRAFTED,
    SubmissionStatus.PUBLISHED,
)
UNDECIDED = (
    SubmissionStatus.UPLOADING,
    SubmissionStatus.CHECKING,
    SubmissionStatus.WAITING,
)
CLOSED_NOTE = "Closed: nothing in it was approved."


def settle(story_id: int | None) -> None:
    """After a decision on one channel outside a story approval (the
    per-submission endpoints, auto-deny): once no channel waits, the story
    is approved when any channel was, else closed."""
    if not story_id:
        return
    with transaction.atomic():
        story = (
            Story.objects.select_for_update()
            .filter(pk=story_id, status=StoryStatus.OPEN)
            .first()
        )
        if story is None:
            return
        statuses = set(story.submissions.values_list("status", flat=True))
        if not statuses or statuses & set(UNDECIDED):
            return
        now = timezone.now()
        if statuses & set(DECIDED):
            story.status = StoryStatus.APPROVED
            decided = (
                story.submissions.filter(status__in=DECIDED)
                .exclude(decided_by=None)
                .order_by("-decided_at")
                .first()
            )
            story.approved_by = decided.decided_by if decided else None
            story.approved_at = now
            if story.discord_text and not story.discord_scheduled_for:
                _schedule_news(story, now)
        elif story.discord_text:
            # The #news version can still be approved on its own.
            return
        else:
            story.status = StoryStatus.SENT_BACK
            story.sent_back_note = CLOSED_NOTE
            story.sent_back_at = now
        story.save()


def _schedule_news(story: Story, now: datetime) -> None:
    """A story approved channel by channel posts its #news version at its
    proposed time, or says why it can't."""
    if PublishingSettings.get().news_discord_channel_id.strip():
        story.discord_scheduled_for = max(story.proposed_for or now, now)
        return
    service.tell_approvers(
        "A #news post wasn't sent",
        f"“{story.title}” didn't go to Discord: no #news channel is set "
        "up. Set one on the setup page, then post it by hand.",
        key=f"publishing:news-unset:{story.pk}",
    )


def close_stale(before: datetime) -> int:
    """Close open stories older than `before` that have nothing left to
    decide (a #news-only story nobody approved, every channel failed its
    check), so the queue doesn't keep them forever."""
    stale = (
        Story.objects.filter(status=StoryStatus.OPEN, created_at__lt=before)
        .exclude(submissions__status__in=UNDECIDED)
        .exclude(submissions__status__in=DECIDED)
        .distinct()
    )
    return stale.update(
        status=StoryStatus.SENT_BACK,
        sent_back_note=CLOSED_NOTE,
        sent_back_at=timezone.now(),
    )


def adopt_orphans() -> int:
    """Give a story to each submission made without one (by the code
    still serving while migration 0004 ran), so it reaches the queue."""
    adopted = 0
    for submission in Submission.objects.filter(story__isnull=True)[:200]:
        with transaction.atomic():
            locked = (
                Submission.objects.select_for_update()
                .filter(pk=submission.pk, story__isnull=True)
                .first()
            )
            if locked is None:
                continue
            # As migration 0004 maps them.
            decided = locked.status in DECIDED + (
                SubmissionStatus.DISCARDED,
                SubmissionStatus.FAILED,
            )
            story = Story.objects.create(
                title=(
                    locked.title
                    or str(locked.caption)[:80]
                    or f"Submission {locked.pk}"
                )[:200],
                source=locked.source,
                created_by=locked.submitter,
                agent_key=locked.agent_key,
                status=StoryStatus.APPROVED if decided else StoryStatus.OPEN,
                approved_by=locked.decided_by if decided else None,
                approved_at=locked.decided_at if decided else None,
            )
            locked.story = story
            locked.save(update_fields=["story", "updated_at"])
            if locked.status in (
                SubmissionStatus.DENIED,
                SubmissionStatus.FAILED_CHECK,
            ):
                settle(story.pk)
            adopted += 1
    return adopted


# Due work (publish_due) -------------------------------------------------------


def due_submissions(now: datetime):
    return Submission.objects.filter(
        status=SubmissionStatus.SCHEDULED, scheduled_for__lte=now
    ).values_list("pk", flat=True)


def due_videos(now: datetime):
    return YouTubePost.objects.filter(
        status=YouTubeStatus.PRIVATE,
        submission__status=SubmissionStatus.PRIVATE,
        publish_at__lte=now,
    ).values_list("submission_id", flat=True)


def due_discord(now: datetime):
    return Story.objects.filter(
        status=StoryStatus.APPROVED,
        discord_scheduled_for__lte=now,
        discord_sent_at__isnull=True,
    ).values_list("pk", flat=True)


@transaction.atomic
def start_due_submission(submission_id: int) -> bool:
    """Claim a scheduled Instagram or TikTok post and start it."""
    # pylint: disable=import-outside-toplevel
    from discord.outbox import on_commit_enqueue
    from publishing.tasks import post_instagram, upload_tiktok

    submission = (
        Submission.objects.select_for_update()
        .filter(
            pk=submission_id,
            status=SubmissionStatus.SCHEDULED,
            scheduled_for__lte=timezone.now(),
        )
        .first()
    )
    if submission is None:
        return False
    submission.status = SubmissionStatus.PUBLISHING
    submission.save(update_fields=["status", "updated_at"])
    task = (
        upload_tiktok
        if submission.kind == SubmissionKind.CLIP
        else post_instagram
    )
    on_commit_enqueue(task, (submission.pk,))
    return True


@transaction.atomic
def start_due_video(submission_id: int) -> bool:
    """A processed private video whose slot came: make it public."""
    # pylint: disable=import-outside-toplevel
    from discord.outbox import on_commit_enqueue
    from publishing.tasks import make_youtube_public

    submission = (
        Submission.objects.select_for_update()
        .filter(
            pk=submission_id,
            status=SubmissionStatus.PRIVATE,
            youtube_post__publish_at__lte=timezone.now(),
        )
        .first()
    )
    if submission is None:
        return False
    post = submission.youtube_post
    post.made_public_by = post.approved_by
    post.save(update_fields=["made_public_by", "updated_at"])
    submission.status = SubmissionStatus.PUBLISHING
    submission.save(update_fields=["status", "updated_at"])
    on_commit_enqueue(make_youtube_public, (submission.pk,))
    return True


@transaction.atomic
def send_due_discord(story_id: int) -> bool:
    """Post the story's #news version through the outbox, once."""
    # pylint: disable=import-outside-toplevel
    from discord.outbox import queue_channel_message

    story = (
        Story.objects.select_for_update()
        .filter(
            pk=story_id,
            status=StoryStatus.APPROVED,
            discord_sent_at__isnull=True,
            discord_scheduled_for__lte=timezone.now(),
        )
        .first()
    )
    if story is None or not story.discord_text:
        return False
    channel = PublishingSettings.get().news_discord_channel_id.strip()
    if not channel:
        # The #news channel was cleared after approval: don't mark it sent.
        # Clear the slot so it isn't picked up every run, and say so once.
        story.discord_scheduled_for = None
        story.save(update_fields=["discord_scheduled_for", "updated_at"])
        service.tell_approvers(
            "A #news post wasn't sent",
            f"“{story.title}” didn't go to Discord: no #news channel is set "
            "up. Set one on the setup page, then post it by hand.",
            key=f"publishing:news-unset:{story.pk}",
        )
        return False
    story.discord_sent_at = timezone.now()
    story.save(update_fields=["discord_sent_at", "updated_at"])
    queue_channel_message(
        channel,
        message=story.discord_text,
        context=f"story {story.pk} news post",
    )
    return True


# What the pages show --------------------------------------------------------


def _channel_time(submission: Submission) -> datetime | None:
    post = getattr(submission, "youtube_post", None)
    if submission.kind == SubmissionKind.VIDEO and post is not None:
        if post.made_public_at:
            return post.made_public_at
    return submission.scheduled_for


def _channel_out(submission: Submission, bucket, settings_row) -> dict:
    # pylint: disable=import-outside-toplevel
    from publishing.views import with_media

    channel = with_media(submission, bucket, settings_row)
    channel["scheduled_for"] = submission.scheduled_for
    channel["warnings"] = copy_warnings(
        submission.kind, channel["draft_caption"]
    )
    return channel


def _story_head(story: Story) -> dict:
    return {
        "id": story.pk,
        "title": story.title,
        "origin_note": story.origin_note,
        "origin_link": story.origin_link,
        "source": story.source,
        "status": story.status,
        "proposed_for": story.proposed_for,
        "discord_text": story.discord_text,
        "discord_scheduled_for": story.discord_scheduled_for,
        "discord_sent_at": story.discord_sent_at,
        "private_first": story.private_first,
        "human_touches": story.human_touches,
        "sent_back_note": story.sent_back_note,
        "created_at": story.created_at,
    }


def _with_channels(stories) -> list[Story]:
    return list(
        stories.prefetch_related(
            "submissions__images",
            "submissions__reviews__agent_key",
            "submissions__reviews__reviewer",
            "submissions__youtube_post",
            "submissions__instagram_post",
            "submissions__tiktok_post",
            "submissions__submitter",
            "submissions__agent_key",
        )
    )


def queue() -> list[dict]:
    """Stories to approve, oldest first: every channel checked and waiting
    (or a Discord-only story)."""
    # pylint: disable=import-outside-toplevel
    from publishing import storage

    bucket = storage.storage() if storage.configured() else None
    settings_row = PublishingSettings.get()
    channels = Submission.objects.filter(story=OuterRef("pk"))
    ready = (
        Story.objects.filter(status=StoryStatus.OPEN)
        .filter(
            Exists(channels.filter(status=SubmissionStatus.WAITING))
            | ~Q(discord_text="")
        )
        .exclude(Exists(channels.filter(status__in=BUSY)))
        .order_by("created_at", "id")[:50]
    )
    found = []
    for story in _with_channels(ready):
        waiting = [
            s
            for s in story.submissions.all()
            if s.status == SubmissionStatus.WAITING
        ]
        found.append(
            {
                **_story_head(story),
                "channels": [
                    _channel_out(s, bucket, settings_row)
                    for s in sorted(waiting, key=lambda s: s.kind)
                ],
            }
        )
    return found


def week_start(day: date | None) -> date:
    day = day or timezone.now().date()
    return day - timedelta(days=day.weekday())


def schedule(start: date) -> dict:
    """The week from Monday `start` (EVE time): approved stories at their
    channels' times, and the Reddit rotation."""
    # pylint: disable=import-outside-toplevel
    from reddit.models import RedditPost

    first = datetime.combine(start, time.min, tzinfo=dt_timezone.utc)
    last = first + timedelta(days=7)
    entries: dict[tuple[int, date], dict] = {}

    def add(
        story: Story,
        platform: str,
        when: datetime,
        is_out: bool,
        movable: bool,
    ):
        key = (story.pk, when.date())
        entry = entries.setdefault(
            key,
            {
                "kind": "story",
                "story_id": story.pk,
                "title": story.title,
                "at": when,
                "platforms": [],
                "out": True,
                "can_move": False,
            },
        )
        entry["at"] = min(entry["at"], when)
        if platform not in entry["platforms"]:
            entry["platforms"].append(platform)
        entry["out"] = entry["out"] and is_out
        entry["can_move"] = entry["can_move"] or movable

    platform_of = {
        SubmissionKind.VIDEO: "youtube",
        SubmissionKind.SCREENSHOTS: "instagram",
        SubmissionKind.CLIP: "tiktok",
        SubmissionKind.REEL: "instagram",
    }
    for submission in Submission.objects.select_related(
        "story", "youtube_post"
    ).filter(
        story__status=StoryStatus.APPROVED,
        scheduled_for__gte=first,
        scheduled_for__lt=last,
        status__in=(
            SubmissionStatus.SCHEDULED,
            SubmissionStatus.PUBLISHING,
            SubmissionStatus.PRIVATE,
            SubmissionStatus.DRAFTED,
            SubmissionStatus.PUBLISHED,
        ),
    ):
        # Bucket by the slot the filter matched, so a row never lands
        # outside the week it was found in.
        post = getattr(submission, "youtube_post", None)
        movable = submission.status == SubmissionStatus.SCHEDULED or (
            post is not None
            and post.publish_at is not None
            and post.status != YouTubeStatus.PUBLIC
        )
        add(
            submission.story,
            platform_of[submission.kind],
            submission.scheduled_for,
            submission.status == SubmissionStatus.PUBLISHED,
            movable,
        )
    for story in Story.objects.filter(
        status=StoryStatus.APPROVED,
        discord_scheduled_for__gte=first,
        discord_scheduled_for__lt=last,
    ):
        add(
            story,
            "discord",
            story.discord_scheduled_for,
            story.discord_sent_at is not None,
            story.discord_sent_at is None,
        )
    rows = list(entries.values())
    for post in (
        RedditPost.objects.select_related("template")
        .filter(scheduled_for__gte=first, scheduled_for__lt=last)
        .exclude(status=RedditPost.SKIPPED)
    ):
        rows.append(
            {
                "kind": "reddit",
                "story_id": None,
                "title": post.title or str(post.template.title),
                "at": post.scheduled_for,
                "platforms": ["reddit"],
                "out": post.status in (RedditPost.POSTED, RedditPost.REMINDED),
                "can_move": False,
            }
        )
    rows.sort(key=lambda r: (r["at"], r["title"]))
    days = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        days.append(
            {
                "date": day,
                "entries": [r for r in rows if r["at"].date() == day],
            }
        )
    return {"start": start, "days": days}


def _channel_link(submission: Submission) -> dict:
    # pylint: disable=import-outside-toplevel
    from publishing.views import public_link

    platform = {
        SubmissionKind.VIDEO: "youtube",
        SubmissionKind.SCREENSHOTS: "instagram",
        SubmissionKind.CLIP: "tiktok",
        SubmissionKind.REEL: "instagram",
    }[submission.kind]
    return {
        "platform": platform,
        "status": submission.status,
        "status_label": SubmissionStatus(submission.status).label,
        "url": public_link(submission),
        "at": _channel_time(submission),
    }


def out() -> dict:
    """Stories approved in the last 30 days, newest first, with where each
    channel went; and the channels that still need a person."""
    # pylint: disable=import-outside-toplevel
    from publishing import storage
    from publishing.views import with_media

    since = timezone.now() - timedelta(days=OUT_DAYS)
    stories = []
    for story in _with_channels(
        Story.objects.filter(
            status=StoryStatus.APPROVED, approved_at__gte=since
        ).order_by("-approved_at", "-id")[:50]
    ):
        channels = [
            _channel_link(s)
            for s in story.submissions.all()
            if s.status
            not in (SubmissionStatus.DISCARDED, SubmissionStatus.DENIED)
        ]
        if story.discord_scheduled_for:
            channels.append(
                {
                    "platform": "discord",
                    "status": (
                        "published" if story.discord_sent_at else "scheduled"
                    ),
                    "status_label": (
                        "Posted" if story.discord_sent_at else "Scheduled"
                    ),
                    "url": "",
                    "at": story.discord_sent_at or story.discord_scheduled_for,
                }
            )
        stories.append({**_story_head(story), "links": channels})
    bucket = storage.storage() if storage.configured() else None
    settings_row = PublishingSettings.get()
    attention = [
        with_media(s, bucket, settings_row)
        for s in Submission.objects.select_related(
            "submitter",
            "agent_key",
            "youtube_post",
            "instagram_post",
            "tiktok_post",
        )
        .prefetch_related("images", "reviews__agent_key", "reviews__reviewer")
        .filter(
            status__in=(
                SubmissionStatus.PUBLISHING,
                SubmissionStatus.PRIVATE,
                SubmissionStatus.DRAFTED,
                SubmissionStatus.FAILED,
            )
        )
        .order_by("created_at", "id")[:50]
        # A private video with a slot goes public by itself: not a task.
        if not (
            s.status == SubmissionStatus.PRIVATE
            and getattr(s, "youtube_post", None) is not None
            and s.youtube_post.publish_at is not None
        )
    ]
    return {"attention": attention, "stories": stories}
