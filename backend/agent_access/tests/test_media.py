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
    Story,
    StoryStatus,
    Submission,
    SubmissionKind,
    SubmissionStatus,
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
