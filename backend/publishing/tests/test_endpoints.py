"""/api/publishing: who may do what, and the sign-in flow."""

from unittest import mock

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from app.testing import auth_headers
from publishing import youtube
from publishing.models import (
    AgentReview,
    Platform,
    Submission,
    SubmissionKind,
    SubmissionStatus,
)
from publishing.tests.helpers import FakeResponse, PublishingTestMixin

API = "/api/publishing"


class AccessTests(PublishingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.link(Platform.YOUTUBE)

    def _start(self, user):
        return self.client.post(
            f"{API}/submissions",
            {
                "kind": "video",
                "files": [{"content_type": "video/mp4", "size": 2000}],
                "title": "T",
                "summary": "S",
                "music": "none",
                "accept_terms": True,
            },
            content_type="application/json",
            **auth_headers(user),
        )

    def test_a_media_submitter_gets_upload_links(self):
        response = self._start(self.submitter)
        self.assertEqual(response.status_code, 201, response.content)
        upload = response.json()["uploads"][0]
        self.assertEqual(upload["size"], 2000)
        self.assertTrue(upload["url"].startswith("https://b2.test/incoming/"))

    def test_a_pilot_without_the_rank_cant_submit(self):
        self.assertEqual(self._start(self.outsider).status_code, 403)

    def test_status_says_what_is_open(self):
        response = self.client.get(
            f"{API}/status", **auth_headers(self.submitter)
        )
        body = response.json()
        self.assertTrue(body["can_submit"])
        self.assertFalse(body["can_approve"])
        self.assertEqual(body["video_closed"], "")
        self.assertEqual(
            body["screenshots_closed"], "Instagram isn't linked yet."
        )
        self.assertIn("submitter", body["terms_text"])

    def test_uploaded_starts_the_check_for_the_owner_only(self):
        submission_id = self._start(self.submitter).json()["id"]
        other = self.client.post(
            f"{API}/submissions/{submission_id}/uploaded",
            **auth_headers(self.superuser),
        )
        self.assertEqual(other.status_code, 404)
        with mock.patch("publishing.tasks.check_submission.apply_async"):
            mine = self.client.post(
                f"{API}/submissions/{submission_id}/uploaded",
                **auth_headers(self.submitter),
            )
        self.assertEqual(mine.status_code, 200)
        self.assertEqual(
            Submission.objects.get(pk=submission_id).status,
            SubmissionStatus.CHECKING,
        )

    def _waiting(self, count):
        for n in range(count):
            submission = Submission.objects.create(
                kind=SubmissionKind.VIDEO,
                submitter=self.submitter,
                title=f"Video {n}",
                status=SubmissionStatus.WAITING,
            )
            for _ in range(2):
                AgentReview.objects.create(
                    submission=submission,
                    reviewer=self.superuser,
                    recommendation="approve",
                    checklist={"spec": "pass"},
                )

    def _approvals_queries(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(
                f"{API}/approvals", **auth_headers(self.superuser)
            )
        self.assertEqual(response.status_code, 200)
        return len(queries), response.json()

    def test_the_approvals_list_costs_the_same_queries_for_more_rows(self):
        self._waiting(1)
        self._approvals_queries()  # warms the gates and settings caches
        one, _ = self._approvals_queries()
        self._waiting(4)
        five, body = self._approvals_queries()
        self.assertEqual(len(body), 5)
        self.assertEqual(body[0]["review"]["recommendation"], "approve")
        self.assertEqual(one, five)

    def test_only_superusers_see_approvals_and_setup(self):
        for path in ("/approvals", "/setup"):
            self.assertEqual(
                self.client.get(
                    f"{API}{path}", **auth_headers(self.submitter)
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.get(
                    f"{API}{path}", **auth_headers(self.superuser)
                ).status_code,
                200,
            )

    def test_a_submitter_cant_approve(self):
        submission_id = self._start(self.submitter).json()["id"]
        response = self.client.post(
            f"{API}/submissions/{submission_id}/approve",
            {"title": "T"},
            content_type="application/json",
            **auth_headers(self.submitter),
        )
        self.assertEqual(response.status_code, 403)

    def test_setup_never_shows_a_secret(self):
        response = self.client.get(
            f"{API}/setup", **auth_headers(self.superuser)
        )
        text = response.content.decode()
        for secret in ("secret", "access-token", "refresh-token", "ig-secret"):
            self.assertNotIn(secret, text)
        steps = {s["key"]: s for s in response.json()["steps"]}
        self.assertTrue(steps["storage"]["done"])
        self.assertTrue(steps["youtube"]["done"])
        self.assertFalse(steps["instagram"]["done"])

    def test_storage_test_button(self):
        response = self.client.post(
            f"{API}/setup/test/storage", **auth_headers(self.superuser)
        )
        self.assertTrue(response.json()["ok"], response.json())


class SignInTests(PublishingTestMixin, TestCase):
    def _begin(self):
        response = self.client.get(
            f"{API}/connect/youtube",
            {"token": auth_headers(self.superuser)["HTTP_AUTHORIZATION"][7:]},
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("accounts.google.com", response["Location"])
        self.assertIn("youtube.upload", response["Location"])
        return self.client.session["publishing_oauth_state"]

    def test_a_non_superuser_cant_start_linking(self):
        response = self.client.get(
            f"{API}/connect/youtube",
            {"token": auth_headers(self.submitter)["HTTP_AUTHORIZATION"][7:]},
        )
        self.assertEqual(response.status_code, 403)

    def test_a_wrong_state_links_nothing(self):
        self._begin()
        response = self.client.get(
            f"{API}/youtube/callback", {"code": "c", "state": "forged"}
        )
        self.assertIn("error=state_mismatch", response["Location"])
        self.assertIn("/media/setup/", response["Location"])

    def test_signing_in_links_the_channel(self):
        state = self._begin()
        self.patch_http(
            youtube,
            [
                (
                    "POST",
                    "oauth2.googleapis.com/token",
                    FakeResponse(
                        200,
                        {
                            "access_token": "a",
                            "refresh_token": "r",
                            "expires_in": 3600,
                            "scope": " ".join(youtube.SCOPES),
                        },
                    ),
                ),
                (
                    "GET",
                    "/channels",
                    FakeResponse(
                        200,
                        {
                            "items": [
                                {
                                    "id": "UCx",
                                    "snippet": {"title": "Minmatar Fleet"},
                                }
                            ]
                        },
                    ),
                ),
            ],
        )
        response = self.client.get(
            f"{API}/youtube/callback", {"code": "c", "state": state}
        )
        self.assertIn("connected=youtube", response["Location"])
        setup = self.client.get(f"{API}/setup", **auth_headers(self.superuser))
        youtube_step = next(
            s for s in setup.json()["steps"] if s["key"] == "youtube"
        )
        self.assertIn(
            "Linked to Minmatar Fleet by boss", youtube_step["detail"]
        )
