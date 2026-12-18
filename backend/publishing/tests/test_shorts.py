"""Shorts: one vertical upload goes out as a YouTube Short, a TikTok and an
Instagram Reel, approved as one story (#3654)."""

from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from agent_access import media_tools
from publishing import instagram, service, specs, stories, tasks
from publishing.models import (
    SHORT,
    InstagramPost,
    Platform,
    PublishingCredential,
    Submission,
    SubmissionKind,
    SubmissionStatus,
)
from publishing.tests.helpers import (
    FakeResponse,
    PublishingTestMixin,
    probe_json,
)

SHORT_FILE = {"content_type": "video/mp4", "size": 1000}
SHORT_DETAILS = {
    "title": "Rifter knife fight",
    "caption": "Rifter knife fight in Amamake",
    "summary": "A knife fight.",
    "music": "eve",
    "accept_terms": True,
}


def reel_probe(**over):
    return probe_json(
        **{"width": 1080, "height": 1920, "seconds": 30.0, **over}
    )


class ReelSpecTests(TestCase):
    def test_a_vertical_1080p_clip_fits_a_reel(self):
        result = specs.check_reel(reel_probe(), 1000)
        self.assertTrue(result.ok, result.problems)
        self.assertIn("Instagram Reel", result.fit_line())

    def test_a_reel_can_run_past_three_minutes(self):
        self.assertTrue(specs.check_reel(reel_probe(seconds=600.0), 1).ok)
        self.assertFalse(specs.check_reel(reel_probe(seconds=1000.0), 1).ok)

    def test_a_reel_is_300_mb_at_most(self):
        result = specs.check_reel(reel_probe(), 301 * 1024**2)
        self.assertIn("300 MB", result.fit_line())

    def test_a_4k_vertical_clip_is_too_wide_for_a_reel(self):
        result = specs.check_reel(reel_probe(width=2160, height=3840), 1)
        self.assertIn("wider than 1920", result.fit_line())

    def test_reel_audio_must_be_aac(self):
        data = reel_probe()
        data["streams"][1]["codec_name"] = "opus"
        self.assertIn("not AAC", specs.check_reel(data, 1).fit_line())


class MemberShortTests(PublishingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.link(Platform.YOUTUBE)
        self.link(Platform.INSTAGRAM, account_id="1784")
        self.link(Platform.TIKTOK, account_id="tt")

    def _short(self):
        return service.create_member_submission(
            self.submitter, SHORT, [SHORT_FILE], dict(SHORT_DETAILS)
        )

    def test_one_upload_makes_a_story_with_three_channels(self):
        first, targets = self._short()
        self.assertEqual(len(targets), 1)
        channels = Submission.objects.filter(story=first.story)
        self.assertEqual(
            sorted(channels.values_list("kind", flat=True)),
            ["clip", "reel", "video"],
        )
        self.assertEqual(
            set(channels.values_list("object_key", flat=True)),
            {targets[0].key},
        )
        self.assertEqual(first.story.title, "Rifter knife fight")

    def test_a_short_counts_once_against_the_daily_limit(self):
        for _ in range(5):
            self._short()
        with self.assertRaises(service.SubmissionError) as caught:
            self._short()
        self.assertEqual(caught.exception.status, 429)

    def test_marking_it_uploaded_checks_every_channel(self):
        first, _ = self._short()
        with mock.patch.object(tasks.check_submission, "apply_async") as check:
            with self.captureOnCommitCallbacks(execute=True):
                service.mark_uploaded(first, self.submitter)
        self.assertEqual(check.call_count, 3)
        self.assertFalse(
            Submission.objects.filter(
                story=first.story, status=SubmissionStatus.UPLOADING
            ).exists()
        )

    def test_a_short_goes_only_to_linked_platforms(self):
        PublishingCredential.objects.filter(platform=Platform.TIKTOK).delete()
        first, _ = self._short()
        self.assertEqual(
            sorted(
                Submission.objects.filter(story=first.story).values_list(
                    "kind", flat=True
                )
            ),
            ["reel", "video"],
        )

    def test_the_shared_file_stays_until_the_last_channel_is_done(self):
        first, targets = self._short()
        key = targets[0].key
        self.bucket.objects[key] = b"video"
        channels = list(Submission.objects.filter(story=first.story))
        Submission.objects.filter(story=first.story).update(
            status=SubmissionStatus.WAITING
        )
        Submission.objects.filter(pk=channels[0].pk).update(
            status=SubmissionStatus.PUBLISHED
        )
        tasks.delete_submission_files(channels[0].pk)
        self.assertIn(key, self.bucket.objects)
        Submission.objects.filter(story=first.story).update(
            status=SubmissionStatus.PUBLISHED
        )
        tasks.delete_submission_files(channels[1].pk)
        self.assertNotIn(key, self.bucket.objects)


class ReelPostTests(PublishingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.link(
            Platform.INSTAGRAM,
            account_id="1784",
            expires_at=timezone.now() + timedelta(days=50),
        )
        self.submission = Submission.objects.create(
            kind=SubmissionKind.REEL,
            submitter=self.submitter,
            caption="Rifter knife fight",
            credit_name="Pilot",
            status=SubmissionStatus.WAITING,
            object_key="incoming/9/short.mp4",
            size_bytes=1000,
        )
        self.bucket.objects["incoming/9/short.mp4"] = b"video"

    def _routes(self, state):
        return [
            ("POST", "/1784/media_publish", FakeResponse(200, {"id": "m1"})),
            ("POST", "/1784/media", FakeResponse(200, {"id": "c1"})),
            (
                "GET",
                "graph.facebook.com",
                lambda m, u, k: FakeResponse(
                    200,
                    (
                        {"status_code": state["code"]}
                        if k["params"]["fields"] == "status_code"
                        else {
                            "permalink": "https://www.instagram.com/reel/abc/",
                            "data": [],
                        }
                    ),
                ),
            ),
        ]

    def test_a_reel_posts_from_the_video_once_instagram_has_fetched_it(self):
        state = {"code": "IN_PROGRESS"}
        fake = self.patch_http(instagram, self._routes(state))
        service.approve(
            self.submission.pk, self.superuser, {"caption": "Final #EVE"}
        )
        with mock.patch("publishing.service.notify_user"):
            self.assertEqual(
                tasks.post_instagram(self.submission.pk), "waiting"
            )
            state["code"] = "FINISHED"
            self.assertEqual(tasks.post_instagram(self.submission.pk), "m1")
        made = [c for c in fake.calls if c[1].endswith("/1784/media")]
        self.assertEqual(len(made), 1)
        data = made[0][2]["data"]
        self.assertEqual(data["media_type"], "REELS")
        self.assertIn("incoming/9/short.mp4", data["video_url"])
        self.assertEqual(data["caption"], "Final #EVE")
        self.assertEqual(fake.count("POST", "media_publish"), 1)
        post = InstagramPost.objects.get(submission=self.submission)
        self.assertEqual(post.permalink, "https://www.instagram.com/reel/abc/")


class AgentReelTests(TestCase):
    def test_draft_post_offers_the_reel_kind(self):
        tool = next(t for t in media_tools.TOOLS if t.name == "draft_post")
        self.assertIn("reel", tool.properties["kind"]["enum"])


class SecondReviewTests(PublishingTestMixin, TestCase):
    """What the second reviews of #3654 found."""

    def setUp(self):
        super().setUp()
        self.link(Platform.YOUTUBE)
        self.link(Platform.INSTAGRAM, account_id="1784")
        self.link(Platform.TIKTOK, account_id="tt")
        first, targets = service.create_member_submission(
            self.submitter, SHORT, [SHORT_FILE], dict(SHORT_DETAILS)
        )
        self.story = first.story
        self.key = targets[0].key
        self.bucket.objects[self.key] = b"video"
        self.channels = {
            s.kind: s for s in Submission.objects.filter(story=self.story)
        }

    def test_a_channel_failing_its_check_settles_the_short(self):
        clip = self.channels[SubmissionKind.CLIP]
        Submission.objects.filter(story=self.story).update(
            status=SubmissionStatus.CHECKING
        )
        Submission.objects.filter(pk=clip.pk).update(
            status=SubmissionStatus.SCHEDULED
        )
        with self.captureOnCommitCallbacks(execute=True), mock.patch.object(
            tasks.delete_submission_files, "apply_async"
        ), mock.patch("publishing.service.notify_user"):
            for kind in (SubmissionKind.VIDEO, SubmissionKind.REEL):
                tasks._fail_check(  # pylint: disable=protected-access
                    self.channels[kind], ["too wide"], "Doesn't fit"
                )
        self.story.refresh_from_db()
        self.assertEqual(self.story.status, "approved")

    def test_a_short_whose_channels_all_fail_closes(self):
        Submission.objects.filter(story=self.story).update(
            status=SubmissionStatus.CHECKING
        )
        with self.captureOnCommitCallbacks(execute=True), mock.patch.object(
            tasks.delete_submission_files, "apply_async"
        ), mock.patch("publishing.service.notify_user"):
            for submission in self.channels.values():
                tasks._fail_check(  # pylint: disable=protected-access
                    submission, ["too short"], "Doesn't fit"
                )
        self.story.refresh_from_db()
        self.assertEqual(self.story.status, "sent_back")

    def test_a_clip_in_the_tiktok_drafts_no_longer_needs_the_file(self):
        Submission.objects.filter(story=self.story).update(
            status=SubmissionStatus.PUBLISHED
        )
        Submission.objects.filter(
            pk=self.channels[SubmissionKind.CLIP].pk
        ).update(status=SubmissionStatus.DRAFTED)
        tasks.delete_submission_files(self.channels[SubmissionKind.REEL].pk)
        self.assertNotIn(self.key, self.bucket.objects)

    def test_a_denied_channel_isnt_put_back_to_checking(self):
        reel = self.channels[SubmissionKind.REEL]
        Submission.objects.filter(pk=reel.pk).update(
            status=SubmissionStatus.DENIED
        )
        with mock.patch.object(tasks.check_submission, "apply_async") as check:
            with self.captureOnCommitCallbacks(execute=True):
                service.mark_uploaded(
                    self.channels[SubmissionKind.VIDEO], self.submitter
                )
        reel.refresh_from_db()
        self.assertEqual(reel.status, SubmissionStatus.DENIED)
        self.assertEqual(check.call_count, 2)

    def test_link_words_in_a_reel_caption_are_flagged(self):
        from publishing import (
            stories,
        )  # pylint: disable=import-outside-toplevel

        self.assertTrue(stories.copy_warnings("reel", "Click the link below"))
