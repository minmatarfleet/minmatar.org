"""The agent media tools: review and draft, never approve or publish."""

import json
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from agent_access import media_tools
from agent_access.keys import create_key
from agent_access.models import AgentMediaCall, AgentMediaSettings
from publishing.models import (
    AgentReview,
    Platform,
    PostStats,
    Story,
    StoryStatus,
    Submission,
    SubmissionKind,
    SubmissionStatus,
    YouTubePost,
    YouTubeStatus,
)
from publishing.tests.helpers import PublishingTestMixin, png_bytes

URL = "/api/agent/media/mcp"


class MediaToolTests(PublishingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.link(Platform.YOUTUBE)
        self.link(Platform.INSTAGRAM, account_id="1784")
        self.key, self.raw = create_key("reviewer", can_review_media=True)
        self.plain, self.plain_raw = create_key("plain")
        self.submission = Submission.objects.create(
            kind=SubmissionKind.VIDEO,
            submitter=self.submitter,
            title="Providence",
            object_key="incoming/1/v.mp4",
            frame_sheet_key="derived/1/sheet.jpg",
            status=SubmissionStatus.WAITING,
        )
        self.bucket.objects["derived/1/sheet.jpg"] = png_bytes(1600, 600)

    def call(self, name, raw=None, **arguments):
        response = self.client.post(
            URL,
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": arguments},
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {raw or self.raw}",
        )
        return response

    def test_there_is_no_approve_or_publish_tool(self):
        names = {t.name for t in media_tools.TOOLS}
        self.assertEqual(
            names,
            {
                "list_pending",
                "get_submission",
                "get_media",
                "add_review",
                "draft_post",
                "draft_story",
                "list_schedule",
                "post_stats",
                "start_upload",
                "start_footage_upload",
                "find_footage",
                "describe_footage",
            },
        )

    def test_a_key_without_the_media_flag_is_refused(self):
        response = self.call(
            "add_review",
            raw=self.plain_raw,
            submission_id=self.submission.pk,
            recommendation="approve",
            checklist={},
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(AgentReview.objects.exists())

    def test_add_review_records_the_review_and_the_call(self):
        result = self.call(
            "add_review",
            submission_id=self.submission.pk,
            recommendation="approve",
            checklist={"spec": "pass", "frames": "pass"},
            title="Second Providence War",
            tags=["EVE Online"],
        ).json()["result"]
        self.assertFalse(result["isError"], result)
        review = AgentReview.objects.get()
        self.assertEqual(review.agent_key, self.key)
        self.assertEqual(review.title, "Second Providence War")
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.WAITING)
        self.assertTrue(
            AgentMediaCall.objects.filter(tool="add_review", ok=True).exists()
        )

    def test_writes_switched_off_refuse_reviews(self):
        AgentMediaSettings.objects.update_or_create(
            pk=1, defaults={"writes_enabled": False}
        )
        result = self.call(
            "add_review",
            submission_id=self.submission.pk,
            recommendation="approve",
            checklist={},
        ).json()["result"]
        self.assertTrue(result["isError"])
        self.assertIn("switched off", result["content"][0]["text"])

    def test_get_media_returns_the_frame_sheet_as_an_image(self):
        result = self.call(
            "get_media", submission_id=self.submission.pk
        ).json()["result"]
        kinds = [c["type"] for c in result["content"]]
        self.assertEqual(kinds, ["text", "image"])
        self.assertEqual(result["content"][1]["mimeType"], "image/jpeg")
        self.assertNotIn("_images", result["structuredContent"])

    def test_draft_post_queues_a_draft_for_a_superuser(self):
        with mock.patch(
            "publishing.service._private_address", return_value=False
        ):
            result = self.call(
                "draft_post",
                kind="screenshots",
                media_urls=["https://cdn.example/1.png"],
                credit_name="Pilot",
                caption="Rifters",
            ).json()["result"]
        self.assertFalse(result["isError"], result)
        draft = Submission.objects.get(source="agent")
        self.assertEqual(draft.agent_key, self.key)
        self.assertEqual(draft.status, SubmissionStatus.UPLOADING)

    def test_draft_post_refuses_private_hosts(self):
        result = self.call(
            "draft_post",
            kind="screenshots",
            media_urls=["https://127.0.0.1/1.png"],
            credit_name="Pilot",
            caption="x",
        ).json()["result"]
        self.assertTrue(result["isError"])
        self.assertFalse(Submission.objects.filter(source="agent").exists())


class MediaToolReadAndRefusalTests(MediaToolTests):
    """Reading the queue and every refusal the tools give an agent."""

    def _result(self, name, **arguments):
        return self.call(name, **arguments).json()["result"]

    def _refused(self, name, **arguments):
        result = self._result(name, **arguments)
        self.assertTrue(result["isError"], result)
        return result["content"][0]["text"]

    def test_list_pending_says_which_are_reviewed(self):
        AgentReview.objects.create(
            submission=self.submission,
            agent_key=self.key,
            recommendation="approve",
        )
        out = self._result("list_pending")["structuredContent"]
        self.assertEqual(out["count"], 1)
        self.assertTrue(out["pending"][0]["reviewed"])
        self.assertEqual(out["pending"][0]["latest_recommendation"], "approve")

    def test_get_submission_gives_the_probe_reviews_and_draft(self):
        self.submission.probe = {
            "format": {"duration": "60.0", "bit_rate": "8000000"},
            "streams": [
                {"codec_type": "video", "width": 1920, "height": 1080}
            ],
        }
        self.submission.save(update_fields=["probe"])
        out = self._result("get_submission", submission_id=self.submission.pk)[
            "structuredContent"
        ]
        self.assertEqual(out["probe"]["duration"], "60.0")
        self.assertEqual(out["probe"]["streams"][0]["width"], 1920)
        self.assertIn("draft_copy", out)

    def test_bad_ids_and_missing_submissions_are_refused(self):
        self.assertIn(
            "must be a number",
            self._refused("get_submission", submission_id="abc"),
        )
        self.assertIn(
            "No such submission",
            self._refused("get_submission", submission_id=99999),
        )

    def test_get_media_refuses_deleted_or_unready_files(self):
        Submission.objects.filter(pk=self.submission.pk).update(
            frame_sheet_key=""
        )
        self.assertIn(
            "frame sheet",
            self._refused("get_media", submission_id=self.submission.pk),
        )
        Submission.objects.filter(pk=self.submission.pk).update(
            files_deleted_at=self.submission.created_at
        )
        self.assertIn(
            "deleted",
            self._refused("get_media", submission_id=self.submission.pk),
        )

    def test_get_media_returns_rendered_screenshots(self):
        shots = Submission.objects.create(
            kind=SubmissionKind.SCREENSHOTS,
            submitter=self.submitter,
            caption="Rifters",
            status=SubmissionStatus.WAITING,
        )
        image = shots.images.create(
            position=0, original_key="incoming/2/0.png", rendered_key=""
        )
        self.assertIn(
            "rendered",
            self._refused("get_media", submission_id=shots.pk),
        )
        image.rendered_key = "rendered/2/0.jpg"
        image.save(update_fields=["rendered_key"])
        self.bucket.objects["rendered/2/0.jpg"] = png_bytes(1440, 1440)
        result = self._result("get_media", submission_id=shots.pk)
        self.assertEqual(
            [c["type"] for c in result["content"]], ["text", "image"]
        )

    def test_add_review_refusals(self):
        cases = [
            ({"recommendation": "publish", "checklist": {}}, "recommendation"),
            ({"recommendation": "approve", "checklist": []}, "checklist"),
            (
                {"recommendation": "approve", "checklist": {}, "tags": "x"},
                "tags",
            ),
        ]
        for extra, words in cases:
            with self.subTest(words=words):
                self.assertIn(
                    words,
                    self._refused(
                        "add_review", submission_id=self.submission.pk, **extra
                    ),
                )
        Submission.objects.filter(pk=self.submission.pk).update(
            status=SubmissionStatus.DENIED
        )
        self.assertIn(
            "waiting",
            self._refused(
                "add_review",
                submission_id=self.submission.pk,
                recommendation="approve",
                checklist={},
            ),
        )

    def test_tools_switched_off_and_the_rate_limit(self):
        AgentMediaSettings.objects.update_or_create(
            pk=1, defaults={"enabled": False}
        )
        self.assertEqual(self.call("list_pending").status_code, 403)
        AgentMediaSettings.objects.update_or_create(
            pk=1, defaults={"enabled": True, "calls_per_minute": 1}
        )
        self._result("list_pending")
        self.assertIn("Rate limit", self._refused("list_pending"))

    def test_an_unexpected_error_is_an_internal_error_for_the_agent(self):
        with mock.patch.object(
            media_tools, "_submission", side_effect=RuntimeError("boom")
        ), self.assertLogs("agent_access.media_tools", level="ERROR"):
            text = self._refused(
                "get_submission", submission_id=self.submission.pk
            )
        self.assertEqual(text, "Internal error")


class StoryToolTests(MediaToolReadAndRefusalTests):
    """draft_story, draft_post into a story, and list_schedule (#3654)."""

    def _draft_story(self, **arguments):
        return self._result(
            "draft_story",
            title="Athanor paused with 0 seconds left",
            discord_text="New AAR: https://my.minmatar.org/x",
            proposed_for="2099-01-02T13:00",
            **arguments,
        )

    def test_draft_story_then_a_channel_joins_it(self):
        result = self._draft_story()
        self.assertFalse(result["isError"], result)
        story_id = result["structuredContent"]["story_id"]
        story = Story.objects.get(pk=story_id)
        self.assertEqual(story.agent_key, self.key)
        self.assertEqual(
            story.proposed_for.isoformat(), "2099-01-02T13:00:00+00:00"
        )
        with mock.patch(
            "publishing.service._private_address", return_value=False
        ):
            posted = self._result(
                "draft_post",
                kind="screenshots",
                media_urls=["https://cdn.example/1.png"],
                credit_name="Pilot",
                caption="Outnumbered",
                story_id=story_id,
            )
        self.assertFalse(posted["isError"], posted)
        self.assertEqual(posted["structuredContent"]["story_id"], story_id)

    def test_draft_story_has_a_daily_limit(self):
        with mock.patch("publishing.service.AGENT_DRAFTS_PER_DAY", 2):
            self.assertFalse(self._draft_story()["isError"])
            self.assertFalse(self._draft_story()["isError"])
            self.assertIn(
                "Too many",
                self._refused(
                    "draft_story",
                    title="Third",
                    proposed_for="2099-01-02T13:00",
                ),
            )

    def test_draft_story_refuses_a_past_time_and_a_bad_link(self):
        self.assertIn(
            "future",
            self._refused(
                "draft_story", title="Old", proposed_for="2020-01-01T00:00"
            ),
        )
        self.assertIn(
            "https",
            self._refused(
                "draft_story", title="Old", origin_link="http://x.example"
            ),
        )
        self.assertIn(
            "ISO", self._refused("draft_story", title="T", proposed_for="soon")
        )
        self.assertIn("title", self._refused("draft_story", title=" "))

    def test_another_keys_story_is_refused(self):

        story = Story.objects.create(title="Not yours")
        with mock.patch(
            "publishing.service._private_address", return_value=False
        ):
            text = self._refused(
                "draft_post",
                kind="screenshots",
                media_urls=["https://cdn.example/1.png"],
                credit_name="Pilot",
                caption="x",
                story_id=story.pk,
            )
        self.assertIn("No such story", text)

    def test_list_schedule_shows_stories_sent_back_with_the_note(self):

        Story.objects.create(
            title="Siege green",
            agent_key=self.key,
            status=StoryStatus.SENT_BACK,
            sent_back_note="Lead with the timer",
            sent_back_at=timezone.now(),
        )
        out = self._result("list_schedule")["structuredContent"]
        self.assertEqual(out["sent_back"][0]["note"], "Lead with the timer")
        self.assertEqual(out["scheduled"], [])


class AgentUploadTests(MediaToolReadAndRefusalTests):
    """start_upload, then draft_post from upload_keys: an agent's own files
    take the members' presigned-PUT route (no public link needed)."""

    def setUp(self):
        super().setUp()
        self.link(Platform.TIKTOK, account_id="tt")

    def _start(self, *files):
        return self._result("start_upload", files=list(files))

    def test_start_upload_gives_a_put_link_in_the_keys_own_folder(self):
        result = self._start({"content_type": "video/mp4", "size": 9_000_000})
        self.assertFalse(result["isError"], result)
        upload = result["structuredContent"]["uploads"][0]
        self.assertTrue(
            upload["upload_key"].startswith(f"agent/k{self.key.pk}/")
        )
        self.assertTrue(upload["upload_key"].endswith(".mp4"))
        self.assertIn("put&type=video/mp4&size=9000000", upload["put_url"])
        self.assertFalse(Submission.objects.filter(source="agent").exists())

    def test_start_upload_refuses_other_types_and_sizes(self):
        self.assertIn(
            "content_type",
            self._refused(
                "start_upload",
                files=[{"content_type": "image/gif", "size": 10}],
            ),
        )
        self.assertIn(
            "30 MB",
            self._refused(
                "start_upload",
                files=[{"content_type": "image/png", "size": 31 * 1024**2}],
            ),
        )
        self.assertIn("1 to 10", self._refused("start_upload", files=[]))

    def test_a_short_from_one_upload_checks_all_three_channels(self):
        key = self._start({"content_type": "video/mp4", "size": 4})[
            "structuredContent"
        ]["uploads"][0]["upload_key"]
        self.bucket.objects[key] = b"mp4!"
        story_id = self._result("draft_story", title="Schedule")[
            "structuredContent"
        ]["story_id"]
        with mock.patch(
            "publishing.tasks.check_submission.apply_async"
        ) as check, self.captureOnCommitCallbacks(execute=True):
            for kind in ("video", "clip", "reel"):
                posted = self._result(
                    "draft_post",
                    kind=kind,
                    upload_keys=[key],
                    credit_name="Minmatar Fleet",
                    title="We're now on a schedule",
                    summary="What's coming",
                    caption="What's coming",
                    music="eve",
                    story_id=story_id,
                )
                self.assertFalse(posted["isError"], posted)
        drafts = Submission.objects.filter(story_id=story_id)
        self.assertEqual(drafts.count(), 3)
        for draft in drafts:
            self.assertEqual(draft.object_key, key)
            self.assertEqual(draft.content_type, "video/mp4")
            self.assertEqual(draft.size_bytes, 4)
            self.assertEqual(draft.status, SubmissionStatus.CHECKING)
            self.assertEqual(draft.source_urls, [])
        self.assertEqual(check.call_count, 3)

    def test_screenshots_from_uploads_keep_their_order(self):
        keys = [
            u["upload_key"]
            for u in self._start(
                {"content_type": "image/png", "size": 3},
                {"content_type": "image/jpeg", "size": 3},
            )["structuredContent"]["uploads"]
        ]
        for key in keys:
            self.bucket.objects[key] = b"img"
        with mock.patch("publishing.tasks.check_submission.apply_async"):
            posted = self._result(
                "draft_post",
                kind="screenshots",
                upload_keys=keys,
                credit_name="Pilot",
                caption="Slides",
            )
        self.assertFalse(posted["isError"], posted)
        draft = Submission.objects.get(source="agent")
        self.assertEqual(
            [i.original_key for i in draft.images.order_by("position")], keys
        )
        self.assertEqual(draft.images.first().content_type, "image/png")

    def test_draft_post_refuses_missing_foreign_and_mixed_uploads(self):
        key = self._start({"content_type": "video/mp4", "size": 4})[
            "structuredContent"
        ]["uploads"][0]["upload_key"]
        base = {"kind": "clip", "credit_name": "P", "caption": "c"}
        self.assertIn(
            "isn't in the bucket",
            self._refused("draft_post", upload_keys=[key], **base),
        )
        self.bucket.objects["agent/k999/x.mp4"] = b"mp4!"
        self.assertIn(
            "Not one of your uploads",
            self._refused(
                "draft_post", upload_keys=["agent/k999/x.mp4"], **base
            ),
        )
        self.bucket.objects[key] = b"mp4!"
        self.assertIn(
            "not both",
            self._refused(
                "draft_post",
                upload_keys=[key],
                media_urls=["https://cdn.example/1.mp4"],
                **base,
            ),
        )
        self.assertIn("not both", self._refused("draft_post", **base))
        png = self._start({"content_type": "image/png", "size": 3})[
            "structuredContent"
        ]["uploads"][0]["upload_key"]
        self.bucket.objects[png] = b"img"
        self.assertIn(
            "MP4 or MOV",
            self._refused("draft_post", upload_keys=[png], **base),
        )
        self.assertFalse(Submission.objects.filter(source="agent").exists())

    def test_a_screenshot_upload_can_be_in_one_open_draft_only(self):
        key = self._start({"content_type": "image/png", "size": 3})[
            "structuredContent"
        ]["uploads"][0]["upload_key"]
        self.bucket.objects[key] = b"img"
        base = {"kind": "screenshots", "credit_name": "P", "caption": "c"}
        self.assertIn(
            "named once",
            self._refused("draft_post", upload_keys=[key, key], **base),
        )
        with mock.patch("publishing.tasks.check_submission.apply_async"):
            first = self._result("draft_post", upload_keys=[key], **base)
        self.assertFalse(first["isError"], first)
        self.assertIn(
            "already in another draft",
            self._refused("draft_post", upload_keys=[key], **base),
        )

    def test_start_upload_refuses_when_the_bucket_isnt_set_up(self):
        with mock.patch("publishing.storage.configured", return_value=False):
            text = self._refused(
                "start_upload",
                files=[{"content_type": "image/png", "size": 3}],
            )
        self.assertIn("isn't set up", text)


class PostStatsToolTests(MediaToolTests):
    def _published(self):
        self.submission.status = SubmissionStatus.PUBLISHED
        self.submission.save()
        YouTubePost.objects.create(
            submission=self.submission,
            title="Providence",
            video_id="abc",
            status=YouTubeStatus.PUBLIC,
            made_public_at=timezone.now(),
        )
        PostStats.objects.create(
            submission=self.submission,
            day=timezone.now().date(),
            views=120,
            read_at=timezone.now(),
        )

    def test_post_stats_gives_the_numbers(self):
        self._published()
        result = self.call("post_stats", platform="youtube").json()["result"]
        self.assertFalse(result["isError"], result)
        out = json.loads(result["content"][0]["text"])
        self.assertEqual(out["posts"][0]["views"], 120)
        self.assertEqual(
            out["posts"][0]["link"], "https://www.youtube.com/watch?v=abc"
        )

    def test_post_stats_works_with_writes_switched_off(self):
        AgentMediaSettings.objects.update_or_create(
            pk=1, defaults={"writes_enabled": False}
        )
        result = self.call("post_stats").json()["result"]
        self.assertFalse(result["isError"], result)

    def test_post_stats_refuses_bad_filters(self):
        for bad in (
            {"platform": "tiktok"},
            {"story_id": "7"},
            {"limit": True},
            {"history": "yes"},
            {"published_from": "yesterday"},
        ):
            with self.subTest(bad=bad):
                result = self.call("post_stats", **bad).json()["result"]
                self.assertTrue(result["isError"], result)
                self.assertNotIn("Internal", result["content"][0]["text"])

    def test_post_stats_is_refused_without_the_media_flag(self):
        response = self.call("post_stats", raw=self.plain_raw)
        self.assertEqual(response.status_code, 404)
