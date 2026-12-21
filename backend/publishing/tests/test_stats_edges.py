"""Edge cases for reading post stats: bad answers, timing, odd filters."""

from datetime import timedelta

import requests

from publishing import stats, tasks, youtube
from publishing.models import (
    InstagramPost,
    Platform,
    PostStats,
    YouTubePost,
)
from publishing.service import SubmissionError
from publishing.tests import test_stats as base
from publishing.tests.helpers import FakeResponse


class ScheduleEdgeTests(base.StatsTestCase):
    now = base.NOW

    def test_a_new_post_is_read_by_the_next_run_that_starts_a_bit_early(self):
        # Beat doesn't fire to the second, and the last read was saved some
        # time after its run started.
        self.video(stats_checked_at=self.now - timedelta(hours=4, seconds=-30))
        self.youtube_gives({"v1": {"viewCount": "1"}})
        self.assertEqual(tasks.read_post_stats()["youtube"], 1)

    def test_a_daily_post_has_a_row_for_every_eve_day(self):
        post = self.video(age=timedelta(days=8))
        self.youtube_gives({"v1": {"viewCount": "1"}})
        start = self.now.replace(hour=0, minute=20)
        for run in range(6 * 30):
            # Each run's read lands a little earlier in the slot than the
            # one before: ordinary scheduler and queue jitter.
            self.now = start + timedelta(hours=4 * run, seconds=200 - run)
            tasks.read_post_stats()
        days = list(
            PostStats.objects.filter(submission=post.submission)
            .order_by("day")
            .values_list("day", flat=True)
        )
        missing = [
            str(start.date() + timedelta(days=n))
            for n in range(30)
            if start.date() + timedelta(days=n) not in days
        ]
        self.assertEqual(missing, [])


class AnswerEdgeTests(base.StatsTestCase):
    def test_zero_replaces_an_earlier_number_the_same_day(self):
        self.video()
        self.youtube_gives({"v1": {"viewCount": "5", "likeCount": "3"}})
        tasks.read_post_stats()
        self.now += timedelta(hours=3)
        YouTubePost.objects.update(stats_checked_at=None)
        self.youtube_gives({"v1": {"viewCount": "5", "likeCount": "0"}})
        tasks.read_post_stats()
        self.assertEqual(PostStats.objects.get().likes, 0)

    def test_a_quota_failure_in_the_second_batch_keeps_the_first(self):
        for n in range(51):
            self.video(f"v{n}")
        self.photo()
        self.instagram_gives()
        batches = []

        def answer(*call):
            batches.append(call[2]["params"]["id"].split(","))
            if len(batches) > 1:
                return base.graph_error(403, "quota exceeded", 403)
            return FakeResponse(
                body={
                    "items": [
                        {"id": i, "statistics": {"viewCount": "1"}}
                        for i in batches[0]
                    ]
                }
            )

        self.patch_http(youtube, [("GET", "/videos", answer)])
        self.assertEqual(
            tasks.read_post_stats(), {"youtube": 50, "instagram": 1}
        )
        self.assertEqual(
            YouTubePost.objects.filter(stats_checked_at=None).count(), 1
        )
        self.assertIn("quota", self.credential(Platform.YOUTUBE).stats_error)

    def test_an_answer_that_isnt_json_doesnt_stop_instagram(self):
        self.video()
        self.photo()
        self.instagram_gives()
        self.patch_http(
            youtube,
            [("GET", "/videos", FakeResponse(200, "<html>oops</html>"))],
        )
        self.assertEqual(tasks.read_post_stats()["instagram"], 1)

    def test_no_network_to_google_doesnt_stop_instagram(self):
        post = self.video()
        self.photo()
        self.instagram_gives()

        def down(*_args):
            raise requests.ConnectionError("down")

        self.patch_http(youtube, [("GET", "/videos", down)])
        self.assertEqual(tasks.read_post_stats()["instagram"], 1)
        post.refresh_from_db()
        self.assertIsNone(post.stats_checked_at)

    def test_partial_and_garbled_numbers_are_empty_not_a_crash(self):
        for n in ("bare", "junk", "good"):
            self.video(n)

        def answer(*_args):
            return FakeResponse(
                body={
                    "items": [
                        {"id": "bare"},
                        {
                            "id": "junk",
                            "statistics": {
                                "viewCount": "lots",
                                "likeCount": None,
                                "commentCount": "-1",
                            },
                        },
                        {"id": "good", "statistics": {"viewCount": "7"}},
                    ]
                }
            )

        self.patch_http(youtube, [("GET", "/videos", answer)])
        tasks.read_post_stats()
        rows = {r.submission.title: r for r in PostStats.objects.all()}
        self.assertEqual(rows["Video good"].views, 7)
        if "Video junk" in rows:
            junk = rows["Video junk"]
            self.assertEqual(
                (junk.views, junk.likes, junk.comments), (None, None, None)
            )

    def test_an_insight_with_no_value_keeps_the_others(self):
        self.photo()
        self.instagram_gives(
            insights=FakeResponse(
                body={
                    "data": [
                        {"name": "views", "values": []},
                        {"name": "reach"},
                        {"name": "saved", "values": [{"value": 4}]},
                    ]
                }
            )
        )
        tasks.read_post_stats()
        row = PostStats.objects.get()
        self.assertEqual(
            (row.views, row.reach, row.saves, row.likes), (None, None, 4, 9)
        )

    def test_a_long_error_fits_its_column(self):
        self.photo()
        self.instagram_gives(counts=base.graph_error(190, "x" * 2000))
        tasks.read_post_stats()
        self.assertLessEqual(len(InstagramPost.objects.get().stats_error), 500)
        self.assertLessEqual(
            len(self.credential(Platform.INSTAGRAM).stats_error), 500
        )


class ReportEdgeTests(base.StatsTestCase):
    def test_times_with_an_offset_and_midnight_are_exact(self):
        # Went out at 00:00:00 on 21 December.
        self.video(age=self.now - self.now.replace(hour=0, minute=0))
        for filters, found in (
            ({"published_to": "2026-12-20"}, 0),
            ({"published_from": "2026-12-21"}, 1),
            ({"published_from": "2026-12-21T02:00+02:00"}, 1),
            ({"published_from": "2026-12-21T00:00:01Z"}, 0),
            ({"published_to": "2026-12-20T19:00-05:00"}, 1),
        ):
            with self.subTest(filters=filters):
                self.assertEqual(stats.report(**filters)["count"], found)

    def test_dates_at_the_edge_of_the_calendar_dont_crash(self):
        self.video()
        for filters in (
            {"published_to": "9999-12-31"},
            {"published_from": "0001-01-01T00:00+01:00"},
        ):
            with self.subTest(filters=filters):
                try:
                    stats.report(**filters)
                except SubmissionError:
                    pass

    def test_history_is_held_to_25_posts_and_90_days(self):
        for n in range(30):
            post = self.video(f"v{n}")
            for back in (0, 89, 120):
                PostStats.objects.create(
                    submission=post.submission,
                    day=self.now.date() - timedelta(days=back),
                    views=back,
                    read_at=self.now - timedelta(days=back),
                )
        out = stats.report(history=True, limit=200)
        self.assertEqual(len(out["posts"]), 25)
        self.assertEqual(out["total"], 30)
        self.assertEqual(
            [d["views"] for d in out["posts"][0]["history"]], [89, 0]
        )
        self.assertEqual(out["posts"][0]["views"], 0)
