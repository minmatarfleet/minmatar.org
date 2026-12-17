"""The agent media tools: review and draft, never approve or publish."""

import json
from unittest import mock

from django.test import TestCase

from agent_access import media_tools
from agent_access.keys import create_key
from agent_access.models import AgentMediaCall, AgentMediaSettings
from publishing.models import (
    AgentReview,
    Platform,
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
