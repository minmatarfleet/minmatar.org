"""Reading post stats: what is due, what is kept, what a failure does."""

from datetime import datetime, timedelta
from datetime import timezone as dt_timezone
from unittest import mock

import requests
from django.test import TestCase
from django.utils import timezone

from publishing import credentials, instagram, setup, stats, tasks, youtube
from publishing.models import (
    InstagramPost,
    InstagramStatus,
    Platform,
    PostStats,
    PublishingCredential,
    Story,
    Submission,
    SubmissionKind,
    SubmissionStatus,
    YouTubePost,
    YouTubeStatus,
)
from publishing.service import SubmissionError
from publishing.tests.helpers import FakeResponse, PublishingTestMixin

NOW = datetime(2026, 12, 21, 20, 20, tzinfo=dt_timezone.utc)


def graph_error(code, message="No", status=400):
    return FakeResponse(status, {"error": {"code": code, "message": message}})


class StatsTestCase(PublishingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.now = NOW
        self._stack.enter_context(
            mock.patch.object(timezone, "now", lambda: self.now)
        )
        self.link(Platform.YOUTUBE, expires_at=NOW + timedelta(days=3650))
        self.link(Platform.INSTAGRAM, account_id="1784")

    def video(self, video_id="v1", age=timedelta(days=1), **extra):
        submission = Submission.objects.create(
            kind=SubmissionKind.VIDEO,
            title=f"Video {video_id}",
            story=extra.pop("story", None),
            status=SubmissionStatus.PUBLISHED,
        )
        return YouTubePost.objects.create(
            submission=submission,
            title=submission.title,
            video_id=video_id,
            **{
                "status": YouTubeStatus.PUBLIC,
                "made_public_at": self.now - age,
                **extra,
            },
        )

    def photo(self, media_id="m1", age=timedelta(days=1), **extra):
        submission = Submission.objects.create(
            kind=SubmissionKind.SCREENSHOTS,
            caption=f"Shots {media_id}",
            story=extra.pop("story", None),
            status=SubmissionStatus.PUBLISHED,
        )
        return InstagramPost.objects.create(
            submission=submission,
            caption=submission.caption,
            media_id=media_id,
            permalink=f"https://www.instagram.com/p/{media_id}/",
            **{
                "status": InstagramStatus.PUBLISHED,
                "published_at": self.now - age,
                **extra,
            },
        )

    def youtube_gives(self, videos):
        def answer(*call):
            ids = call[2]["params"]["id"].split(",")
            return FakeResponse(
                body={
                    "items": [
                        {"id": i, "statistics": videos[i]}
                        for i in ids
                        if i in videos
                    ]
                }
            )

        return self.patch_http(youtube, [("GET", "/videos", answer)])

    def instagram_gives(self, counts=None, insights=None):
        if counts is None:
            counts = FakeResponse(body={"like_count": 9, "comments_count": 2})
        if insights is None:
            insights = FakeResponse(
                body={
                    "data": [
                        {"name": "views", "values": [{"value": 500}]},
                        {"name": "reach", "values": [{"value": 300}]},
                        {"name": "saved", "values": [{"value": 4}]},
                    ]
                }
            )
        return self.patch_http(
            instagram,
            [
                ("GET", "/insights", insights),
                ("GET", "graph.facebook", counts),
            ],
        )

    def credential(self, platform):
        return PublishingCredential.objects.get(platform=platform)


class YouTubeStatsTests(StatsTestCase):
    def test_the_numbers_are_kept_per_day(self):
        post = self.video()
        self.youtube_gives(
            {"v1": {"viewCount": "10", "likeCount": "3", "commentCount": "0"}}
        )
        self.assertEqual(
            tasks.read_post_stats(), {"youtube": 1, "instagram": 0}
        )
        self.now += timedelta(hours=3, minutes=30)  # 23:50, the same day
        self.youtube_gives({"v1": {"viewCount": "15", "likeCount": "4"}})
        tasks.read_post_stats()
        self.now += timedelta(hours=4)  # the next EVE day
        self.youtube_gives({"v1": {"viewCount": "40"}})
        tasks.read_post_stats()
        rows = PostStats.objects.filter(submission=post.submission)
        self.assertEqual(
            list(
                rows.order_by("day").values_list(
                    "day__day", "views", "likes", "comments"
                )
            ),
            # A number missing later the same day keeps the earlier one, and
            # one never given is empty, not 0.
            [(21, 15, 4, 0), (22, 40, None, None)],
        )

    def test_only_public_videos_are_read(self):
        self.video("private", status=YouTubeStatus.PRIVATE)
        self.video("gone", status=YouTubeStatus.DISCARDED)
        fake = self.youtube_gives({})
        self.assertEqual(tasks.read_post_stats()["youtube"], 0)
        self.assertEqual(fake.calls, [])

    def test_fifty_videos_go_in_one_call(self):
        for n in range(51):
            self.video(f"v{n}")
        fake = self.youtube_gives(
            {f"v{n}": {"viewCount": "1"} for n in range(51)}
        )
        self.assertEqual(tasks.read_post_stats()["youtube"], 51)
        self.assertEqual(fake.count("GET", "/videos"), 2)

    def test_a_video_youtube_no_longer_has_doesnt_stop_the_others(self):
        lost, kept = self.video("lost"), self.video("kept")
        self.youtube_gives({"kept": {"viewCount": "7"}})
        tasks.read_post_stats()
        lost.refresh_from_db()
        kept.refresh_from_db()
        self.assertIn("no longer has", lost.stats_error)
        self.assertEqual(lost.stats_checked_at, self.now)
        self.assertEqual(kept.stats_error, "")
        self.assertEqual(PostStats.objects.get().views, 7)
        self.assertEqual(self.credential(Platform.YOUTUBE).stats_error, "")
        self.assertIn("Stats of 1 post couldn't", self.setup_detail("youtube"))

    def setup_detail(self, key):
        return next(s for s in setup.steps() if s["key"] == key)["detail"]

    def test_a_quota_failure_is_shown_and_the_posts_stay_due(self):
        post = self.video()
        fake = self.patch_http(
            youtube,
            [("GET", "/videos", graph_error(403, "quota exceeded", 403))],
        )
        tasks.read_post_stats()
        self.assertEqual(len(fake.calls), 1)  # not retried in the run
        post.refresh_from_db()
        self.assertIn("quota exceeded", post.stats_error)
        self.assertIsNone(post.stats_checked_at)
        self.assertIn("quota exceeded", self.setup_detail("youtube"))
        # Posting still works, so the setup step stays done.
        self.assertEqual(self.credential(Platform.YOUTUBE).last_error, "")
        self.now += timedelta(hours=4)
        self.youtube_gives({"v1": {"viewCount": "1"}})
        tasks.read_post_stats()
        post.refresh_from_db()
        self.assertEqual(post.stats_error, "")
        self.assertIn("last read 22 Dec 00:20", self.setup_detail("youtube"))

    def test_google_being_down_doesnt_mark_the_sign_in_broken(self):
        self.video()
        PublishingCredential.objects.update(token_expires_at=self.now)

        def down(*_args):
            raise requests.ConnectionError()

        for answer in (down, FakeResponse(503)):
            self.patch_http(youtube, [("POST", "/token", answer)])
            tasks.read_post_stats()
            self.assertEqual(self.credential(Platform.YOUTUBE).last_error, "")
        self.patch_http(
            youtube,
            [("POST", "/token", FakeResponse(400, {"error": "revoked"}))],
        )
        tasks.read_post_stats()
        self.assertIn("revoked", self.credential("youtube").last_error)


class DueTests(StatsTestCase):
    def due_after(self, age, since):
        """Whether a post of this age is read `since` its last read."""
        YouTubePost.objects.all().delete()
        self.video(age=age, stats_checked_at=self.now - since)
        self.youtube_gives({"v1": {"viewCount": "1"}})
        return bool(tasks.read_post_stats()["youtube"])

    def test_new_posts_every_run_then_daily_then_weekly(self):
        def days(n):
            return timedelta(days=n)

        def hours(n):
            return timedelta(hours=n)

        for age, since, due in (
            (days(6), hours(4), True),
            (days(6), hours(1), False),
            (days(8), hours(4), False),
            (days(8), hours(24), True),
            (days(89), hours(24), True),
            (days(91), hours(24), False),
            (days(91), days(7), True),
        ):
            with self.subTest(age=age, since=since):
                self.assertEqual(self.due_after(age, since), due)

    def test_an_old_post_never_read_is_read(self):
        self.video(age=timedelta(days=400))
        self.youtube_gives({"v1": {"viewCount": "1"}})
        self.assertEqual(tasks.read_post_stats()["youtube"], 1)

    def test_an_unlinked_platform_is_left_alone(self):
        PublishingCredential.objects.all().delete()
        post = self.video()
        self.assertEqual(tasks.read_post_stats(), {})
        post.refresh_from_db()
        self.assertEqual(post.stats_error, "")


class InstagramStatsTests(StatsTestCase):
    def test_all_five_numbers(self):
        post = self.photo()
        before = InstagramPost.objects.get().updated_at
        self.now += timedelta(hours=1)
        self.instagram_gives()
        self.assertEqual(tasks.read_post_stats()["instagram"], 1)
        row = PostStats.objects.get(submission=post.submission)
        self.assertEqual(
            (row.views, row.likes, row.comments, row.reach, row.saves),
            (500, 9, 2, 300, 4),
        )
        self.assertEqual(InstagramPost.objects.get().updated_at, before)
        self.assertTrue(self.credential("instagram").insights_granted)

    def test_without_the_insights_permission_likes_and_comments_are_kept(self):
        self.photo("m1")
        self.photo("m2")
        fake = self.instagram_gives(insights=graph_error(10, "permission"))
        self.assertEqual(tasks.read_post_stats()["instagram"], 2)
        self.assertEqual(fake.count("GET", "/insights"), 1)  # asked once
        for row in PostStats.objects.all():
            self.assertEqual(
                (row.likes, row.comments, row.views), (9, 2, None)
            )
        self.assertFalse(InstagramPost.objects.exclude(stats_error=""))
        step = next(s for s in setup.steps() if s["key"] == "instagram")
        self.assertIn("aren't granted", step["detail"])
        self.assertTrue(step["done"])
        # Linked again: the note goes until a read says otherwise.
        self.link(Platform.INSTAGRAM, account_id="1784")
        self.assertIsNone(self.credential("instagram").insights_granted)

    def test_too_few_viewers_isnt_a_missing_permission(self):
        self.photo()
        self.instagram_gives(
            insights=graph_error(
                10, "(#10) Not enough viewers for the media to show insights"
            )
        )
        tasks.read_post_stats()
        self.assertTrue(self.credential("instagram").insights_granted)
        self.assertEqual(PostStats.objects.get().likes, 9)

    def test_insights_instagram_doesnt_have_are_empty(self):
        self.photo()
        self.instagram_gives(insights=FakeResponse(body={"data": []}))
        tasks.read_post_stats()
        self.assertIsNone(PostStats.objects.get().views)

    def test_a_deleted_post_doesnt_stop_the_others(self):
        for media in ("bad1", "bad2", "bad3", "good"):
            self.photo(media)

        def counts(*call):
            if "bad" in call[1]:
                return graph_error(100, "does not exist")
            return FakeResponse(body={"like_count": 1, "comments_count": 0})

        self.instagram_gives(counts=counts)
        self.assertEqual(tasks.read_post_stats()["instagram"], 1)
        self.assertEqual(
            InstagramPost.objects.filter(
                stats_error__contains="does not exist"
            ).count(),
            3,
        )
        self.assertEqual(self.credential("instagram").stats_error, "")

    def test_a_dead_sign_in_or_rate_limit_ends_the_run(self):
        self.photo("m1")
        self.photo("m2")
        for code in (190, 4):
            fake = self.instagram_gives(counts=graph_error(code, "stopped"))
            tasks.read_post_stats()
            self.assertEqual(len(fake.calls), 1)
            self.assertEqual(
                InstagramPost.objects.filter(
                    stats_error__contains="stopped",
                    stats_checked_at__isnull=True,
                ).count(),
                2,
            )
        self.assertIn("stopped", self.credential("instagram").stats_error)

    def test_an_outage_ends_the_run_after_three_posts(self):
        for n in range(5):
            self.photo(f"m{n}")
        fake = self.instagram_gives(counts=FakeResponse(500))
        tasks.read_post_stats()
        self.assertEqual(len(fake.calls), 3)
        self.assertIn("HTTP 500", self.credential("instagram").stats_error)
        # Nothing was read, so all stay due; the untried come first, and
        # three posts that always fail can't keep them from being read.
        self.assertEqual(
            InstagramPost.objects.filter(stats_checked_at=None).count(), 5
        )

        def counts(*call):
            if call[1].endswith(("/m0", "/m1", "/m2")):
                return FakeResponse(500)
            return FakeResponse(body={"like_count": 1})

        self.instagram_gives(counts=counts)
        self.assertEqual(tasks.read_post_stats()["instagram"], 2)

    def test_a_short_outage_with_one_post_due_is_not_a_read(self):
        post = self.photo(age=timedelta(days=100))
        self.instagram_gives(counts=FakeResponse(500))
        tasks.read_post_stats()
        credential = self.credential("instagram")
        self.assertIn("HTTP 500", credential.stats_error)
        self.assertIsNone(credential.stats_read_at)
        # Due at the next run, not in a week.
        self.now += timedelta(hours=4)
        self.instagram_gives()
        self.assertEqual(tasks.read_post_stats()["instagram"], 1)
        post.refresh_from_db()
        self.assertEqual(post.stats_error, "")

    def test_a_post_that_fails_alone_waits_its_turn(self):
        self.photo("bad")
        self.photo("good")

        def counts(*call):
            if call[1].endswith("/bad"):
                return FakeResponse(500)
            return FakeResponse(body={"like_count": 1})

        self.instagram_gives(counts=counts)
        self.assertEqual(tasks.read_post_stats()["instagram"], 1)
        bad = InstagramPost.objects.get(media_id="bad")
        self.assertEqual(bad.stats_checked_at, self.now)
        self.assertIn("HTTP 500", bad.stats_error)
        self.assertEqual(self.credential("instagram").stats_error, "")

    def test_an_expired_sign_in_is_saved_on_the_post(self):
        self.photo()
        PublishingCredential.objects.update(token_expires_at=self.now)
        self.instagram_gives()
        tasks.read_post_stats()
        self.assertIn("expired", InstagramPost.objects.get().stats_error)
        self.assertFalse(PostStats.objects.exists())

    def test_a_post_whose_id_was_lost_is_skipped(self):
        self.photo(media_id="")
        fake = self.instagram_gives()
        tasks.read_post_stats()
        self.assertEqual(fake.calls, [])


class ReportTests(StatsTestCase):
    def setUp(self):
        super().setUp()
        self.story = Story.objects.create(title="Providence")
        self.new = self.video(
            "new", age=timedelta(days=1), story=self.story
        ).submission
        self.old = self.photo("old", age=timedelta(days=10)).submission
        self.video("private", status=YouTubeStatus.PRIVATE)
        for back, views in ((1, 10), (0, 25)):
            PostStats.objects.create(
                submission=self.new,
                day=self.now.date() - timedelta(days=back),
                views=views,
                read_at=self.now - timedelta(days=back),
            )

    def titles(self, **filters):
        return [p["title"] for p in stats.report(**filters)["posts"]]

    def test_each_post_has_its_latest_numbers(self):
        out = stats.report()
        self.assertEqual((out["count"], out["total"]), (2, 2))
        first, second = out["posts"]
        self.assertEqual(first["story"], "Providence")
        self.assertEqual(first["platform"], "youtube")
        self.assertEqual(first["link"], "https://www.youtube.com/watch?v=new")
        self.assertEqual((first["views"], first["likes"]), (25, None))
        self.assertNotIn("history", first)
        # Published but not read yet.
        self.assertEqual(second["link"], "https://www.instagram.com/p/old/")
        self.assertIsNone(second["views"])
        self.assertIsNone(second["read_at"])

    def test_filters(self):
        self.assertEqual(self.titles(platform="instagram"), ["Shots old"])
        self.assertEqual(self.titles(story_id=self.story.pk), ["Video new"])
        self.assertEqual(self.titles(limit=1), ["Video new"])
        # The new one went out on 20 December at 20:20: a day is all of it.
        for start, end, found in (
            ("2026-12-20", "2026-12-20", ["Video new"]),
            ("2026-12-20T20:21", None, []),
            (None, "2026-12-20T20:19", ["Shots old"]),
            ("2026-12-21", None, []),
        ):
            with self.subTest(start=start, end=end):
                self.assertEqual(
                    self.titles(published_from=start, published_to=end), found
                )

    def test_bad_filters_are_refused(self):
        for bad in (
            {"platform": "tiktok"},
            {"limit": 0},
            {"published_from": "yesterday"},
            {"published_to": 5},
        ):
            with self.subTest(bad=bad), self.assertRaises(SubmissionError):
                stats.report(**bad)

    def test_history_gives_each_day_in_order(self):
        first = stats.report(history=True)["posts"][0]
        self.assertEqual([d["views"] for d in first["history"]], [10, 25])

    def test_problems_name_what_couldnt_be_read(self):
        self.assertEqual(stats.report()["problems"], [])
        credentials.mark_insights(Platform.INSTAGRAM, False)
        credentials.mark_stats_error(Platform.YOUTUBE, "quota exceeded")
        problems = stats.report()["problems"]
        self.assertEqual(len(problems), 2)
        self.assertIn("instagram_manage_insights", problems[0])
        self.assertIn("quota exceeded", problems[1])
        self.assertEqual(len(stats.report(platform="youtube")["problems"]), 1)

    def test_queries_dont_grow_with_posts(self):
        for n in range(5):
            self.video(f"x{n}", story=self.story)
        with self.assertNumQueries(5):
            stats.report(history=True)
