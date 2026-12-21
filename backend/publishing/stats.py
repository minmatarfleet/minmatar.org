"""Views, likes and comments of the posts the site published.

`read_due` runs every four hours and reads the posts that are due: every run
for a post's first week, daily until it is 90 days old, then weekly. Each
read is saved as the post's `PostStats` row for that EVE day, so growth over
time is kept.

YouTube gives up to 50 videos a call. Instagram takes a call per post for
likes and comments, and another for views, reach and saves, which need
`instagram_manage_insights`; without it one refused call a run notices when
the account is linked again with it.

A failure is saved and left for the next run, never retried at once. One
that is about a single post is saved on that post. One that would fail every
post (the sign-in, the quota) ends the platform's run and is saved on the
credential too, for the setup page; its posts stay due.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from datetime import timezone as dt_timezone

from django.db.models import Case, F, OuterRef, Q, Subquery, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from publishing import credentials, instagram, youtube
from publishing.credentials import NotLinked
from publishing.crypto import EncryptionNotConfigured
from publishing.models import (
    InstagramPost,
    InstagramStatus,
    Platform,
    PostStats,
    PublishingCredential,
    Submission,
    YouTubePost,
    YouTubeStatus,
)
from publishing.service import SubmissionError
from publishing.stories import parse_when

logger = logging.getLogger(__name__)

NEW_FOR = timedelta(days=7)
DAILY_FOR = timedelta(days=90)
# A little under the interval, so a run that starts late never skips one.
NEW_EVERY = timedelta(hours=3)
DAILY_EVERY = timedelta(hours=23)
WEEKLY_EVERY = timedelta(days=6, hours=23)

MAX_POSTS_A_RUN = 200
# This many posts in a row failing for a reason that isn't theirs (Instagram
# is down, a permission is gone) ends the run.
GIVE_UP_AFTER = 3
# Graph API codes that would fail every post: the sign-in and rate limits.
# https://developers.facebook.com/docs/graph-api/guides/error-handling
SIGN_IN_CODES = {102, 190}
RATE_LIMIT_CODES = {4, 17, 32, 613, 80002}
STOP_CODES = SIGN_IN_CODES | RATE_LIMIT_CODES
NOT_ENOUGH_VIEWERS = "not enough viewers"

DEFAULT_LIMIT = 50
MAX_LIMIT = 200
HISTORY_LIMIT = 25
HISTORY_FOR = timedelta(days=90)
NUMBERS = ("views", "likes", "comments", "reach", "saves")


def _permission_code(code: int) -> bool:
    return code == 10 or 200 <= code <= 299


# Reading ------------------------------------------------------------------


def _due(posts, now: datetime):
    """`posts` have `out_at`. The ones whose last read failed come last, else
    the ones waiting longest first."""
    return posts.filter(
        Q(stats_checked_at__isnull=True)
        | Q(out_at__gt=now - NEW_FOR, stats_checked_at__lte=now - NEW_EVERY)
        | Q(
            out_at__gt=now - DAILY_FOR,
            stats_checked_at__lte=now - DAILY_EVERY,
        )
        | Q(stats_checked_at__lte=now - WEEKLY_EVERY)
    ).order_by(
        Case(When(stats_error="", then=0), default=1),
        F("stats_checked_at").asc(nulls_first=True),
        "pk",
    )[
        :MAX_POSTS_A_RUN
    ]


def _number(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _keep(post, numbers: dict) -> None:
    """Save what was read; a number missing this time doesn't erase the one
    an earlier read the same day got."""
    now = timezone.now()
    known = {k: v for k, v in numbers.items() if v is not None}
    if known:
        PostStats.objects.update_or_create(
            submission_id=post.submission_id,
            day=now.astimezone(dt_timezone.utc).date(),
            defaults={**known, "read_at": now},
        )


def _checked(post, error: str = "") -> None:
    # update(), so updated_at still says when the post itself changed.
    type(post).objects.filter(pk=post.pk).update(
        stats_checked_at=timezone.now(), stats_error=error[:500]
    )


def _platform_failed(platform: str, posts, error: str) -> None:
    """Every one of `posts` would fail the same way. They stay due."""
    logger.warning("Reading %s post stats failed: %s", platform, error)
    credentials.mark_stats_error(platform, error)
    for post in posts[:1]:
        type(post).objects.filter(pk__in=[p.pk for p in posts]).update(
            stats_error=error[:500]
        )


def read_youtube(now: datetime) -> int:
    posts = list(
        _due(
            YouTubePost.objects.filter(status=YouTubeStatus.PUBLIC)
            .exclude(video_id="")
            .annotate(out_at=Coalesce("made_public_at", "approved_at")),
            now,
        )
    )
    read = 0
    for start in range(0, len(posts), youtube.STATS_BATCH):
        batch = posts[start : start + youtube.STATS_BATCH]
        try:
            found = youtube.read_stats([p.video_id for p in batch])
        except (youtube.YouTubeError, NotLinked, EncryptionNotConfigured) as e:
            _platform_failed(Platform.YOUTUBE, posts[start:], str(e))
            return read
        for post in batch:
            numbers = found.get(post.video_id)
            if numbers is None:
                _checked(post, "YouTube no longer has this video")
                continue
            # Likes are left out when hidden, comments when turned off.
            _keep(
                post,
                {
                    "views": _number(numbers.get("viewCount")),
                    "likes": _number(numbers.get("likeCount")),
                    "comments": _number(numbers.get("commentCount")),
                },
            )
            _checked(post)
            read += 1
    if posts:
        credentials.mark_stats_read(Platform.YOUTUBE)
    return read


def _insights(post: InstagramPost) -> tuple[dict, bool]:
    """(views, reach and saves, whether the sign-in may read them)."""
    try:
        found = instagram.read_insights(post.media_id)
    except instagram.InstagramError as e:
        if NOT_ENOUGH_VIEWERS in str(e).lower():
            return {}, True
        if _permission_code(e.code):
            return {}, False
        raise
    return {
        "views": _number(found.get("views")),
        "reach": _number(found.get("reach")),
        "saves": _number(found.get("saved")),
    }, True


def read_instagram(now: datetime) -> int:
    posts = list(
        _due(
            InstagramPost.objects.filter(status=InstagramStatus.PUBLISHED)
            .exclude(media_id="")
            .annotate(out_at=Coalesce("published_at", "approved_at")),
            now,
        )
    )
    read = 0
    granted = None  # asked once a run, with the first post
    # Posts that failed since the last one read, for a reason that may not be
    # theirs. One read after them shows it was; none shows an outage.
    doubtful: list[tuple[InstagramPost, str]] = []
    problem = ""
    for index, post in enumerate(posts):
        numbers: dict = {}
        try:
            counts = instagram.read_counts(post.media_id)
            numbers = {
                "likes": _number(counts.get("like_count")),
                "comments": _number(counts.get("comments_count")),
            }
            if granted is not False:
                insights, granted = _insights(post)
                numbers.update(insights)
        except (NotLinked, EncryptionNotConfigured) as e:
            problem = str(e)
            _platform_failed(Platform.INSTAGRAM, posts[index:], problem)
            break
        except instagram.InstagramError as e:
            _keep(post, numbers)
            if e.code in STOP_CODES:
                problem = str(e)
                _platform_failed(Platform.INSTAGRAM, posts[index:], problem)
                break
            if not (e.retry or _permission_code(e.code)):
                _checked(post, str(e))
                continue
            doubtful.append((post, str(e)))
            if len(doubtful) >= GIVE_UP_AFTER:
                break
            continue
        _keep(post, numbers)
        _checked(post)
        read += 1
        for failed, error in doubtful:
            _checked(failed, error)
        doubtful = []
    if doubtful and not problem:
        # Only the ones tried: the rest come before them next time, so posts
        # that always fail can't keep the others from being read.
        problem = doubtful[-1][1]
        _platform_failed(Platform.INSTAGRAM, [p for p, _ in doubtful], problem)
    if posts and not problem:
        credentials.mark_stats_read(Platform.INSTAGRAM)
    if granted is not None:
        credentials.mark_insights(Platform.INSTAGRAM, granted)
    return read


READERS = {
    Platform.YOUTUBE: read_youtube,
    Platform.INSTAGRAM: read_instagram,
}


def read_due() -> dict[str, int]:
    """Posts read on each linked platform."""
    linked = set(
        PublishingCredential.objects.filter(platform__in=READERS).values_list(
            "platform", flat=True
        )
    )
    now = timezone.now()
    return {
        str(platform): reader(now)
        for platform, reader in READERS.items()
        if platform in linked
    }


# Reporting ----------------------------------------------------------------


def _bound(value, *, end: bool) -> datetime | None:
    """A time, or a day: its first moment, or its last for the end."""
    if value in (None, ""):
        return None
    try:
        day = date.fromisoformat(value)
    except (TypeError, ValueError):
        if not isinstance(value, str):
            raise SubmissionError(
                "Days are ISO 8601, e.g. 2026-12-19"
            ) from None
        try:
            return parse_when(value).astimezone(dt_timezone.utc)
        except OverflowError as e:
            raise SubmissionError("That time is out of range") from e
    return datetime.combine(
        day, time.max if end else time.min, tzinfo=dt_timezone.utc
    )


def _problems(platforms) -> list[str]:
    out = []
    for credential in PublishingCredential.objects.filter(
        platform__in=platforms
    ).order_by("platform"):
        name = credential.get_platform_display()
        if credential.stats_error:
            out.append(f"{name} couldn't be read: {credential.stats_error}")
        if credential.insights_granted is False:
            out.append(
                f"{name}: views, reach and saves need the account linked "
                "again with instagram_manage_insights"
            )
    return out


def _numbers(row: PostStats | None) -> dict:
    return {name: getattr(row, name, None) for name in NUMBERS}


def report(
    *,
    published_from=None,
    published_to=None,
    platform: str = "",
    story_id: int | None = None,
    limit: int = DEFAULT_LIMIT,
    history: bool = False,
) -> dict:
    """Published posts, newest first, each with its latest numbers."""
    if platform and platform not in READERS:
        raise SubmissionError("platform must be youtube or instagram")
    most = HISTORY_LIMIT if history else MAX_LIMIT
    if limit < 1:
        raise SubmissionError("limit must be 1 or more")
    limit = min(limit, most)
    out_on = {
        Platform.YOUTUBE: Q(youtube_post__status=YouTubeStatus.PUBLIC),
        Platform.INSTAGRAM: Q(
            instagram_post__status=InstagramStatus.PUBLISHED
        ),
    }
    platforms = [platform] if platform else list(out_on)
    wanted = Q()
    for name in platforms:
        wanted |= out_on[name]
    posts = (
        Submission.objects.filter(wanted)
        .annotate(
            out_at=Coalesce(
                "youtube_post__made_public_at",
                "instagram_post__published_at",
                "youtube_post__approved_at",
                "instagram_post__approved_at",
            )
        )
        .select_related("story", "youtube_post", "instagram_post")
        .order_by("-out_at", "-pk")
    )
    start = _bound(published_from, end=False)
    end = _bound(published_to, end=True)
    if start:
        posts = posts.filter(out_at__gte=start)
    if end:
        posts = posts.filter(out_at__lte=end)
    if story_id is not None:
        posts = posts.filter(story_id=story_id)
    total = posts.count()
    posts = list(posts[:limit])

    rows = PostStats.objects.filter(submission__in=[p.pk for p in posts])
    latest = {
        row.submission_id: row
        for row in rows.filter(
            day=Subquery(
                PostStats.objects.filter(submission=OuterRef("submission"))
                .order_by("-day")
                .values("day")[:1]
            )
        )
    }
    days: dict[int, list] = {}
    if history:
        since = (timezone.now() - HISTORY_FOR).date()
        for row in rows.filter(day__gte=since).order_by("day"):
            days.setdefault(row.submission_id, []).append(
                {"day": row.day, **_numbers(row)}
            )

    out = []
    for submission in posts:
        video = getattr(submission, "youtube_post", None)
        post = video or submission.instagram_post
        row = latest.get(submission.pk)
        item = {
            "submission_id": submission.pk,
            "story_id": submission.story_id,
            "story": submission.story.title if submission.story else "",
            "title": submission.display_title,
            "kind": submission.kind,
            "platform": Platform.YOUTUBE if video else Platform.INSTAGRAM,
            "link": video.url if video else post.permalink,
            "published_at": submission.out_at,
            **_numbers(row),
            "read_at": row.read_at if row else None,
            "error": post.stats_error,
        }
        if history:
            item["history"] = days.get(submission.pk, [])
        out.append(item)
    return {
        "times_are": "EVE time (UTC)",
        "posts": out,
        "count": len(out),
        "total": total,
        "problems": _problems(platforms),
    }
