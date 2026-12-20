"""TikTok: vertical clips posted to the alliance account, or sent to its
drafts."""

from datetime import timedelta
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from django.test import TestCase
from django.utils import timezone

from app.testing import auth_headers
from publishing import credentials, service, specs, tasks, tiktok
from publishing.models import (
    Platform,
    PublishingCredential,
    PublishingSettings,
    Story,
    Submission,
    SubmissionKind,
    SubmissionStatus,
    TikTokPost,
    TikTokPrivacy,
    TikTokStatus,
)
from publishing.tests.helpers import (
    FakeResponse,
    PublishingTestMixin,
    png_bytes,
    probe_json,
)

API = "/api/publishing"
UPLOAD_URL = "https://open-upload.tiktokapis.com/video/?upload_id=u1"
CLIP_DETAILS = {"caption": "Rifter knife fight", "music": "eve"}


def ok(data):
    return FakeResponse(200, {"data": data, "error": {"code": "ok"}})


def refused(status, code, message=""):
    return FakeResponse(
        status, {"data": {}, "error": {"code": code, "message": message}}
    )


def clip_probe(width=1080, height=1920, seconds=30.0, fps="60/1"):
    return probe_json(
        width=width, height=height, seconds=seconds, fps=fps, audio=False
    )


class ClipSpecTests(TestCase):
    def test_a_vertical_1080p_clip_fits(self):
        result = specs.check_clip(clip_probe(), 1000)
        self.assertTrue(result.ok, result.problems)
        self.assertEqual(
            result.fit_line(), "Fits: TikTok clip, 1080p60, 0:30."
        )

    def test_a_clip_without_audio_fits(self):
        self.assertTrue(specs.check_clip(clip_probe(), 1000).ok)

    def test_a_landscape_clip_is_refused(self):
        result = specs.check_clip(clip_probe(width=1920, height=1080), 1000)
        self.assertIn("isn't vertical", result.fit_line())

    def test_a_4_by_5_clip_is_refused(self):
        result = specs.check_clip(clip_probe(width=1080, height=1350), 1000)
        self.assertIn("isn't 9:16", result.fit_line())

    def test_a_clip_below_720_wide_is_refused(self):
        result = specs.check_clip(clip_probe(width=540, height=960), 1000)
        self.assertIn("below 720×1280", result.fit_line())

    def test_three_seconds_to_three_minutes(self):
        self.assertFalse(specs.check_clip(clip_probe(seconds=2.5), 1).ok)
        self.assertTrue(specs.check_clip(clip_probe(seconds=3), 1).ok)
        self.assertTrue(specs.check_clip(clip_probe(seconds=180), 1).ok)
        result = specs.check_clip(clip_probe(seconds=181), 1)
        self.assertIn("at most 3 minutes", result.fit_line())

    def test_a_clip_over_500_mb_is_refused(self):
        result = specs.check_clip(clip_probe(), 500 * 1024**2 + 1)
        self.assertIn("larger than 500 MB", result.fit_line())


class ClipSubmitTests(PublishingTestMixin, TestCase):
    def _submit(self, size=1000, **details):
        return service.create_member_submission(
            self.submitter,
            SubmissionKind.CLIP,
            [{"content_type": "video/mp4", "size": size}],
            {**CLIP_DETAILS, "accept_terms": True, **details},
        )

    def test_closed_until_tiktok_is_linked(self):
        self.assertEqual(
            service.open_for(SubmissionKind.CLIP), "TikTok isn't linked yet."
        )
        with self.assertRaises(service.SubmissionError) as caught:
            self._submit()
        self.assertEqual(caught.exception.status, 503)

    def test_a_clip_gets_one_upload_link(self):
        self.link(Platform.TIKTOK)
        submission, targets = self._submit()
        self.assertEqual(len(targets), 1)
        self.assertEqual(submission.kind, SubmissionKind.CLIP)
        self.assertEqual(submission.object_key, targets[0].key)

    def test_a_clip_over_500_mb_is_refused_before_uploading(self):
        self.link(Platform.TIKTOK)
        with self.assertRaises(service.SubmissionError) as caught:
            self._submit(size=500 * 1024**2 + 1)
        self.assertIn("500 MB", caught.exception.message)

    def test_a_clip_needs_a_caption(self):
        self.link(Platform.TIKTOK)
        with self.assertRaises(service.SubmissionError) as caught:
            self._submit(caption=" ")
        self.assertIn("caption", caught.exception.message)

    def test_the_check_uses_the_clip_spec_and_makes_a_frame_sheet(self):
        self.link(Platform.TIKTOK)
        submission, targets = self._submit()
        self.bucket.objects[targets[0].key] = b"x" * 1000
        submission.status = SubmissionStatus.CHECKING
        submission.save()
        with mock.patch(
            "publishing.probe.probe", return_value=clip_probe()
        ), mock.patch(
            "publishing.probe.frame_at", return_value=png_bytes(36, 64)
        ):
            tasks.check_submission(submission.pk)
        submission.refresh_from_db()
        self.assertEqual(submission.status, SubmissionStatus.WAITING)
        self.assertEqual(
            submission.fit_line, "Fits: TikTok clip, 1080p60, 0:30."
        )
        self.assertTrue(submission.frame_sheet_key)

    def test_the_caption_starts_from_the_tiktok_hashtags(self):
        self.link(Platform.TIKTOK)
        submission, _ = self._submit()
        copy = service.draft_copy(submission)
        self.assertIn("Rifter knife fight", copy["caption"])
        self.assertIn(
            PublishingSettings.get().tiktok_hashtags, copy["caption"]
        )

    def test_an_agent_can_draft_a_clip_from_one_link(self):
        self.link(Platform.TIKTOK)
        with mock.patch.object(
            service, "_private_address", return_value=False
        ):
            with self.assertRaises(service.SubmissionError):
                service.create_agent_draft(
                    SubmissionKind.CLIP,
                    ["https://cdn.example/a.mp4", "https://cdn.example/b.mp4"],
                    {**CLIP_DETAILS, "credit_name": "Pilot"},
                    user=self.superuser,
                )
            submission = service.create_agent_draft(
                SubmissionKind.CLIP,
                ["https://cdn.example/a.mp4"],
                {**CLIP_DETAILS, "credit_name": "Pilot"},
                user=self.superuser,
            )
        self.assertEqual(submission.kind, SubmissionKind.CLIP)


class TikTokLinkTests(PublishingTestMixin, TestCase):
    def _tokens(self, scope="user.info.basic,video.upload", **extra):
        return FakeResponse(
            200,
            {
                "access_token": "act.1",
                "refresh_token": "rft.1",
                "expires_in": 86400,
                "refresh_expires_in": 31536000,
                "open_id": "open-1",
                "scope": scope,
                "token_type": "Bearer",
                **extra,
            },
        )

    def test_the_sign_in_link_asks_to_post_directly_too(self):
        url = tiktok.authorize_url("st")
        query = parse_qs(urlsplit(url).query)
        self.assertTrue(url.startswith("https://www.tiktok.com/v2/auth/"))
        self.assertEqual(query["client_key"], ["tt-key"])
        self.assertEqual(
            query["scope"], ["user.info.basic,video.upload,video.publish"]
        )
        self.assertEqual(
            query["redirect_uri"],
            ["https://api.minmatar.org/api/publishing/tiktok/callback"],
        )

    def test_linking_stores_the_account_and_when_the_sign_in_ends(self):
        fake = self.patch_http(
            tiktok,
            [
                ("POST", "/oauth/token/", self._tokens()),
                (
                    "GET",
                    "/user/info/",
                    ok(
                        {
                            "user": {
                                "open_id": "open-1",
                                "display_name": "minmatarfleet",
                            }
                        }
                    ),
                ),
            ],
        )
        credential = tiktok.link("code", self.superuser)
        self.assertEqual(credential.account_id, "open-1")
        self.assertEqual(credential.account_name, "minmatarfleet")
        self.assertEqual(credentials.refresh_token(credential), "rft.1")
        self.assertGreater(
            credential.refresh_expires_at,
            timezone.now() + timedelta(days=360),
        )
        sent = fake.calls[0][2]["data"]
        self.assertEqual(sent["client_secret"], "tt-secret")
        self.assertEqual(sent["grant_type"], "authorization_code")

    def test_a_sign_in_without_video_upload_is_refused(self):
        self.patch_http(
            tiktok,
            [("POST", "/oauth/token/", self._tokens(scope="user.info.basic"))],
        )
        with self.assertRaises(tiktok.TikTokError) as caught:
            tiktok.link("code", self.superuser)
        self.assertIn("Tick every permission", str(caught.exception))
        self.assertFalse(PublishingCredential.objects.exists())

    def test_a_refresh_stores_the_new_refresh_token(self):
        """TikTok ends the old refresh token when it issues a new one."""
        self.link(
            Platform.TIKTOK,
            account_id="open-1",
            expires_at=timezone.now() - timedelta(minutes=1),
        )
        self.patch_http(
            tiktok,
            [
                (
                    "POST",
                    "/oauth/token/",
                    self._tokens(access_token="act.2", refresh_token="rft.2"),
                )
            ],
        )
        self.assertEqual(tiktok.access_token(), "act.2")
        credential = credentials.get(Platform.TIKTOK)
        self.assertEqual(credentials.refresh_token(credential), "rft.2")
        self.assertGreater(credential.token_expires_at, timezone.now())

    def test_a_refused_refresh_is_recorded_and_superusers_hear(self):
        self.link(Platform.TIKTOK)
        self.patch_http(
            tiktok,
            [
                (
                    "POST",
                    "/oauth/token/",
                    FakeResponse(
                        400,
                        {
                            "error": "invalid_grant",
                            "error_description": "Refresh token expired",
                        },
                    ),
                )
            ],
        )
        with mock.patch("publishing.service.notify_users") as notify:
            with self.assertRaises(tiktok.TikTokError):
                tasks.refresh_tiktok_token()
        self.assertIn("linking again", notify.call_args.args[2]["title"])
        credential = credentials.get(Platform.TIKTOK)
        self.assertIn("Refresh token expired", credential.last_error)

    def test_a_worker_that_waited_uses_the_fresh_token(self):
        """Two workers find the token expired; the second must not rotate
        the refresh token again."""
        self.link(
            Platform.TIKTOK, expires_at=timezone.now() + timedelta(hours=1)
        )
        fake = self.patch_http(
            tiktok, [("POST", "/oauth/token/", self._tokens())]
        )
        tiktok.refresh()
        self.assertEqual(fake.count("POST", "/oauth/token/"), 0)
        tiktok.refresh(force=True)
        self.assertEqual(fake.count("POST", "/oauth/token/"), 1)

    def test_tiktok_being_down_is_not_a_broken_sign_in(self):
        self.link(Platform.TIKTOK)
        self.patch_http(
            tiktok, [("POST", "/oauth/token/", FakeResponse(503, {}))]
        )
        with mock.patch("publishing.service.notify_users") as notify:
            with self.assertRaises(tiktok.TikTokError):
                tasks.refresh_tiktok_token()
        notify.assert_not_called()
        self.assertEqual(credentials.get(Platform.TIKTOK).last_error, "")

    def test_superusers_are_warned_two_weeks_before_the_sign_in_ends(self):
        self.link(Platform.TIKTOK)
        self.patch_http(
            tiktok,
            [
                (
                    "POST",
                    "/oauth/token/",
                    self._tokens(refresh_expires_in=10 * 86400),
                )
            ],
        )
        with mock.patch("publishing.service.notify_users") as notify:
            self.assertEqual(tasks.refresh_tiktok_token(), "ok")
        self.assertEqual(
            notify.call_args.args[2]["title"], "Link TikTok again soon"
        )

    def test_no_warning_while_the_sign_in_has_long_to_run(self):
        self.link(Platform.TIKTOK)
        self.patch_http(tiktok, [("POST", "/oauth/token/", self._tokens())])
        with mock.patch("publishing.service.notify_users") as notify:
            tasks.refresh_tiktok_token()
        notify.assert_not_called()

    def test_the_setup_test_reads_the_linked_account(self):
        self.link(
            Platform.TIKTOK,
            account_id="open-1",
            expires_at=timezone.now() + timedelta(hours=1),
        )
        self.patch_http(
            tiktok,
            [("GET", "/user/info/", ok({"user": {"open_id": "open-2"}}))],
        )
        self.assertIn("different account", tiktok.test_connection())


class TikTokUploadTests(PublishingTestMixin, TestCase):
    SIZE = tiktok.CHUNK_BYTES * 4 + 123  # bigger than one whole-file upload

    def setUp(self):
        super().setUp()
        self.link(
            Platform.TIKTOK,
            account_id="open-1",
            expires_at=timezone.now() + timedelta(hours=1),
        )
        self.submission = Submission.objects.create(
            kind=SubmissionKind.CLIP,
            submitter=self.submitter,
            caption="Rifter knife fight",
            object_key="incoming/1/c.mp4",
            content_type="video/mp4",
            size_bytes=self.SIZE,
            frame_sheet_key="derived/1/s.jpg",
            status=SubmissionStatus.WAITING,
        )
        self.bucket.objects["incoming/1/c.mp4"] = b"c" * self.SIZE
        self.bucket.objects["derived/1/s.jpg"] = b"s"

    def _approve(self):
        with self.captureOnCommitCallbacks(execute=False):
            service.approve(
                self.submission.pk, self.superuser, {"caption": "Go #EVE"}
            )
        return TikTokPost.objects.get(submission=self.submission)

    def _chunks(self, fail_at=None, status=403):
        state = {"puts": 0}

        def chunk(method, url, kwargs):
            state["puts"] += 1
            if fail_at == state["puts"]:
                return FakeResponse(status)
            last = kwargs["headers"]["Content-Range"].split("-")[1]
            if int(last.split("/")[0]) == self.SIZE - 1:
                return FakeResponse(201)
            return FakeResponse(206)

        return chunk

    def _init(self, publish_id="p1"):
        return ok({"publish_id": publish_id, "upload_url": UPLOAD_URL})

    def test_approve_uploads_the_clip_to_the_drafts_in_chunks(self):
        post = self._approve()
        fake = self.patch_http(
            tiktok,
            [
                ("POST", "/inbox/video/init/", self._init()),
                ("PUT", "upload_id=u1", self._chunks()),
            ],
        )
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "p1")
        init = fake.calls[0][2]["json"]["source_info"]
        self.assertEqual(init["source"], "FILE_UPLOAD")
        self.assertEqual(init["video_size"], self.SIZE)
        self.assertEqual(init["chunk_size"], tiktok.CHUNK_BYTES)
        self.assertEqual(init["total_chunk_count"], 4)
        ranges = [
            c[2]["headers"]["Content-Range"]
            for c in fake.calls
            if c[0] == "PUT"
        ]
        self.assertEqual(len(ranges), 4)
        self.assertEqual(
            ranges[0], f"bytes 0-{tiktok.CHUNK_BYTES - 1}/{self.SIZE}"
        )
        # The last chunk takes the remainder.
        self.assertEqual(
            ranges[-1],
            f"bytes {tiktok.CHUNK_BYTES * 3}-{self.SIZE - 1}/{self.SIZE}",
        )
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.PROCESSING)
        self.assertEqual(post.caption, "Go #EVE")
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.PUBLISHING)

    def test_a_small_clip_goes_whole(self):
        self.assertEqual(tiktok.chunk_plan(4_194_304), (4_194_304, 1))
        self.assertEqual(
            tiktok.chunk_plan(tiktok.WHOLE_FILE_MAX),
            (tiktok.WHOLE_FILE_MAX, 1),
        )
        size, count = tiktok.chunk_plan(500 * 1024**2)
        self.assertEqual(size, tiktok.CHUNK_BYTES)
        last = 500 * 1024**2 - size * (count - 1)
        self.assertLess(last, 128_000_000)

    def test_a_retry_resumes_the_same_upload_from_the_next_chunk(self):
        post = self._approve()
        fake = self.patch_http(
            tiktok,
            [
                ("POST", "/inbox/video/init/", self._init()),
                ("PUT", "upload_id=u1", self._chunks(fail_at=3, status=500)),
                (
                    "POST",
                    "/status/fetch/",
                    ok(
                        {
                            "status": "PROCESSING_UPLOAD",
                            "uploaded_bytes": tiktok.CHUNK_BYTES * 2,
                        }
                    ),
                ),
            ],
        )
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "error")
        post.refresh_from_db()
        self.assertEqual(post.bytes_sent, tiktok.CHUNK_BYTES * 2)
        self.assertEqual(post.status, TikTokStatus.UPLOADING)
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "p1")
        self.assertEqual(fake.count("POST", "/inbox/video/init/"), 1)
        self.assertEqual(fake.count("PUT", "upload_id=u1"), 5)

    def test_a_retry_never_sends_a_clip_tiktok_already_has(self):
        """A worker killed after the last chunk, before it saved, must not
        make a second draft."""
        post = self._approve()
        TikTokPost.objects.filter(pk=post.pk).update(
            publish_id="p1",
            upload_url=UPLOAD_URL,
            upload_started_at=timezone.now(),
            chunk_size=tiktok.CHUNK_BYTES,
            bytes_sent=tiktok.CHUNK_BYTES * 3,
        )
        fake = self.patch_http(
            tiktok,
            [("POST", "/status/fetch/", ok({"status": "SEND_TO_USER_INBOX"}))],
        )
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "p1")
        self.assertEqual(fake.count("POST", "/inbox/video/init/"), 0)
        self.assertEqual(fake.count("PUT", "upload_id"), 0)
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.PROCESSING)

    def test_an_expired_upload_address_starts_a_new_upload(self):
        post = self._approve()
        fake = self.patch_http(
            tiktok,
            [
                ("POST", "/inbox/video/init/", self._init()),
                ("PUT", "upload_id=u1", self._chunks(fail_at=2, status=403)),
                (
                    "POST",
                    "/status/fetch/",
                    refused(400, "invalid_publish_id"),
                ),
            ],
        )
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "error")
        post.refresh_from_db()
        self.assertEqual(post.upload_url, "")
        self.assertEqual(post.bytes_sent, 0)
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "p1")
        self.assertEqual(fake.count("POST", "/inbox/video/init/"), 2)

    def test_five_unposted_drafts_wait_instead_of_failing(self):
        post = self._approve()
        self.patch_http(
            tiktok,
            [
                (
                    "POST",
                    "/inbox/video/init/",
                    refused(403, "spam_risk_too_many_pending_share"),
                )
            ],
        )
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "error")
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.UPLOADING)
        self.assertIn("5 unposted drafts", post.last_error)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.PUBLISHING)

    def test_a_retry_resumes_from_what_tiktok_holds(self):
        """A worker killed after TikTok took a chunk, before it saved,
        resumes after that chunk instead of sending it again."""
        post = self._approve()
        TikTokPost.objects.filter(pk=post.pk).update(
            publish_id="p1",
            upload_url=UPLOAD_URL,
            upload_started_at=timezone.now(),
            chunk_size=tiktok.CHUNK_BYTES,
            bytes_sent=tiktok.CHUNK_BYTES,
        )
        fake = self.patch_http(
            tiktok,
            [
                (
                    "POST",
                    "/status/fetch/",
                    ok(
                        {
                            "status": "PROCESSING_UPLOAD",
                            "uploaded_bytes": tiktok.CHUNK_BYTES * 2,
                        }
                    ),
                ),
                ("PUT", "upload_id=u1", self._chunks()),
            ],
        )
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "p1")
        first = next(c for c in fake.calls if c[0] == "PUT")
        self.assertTrue(
            first[2]["headers"]["Content-Range"].startswith(
                f"bytes {tiktok.CHUNK_BYTES * 2}-"
            )
        )
        self.assertEqual(fake.count("POST", "/inbox/video/init/"), 0)

    def test_an_upload_tiktok_failed_is_never_continued(self):
        post = self._approve()
        TikTokPost.objects.filter(pk=post.pk).update(
            publish_id="p0",
            upload_url=UPLOAD_URL,
            upload_started_at=timezone.now(),
            chunk_size=tiktok.CHUNK_BYTES,
            bytes_sent=tiktok.CHUNK_BYTES,
        )
        fake = self.patch_http(
            tiktok,
            [
                (
                    "POST",
                    "/status/fetch/",
                    ok({"status": "FAILED", "fail_reason": "internal"}),
                ),
                ("POST", "/inbox/video/init/", self._init()),
                ("PUT", "upload_id=u1", self._chunks()),
            ],
        )
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "p1")
        self.assertEqual(fake.count("POST", "/inbox/video/init/"), 1)
        self.assertEqual(fake.count("PUT", "upload_id=u1"), 4)

    def test_the_reconciler_waits_an_hour_at_the_draft_cap(self):
        post = self._approve()
        TikTokPost.objects.filter(pk=post.pk).update(
            last_error=f"TikTok refused ({tiktok.DRAFT_CAP_MESSAGE})",
            updated_at=timezone.now() - timedelta(minutes=30),
        )
        with mock.patch.object(tasks.upload_tiktok, "delay") as delay:
            tasks.reconcile_publishing()
        delay.assert_not_called()
        TikTokPost.objects.filter(pk=post.pk).update(
            updated_at=timezone.now() - timedelta(minutes=61)
        )
        with mock.patch.object(tasks.upload_tiktok, "delay") as delay:
            tasks.reconcile_publishing()
        delay.assert_called_once_with(self.submission.pk)

    def test_the_draft_cap_never_uses_up_the_attempts(self):
        post = self._approve()
        self.patch_http(
            tiktok,
            [
                (
                    "POST",
                    "/inbox/video/init/",
                    refused(403, "spam_risk_too_many_pending_share"),
                )
            ],
        )
        for _ in range(tasks.MAX_TIKTOK_ATTEMPTS + 1):
            tasks.upload_tiktok(self.submission.pk)
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.UPLOADING)
        self.assertEqual(post.attempts, 0)

    def test_a_banned_account_fails_at_once(self):
        post = self._approve()
        self.patch_http(
            tiktok,
            [
                (
                    "POST",
                    "/inbox/video/init/",
                    refused(403, "spam_risk_user_banned_from_posting"),
                )
            ],
        )
        with mock.patch("publishing.service.notify_users"):
            tasks.upload_tiktok(self.submission.pk)
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.FAILED)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.FAILED)

    def test_the_reconciler_resumes_a_stalled_upload(self):
        post = self._approve()
        TikTokPost.objects.filter(pk=post.pk).update(
            updated_at=timezone.now() - timedelta(minutes=10)
        )
        with mock.patch.object(tasks.upload_tiktok, "delay") as delay:
            tasks.reconcile_publishing()
        delay.assert_called_once_with(self.submission.pk)

    def _processing(self):
        post = self._approve()
        TikTokPost.objects.filter(pk=post.pk).update(
            status=TikTokStatus.PROCESSING, publish_id="p1"
        )
        return post

    def test_in_the_drafts_deletes_the_file_and_tells_superusers(self):
        post = self._processing()
        self.patch_http(
            tiktok,
            [("POST", "/status/fetch/", ok({"status": "SEND_TO_USER_INBOX"}))],
        )
        with mock.patch("publishing.service.notify_users") as notify:
            self.assertEqual(tasks.check_tiktok_status(), 1)
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.IN_DRAFTS)
        self.assertIsNotNone(post.in_drafts_at)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.DRAFTED)
        self.assertEqual(self.bucket.objects, {})
        self.assertIn("TikTok drafts", notify.call_args.args[2]["title"])

    def test_tiktok_failing_the_clip_fails_it_with_the_reason(self):
        post = self._processing()
        self.patch_http(
            tiktok,
            [
                (
                    "POST",
                    "/status/fetch/",
                    ok(
                        {
                            "status": "FAILED",
                            "fail_reason": "frame_rate_check_failed",
                        }
                    ),
                )
            ],
        )
        with mock.patch("publishing.service.notify_users"):
            tasks.check_tiktok_status()
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.FAILED)
        self.assertIn("frame_rate_check_failed", post.last_error)

    def test_a_status_check_that_keeps_failing_fails_after_a_day(self):
        post = self._processing()
        self.patch_http(
            tiktok,
            [("POST", "/status/fetch/", refused(400, "invalid_publish_id"))],
        )
        tasks.check_tiktok_status()
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.PROCESSING)
        TikTokPost.objects.filter(pk=post.pk).update(
            uploaded_at=timezone.now() - timedelta(hours=25)
        )
        with mock.patch("publishing.service.notify_users"):
            tasks.check_tiktok_status()
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.FAILED)

    def test_a_retry_keeps_the_publish_id(self):
        post = self._processing()
        TikTokPost.objects.filter(pk=post.pk).update(
            status=TikTokStatus.FAILED, attempts=20
        )
        Submission.objects.filter(pk=self.submission.pk).update(
            status=SubmissionStatus.FAILED
        )
        with self.captureOnCommitCallbacks(execute=False):
            service.retry_publishing(self.submission.pk)
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.UPLOADING)
        # Kept, so the retry asks TikTok about it before uploading again.
        self.assertEqual(post.publish_id, "p1")
        self.assertEqual(post.attempts, 0)


class TikTokPostedTests(PublishingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.link(Platform.TIKTOK)
        self.submission = Submission.objects.create(
            kind=SubmissionKind.CLIP,
            submitter=self.submitter,
            caption="Rifter knife fight",
            credit_name="Pilot One",
            status=SubmissionStatus.DRAFTED,
        )
        self.post = TikTokPost.objects.create(
            submission=self.submission,
            caption="Go",
            status=TikTokStatus.IN_DRAFTS,
            in_drafts_at=timezone.now(),
        )

    def _posted(self, user, url):
        return self.client.post(
            f"{API}/submissions/{self.submission.pk}/posted",
            {"url": url},
            content_type="application/json",
            **auth_headers(user),
        )

    def test_mark_as_posted_tells_the_member_and_announces_it(self):
        PublishingSettings.objects.update_or_create(
            pk=1, defaults={"tiktok_discord_channel_id": "555"}
        )
        url = "https://www.tiktok.com/@minmatarfleet/video/7300000000000000000"
        with mock.patch(
            "publishing.service.notify_user"
        ) as notify, mock.patch(
            "discord.outbox.queue_channel_message"
        ) as announce:
            response = self._posted(self.superuser, url)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "published")
        self.post.refresh_from_db()
        self.assertEqual(self.post.status, TikTokStatus.POSTED)
        self.assertEqual(self.post.posted_url, url)
        self.assertEqual(self.post.posted_by, self.superuser)
        self.assertIn(url, notify.call_args.args[2]["message"])
        self.assertEqual(announce.call_args.args[0], "555")
        payload = announce.call_args.kwargs["payload"]
        self.assertIn("Pilot One", payload["content"])
        # The approved caption is announced, and nothing in it pings.
        self.assertIn("**Go**", payload["content"])
        self.assertNotIn("knife fight", payload["content"])
        self.assertEqual({"parse": []}, payload["allowed_mentions"])

    def test_the_link_is_stored_without_its_tracking_query(self):
        url = "https://www.tiktok.com/@minmatarfleet/video/73?is_from_webapp=1&sender_device=pc"
        with mock.patch("publishing.service.notify_user"):
            self.assertEqual(
                self._posted(self.superuser, url).status_code, 200
            )
        self.post.refresh_from_db()
        self.assertEqual(
            self.post.posted_url,
            "https://www.tiktok.com/@minmatarfleet/video/73",
        )

    def test_the_link_must_be_a_tiktok_post(self):
        for url in (
            "https://evil.example/@x/video/1",
            "http://www.tiktok.com/@x/video/1",
            "https://www.tiktok.com/",
            "javascript:alert(1)",
        ):
            response = self._posted(self.superuser, url)
            self.assertEqual(response.status_code, 400, url)
        self.assertEqual(
            self._posted(
                self.superuser, "https://vm.tiktok.com/ZM123/"
            ).status_code,
            200,
        )

    def test_only_superusers_mark_posts(self):
        response = self._posted(
            self.submitter, "https://www.tiktok.com/@x/video/1"
        )
        self.assertEqual(response.status_code, 403)

    def test_a_clip_not_in_the_drafts_cant_be_marked(self):
        Submission.objects.filter(pk=self.submission.pk).update(
            status=SubmissionStatus.PUBLISHING
        )
        response = self._posted(
            self.superuser, "https://www.tiktok.com/@x/video/1"
        )
        self.assertEqual(response.status_code, 409)

    def test_not_posting_it_discards_the_draft(self):
        with mock.patch("publishing.service.notify_user") as notify:
            with self.captureOnCommitCallbacks(execute=True):
                service.request_discard(
                    self.submission.pk, self.superuser, "Too short"
                )
        self.post.refresh_from_db()
        self.assertEqual(self.post.status, TikTokStatus.DISCARDED)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.DISCARDED)
        self.assertEqual(
            notify.call_args.args[2]["title"], "Your clip wasn't posted"
        )

    def test_a_draft_left_14_days_is_flagged_once(self):
        TikTokPost.objects.filter(pk=self.post.pk).update(
            in_drafts_at=timezone.now() - timedelta(days=15)
        )
        with mock.patch("publishing.service.notify_users") as notify:
            self.assertEqual(tasks.flag_stale_tiktok_drafts(), 1)
            self.assertEqual(tasks.flag_stale_tiktok_drafts(), 0)
        self.assertEqual(notify.call_count, 1)

    def test_a_draft_13_days_old_is_not_flagged(self):
        TikTokPost.objects.filter(pk=self.post.pk).update(
            in_drafts_at=timezone.now() - timedelta(days=13)
        )
        self.assertEqual(tasks.flag_stale_tiktok_drafts(), 0)

    def test_drafted_clips_show_on_approvals_with_their_caption(self):
        response = self.client.get(
            f"{API}/approvals", **auth_headers(self.superuser)
        )
        item = next(
            i for i in response.json() if i["id"] == self.submission.pk
        )
        self.assertEqual(item["status"], "drafted")
        self.assertEqual(item["post_caption"], "Go")
        self.assertIsNotNone(item["in_drafts_at"])


class TikTokSetupTests(PublishingTestMixin, TestCase):
    def test_status_says_whether_clips_are_open(self):
        response = self.client.get(
            f"{API}/status", **auth_headers(self.submitter)
        )
        self.assertEqual(
            response.json()["clip_closed"], "TikTok isn't linked yet."
        )

    def test_setup_has_a_tiktok_step_that_isnt_required(self):
        response = self.client.get(
            f"{API}/setup", **auth_headers(self.superuser)
        )
        body = response.json()
        step = next(s for s in body["steps"] if s["key"] == "tiktok")
        self.assertFalse(step["done"])
        self.assertTrue(any("TIKTOK_CLIENT_KEY" in c for c in step["checks"]))
        self.assertEqual(
            body["tiktok_redirect_url"],
            "https://api.minmatar.org/api/publishing/tiktok/callback",
        )

    def test_connect_goes_to_tiktok(self):
        token = auth_headers(self.superuser)["HTTP_AUTHORIZATION"][7:]
        response = self.client.get(f"{API}/connect/tiktok", {"token": token})
        self.assertEqual(response.status_code, 302)
        self.assertIn("www.tiktok.com/v2/auth/authorize", response["Location"])

    def test_connect_without_the_app_keys_is_refused(self):
        token = auth_headers(self.superuser)["HTTP_AUTHORIZATION"][7:]
        with self.settings(TIKTOK_CLIENT_KEY=""):
            response = self.client.get(
                f"{API}/connect/tiktok", {"token": token}
            )
        self.assertEqual(response.status_code, 400)

    def test_the_callback_links_the_account(self):
        token = auth_headers(self.superuser)["HTTP_AUTHORIZATION"][7:]
        self.client.get(f"{API}/connect/tiktok", {"token": token})
        state = self.client.session["publishing_oauth_state"]
        self.patch_http(
            tiktok,
            [
                (
                    "POST",
                    "/oauth/token/",
                    FakeResponse(
                        200,
                        {
                            "access_token": "a",
                            "refresh_token": "r",
                            "expires_in": 86400,
                            "refresh_expires_in": 31536000,
                            "open_id": "open-1",
                            "scope": "user.info.basic,video.upload",
                        },
                    ),
                ),
                (
                    "GET",
                    "/user/info/",
                    ok({"user": {"open_id": "open-1", "display_name": "mf"}}),
                ),
            ],
        )
        response = self.client.get(
            f"{API}/tiktok/callback", {"code": "c", "state": state}
        )
        self.assertIn("connected=tiktok", response["Location"])
        self.assertTrue(
            PublishingCredential.objects.filter(platform="tiktok").exists()
        )

    def test_the_tiktok_channel_is_saved(self):
        response = self.client.put(
            f"{API}/setup/discord",
            {"tiktok_channel_id": "777"},
            content_type="application/json",
            **auth_headers(self.superuser),
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["tiktok_discord_channel_id"], "777")


CREATOR = {
    "creator_username": "minmatarfleet",
    "creator_nickname": "Minmatar Fleet",
    "privacy_level_options": [
        "PUBLIC_TO_EVERYONE",
        "MUTUAL_FOLLOW_FRIENDS",
        "SELF_ONLY",
    ],
    "comment_disabled": False,
    "duet_disabled": True,
    "stitch_disabled": False,
    "max_video_post_duration_sec": 600,
}


class TikTokDirectPostTests(PublishingTestMixin, TestCase):
    """Direct Post: on behind a setting, with the drafts as the fallback."""

    SIZE = 4_000_000

    def setUp(self):
        super().setUp()
        credential = self.link(
            Platform.TIKTOK,
            account_id="open-1",
            expires_at=timezone.now() + timedelta(hours=1),
        )
        credential.scopes = list(tiktok.SCOPES)
        credential.save(update_fields=["scopes"])
        PublishingSettings.objects.update_or_create(
            pk=1, defaults={"tiktok_direct_post": True}
        )
        self.submission = Submission.objects.create(
            kind=SubmissionKind.CLIP,
            submitter=self.submitter,
            caption="Rifter knife fight",
            credit_name="Pilot One",
            object_key="incoming/1/c.mp4",
            content_type="video/mp4",
            size_bytes=self.SIZE,
            probe={"format": {"duration": "30.0"}, "streams": []},
            ai_generated=True,
            status=SubmissionStatus.WAITING,
        )
        self.bucket.objects["incoming/1/c.mp4"] = b"c" * self.SIZE

    def _approve(self, privacy="SELF_ONLY", **choices):
        with self.captureOnCommitCallbacks(execute=False):
            service.approve(
                self.submission.pk,
                self.superuser,
                {"caption": "Go #EVE", "tiktok_privacy": privacy, **choices},
            )
        return TikTokPost.objects.get(submission=self.submission)

    def _routes(self, creator=None, direct_init=None):
        init = ok({"publish_id": "p1", "upload_url": UPLOAD_URL})
        return [
            ("POST", "/creator_info/query/", ok(creator or CREATOR)),
            ("POST", "/inbox/video/init/", init),
            ("POST", "/post/publish/video/init/", direct_init or init),
            ("PUT", "upload_id=u1", FakeResponse(201)),
        ]

    def _direct_init(self, fake):
        return next(
            c[2]["json"] for c in fake.calls if "/publish/video/init/" in c[1]
        )

    def test_a_clip_is_posted_directly_with_the_approvers_choices(self):
        post = self._approve(
            tiktok_comment=True, tiktok_duet=True, tiktok_brand_organic=True
        )
        fake = self.patch_http(tiktok, self._routes())
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "p1")
        sent = self._direct_init(fake)
        info = sent["post_info"]
        self.assertEqual(info["title"], "Go #EVE")
        self.assertEqual(info["privacy_level"], "SELF_ONLY")
        self.assertTrue(info["is_aigc"])
        self.assertFalse(info["disable_comment"])  # allowed
        self.assertTrue(info["disable_duet"])  # the account turned it off
        self.assertTrue(info["disable_stitch"])  # not allowed: off
        self.assertTrue(info["brand_organic_toggle"])
        self.assertFalse(info["brand_content_toggle"])
        self.assertEqual(sent["source_info"]["video_size"], self.SIZE)
        self.assertEqual(fake.count("POST", "/inbox/video/init/"), 0)
        post.refresh_from_db()
        self.assertTrue(post.direct)
        self.assertTrue(post.ai_label)
        self.assertEqual(post.privacy_level, "SELF_ONLY")
        self.assertEqual(post.account_username, "minmatarfleet")
        self.assertEqual(post.status, TikTokStatus.PROCESSING)

    def test_a_clip_not_made_with_ai_has_no_label(self):
        Submission.objects.filter(pk=self.submission.pk).update(
            ai_generated=False
        )
        self._approve()
        fake = self.patch_http(tiktok, self._routes())
        tasks.upload_tiktok(self.submission.pk)
        self.assertFalse(self._direct_init(fake)["post_info"]["is_aigc"])

    def test_with_the_setting_off_clips_go_to_the_drafts(self):
        PublishingSettings.objects.filter(pk=1).update(
            tiktok_direct_post=False
        )
        post = self._approve(privacy="")
        fake = self.patch_http(tiktok, self._routes())
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "p1")
        self.assertEqual(fake.count("POST", "/inbox/video/init/"), 1)
        self.assertEqual(fake.count("POST", "/creator_info/"), 0)
        post.refresh_from_db()
        self.assertFalse(post.direct)
        self.assertEqual(post.drafts_reason, "")

    def test_without_video_publish_clips_go_to_the_drafts(self):
        PublishingCredential.objects.filter(platform=Platform.TIKTOK).update(
            scopes=["user.info.basic", "video.upload"]
        )
        post = self._approve(privacy="")
        fake = self.patch_http(tiktok, self._routes())
        tasks.upload_tiktok(self.submission.pk)
        self.assertEqual(fake.count("POST", "/inbox/video/init/"), 1)
        post.refresh_from_db()
        self.assertFalse(post.direct)
        self.assertIn("connect again", post.drafts_reason)

    def test_a_privacy_tiktok_doesnt_offer_goes_to_the_drafts(self):
        post = self._approve(privacy=TikTokPrivacy.FOLLOWERS)
        fake = self.patch_http(tiktok, self._routes())
        tasks.upload_tiktok(self.submission.pk)
        self.assertEqual(fake.count("POST", "/post/publish/video/init/"), 0)
        post.refresh_from_db()
        self.assertFalse(post.direct)
        self.assertIn("FOLLOWER_OF_CREATOR", post.drafts_reason)

    def test_a_clip_longer_than_tiktok_allows_goes_to_the_drafts(self):
        post = self._approve()
        fake = self.patch_http(
            tiktok,
            self._routes(
                creator={**CREATOR, "max_video_post_duration_sec": 15}
            ),
        )
        tasks.upload_tiktok(self.submission.pk)
        self.assertEqual(fake.count("POST", "/inbox/video/init/"), 1)
        post.refresh_from_db()
        self.assertIn("at most 15 s", post.drafts_reason)

    def test_an_unaudited_app_refused_for_a_public_account_uses_the_drafts(
        self,
    ):
        post = self._approve()
        fake = self.patch_http(
            tiktok,
            self._routes(
                direct_init=refused(
                    403, "unaudited_client_can_only_post_to_private_accounts"
                )
            ),
        )
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "p1")
        self.assertEqual(fake.count("POST", "/inbox/video/init/"), 1)
        post.refresh_from_db()
        self.assertFalse(post.direct)
        self.assertFalse(post.ai_label)
        self.assertIn("unaudited_client", post.drafts_reason)

    def test_the_daily_post_cap_waits_without_using_an_attempt(self):
        post = self._approve()
        self.patch_http(
            tiktok,
            self._routes(direct_init=refused(403, "spam_risk_too_many_posts")),
        )
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "error")
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.UPLOADING)
        self.assertEqual(post.attempts, 0)

    def _processing(self, privacy="SELF_ONLY"):
        post = self._approve(privacy=privacy)
        TikTokPost.objects.filter(pk=post.pk).update(
            status=TikTokStatus.PROCESSING,
            publish_id="p1",
            direct=True,
            privacy_level=privacy,
            account_username="minmatarfleet",
            uploaded_at=timezone.now(),
        )
        return post

    def test_a_public_post_goes_live_with_its_link(self):
        PublishingSettings.objects.filter(pk=1).update(
            tiktok_discord_channel_id="555"
        )
        post = self._processing(privacy="PUBLIC_TO_EVERYONE")
        self.patch_http(
            tiktok,
            [
                (
                    "POST",
                    "/status/fetch/",
                    ok(
                        {
                            "status": "PUBLISH_COMPLETE",
                            "publicaly_available_post_id": [7300000000001],
                        }
                    ),
                )
            ],
        )
        with mock.patch(
            "publishing.service.notify_user"
        ) as notify, mock.patch(
            "discord.outbox.queue_channel_message"
        ) as announce:
            self.assertEqual(tasks.check_tiktok_status(), 1)
        url = "https://www.tiktok.com/@minmatarfleet/video/7300000000001"
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.POSTED)
        self.assertEqual(post.posted_url, url)
        self.assertIsNone(post.posted_by)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.PUBLISHED)
        self.assertIn(url, notify.call_args.args[2]["message"])
        self.assertEqual(announce.call_args.args[0], "555")
        self.assertEqual(self.bucket.objects, {})

    def test_a_public_post_without_its_id_yet_keeps_waiting(self):
        post = self._processing(privacy="PUBLIC_TO_EVERYONE")
        self.patch_http(
            tiktok,
            [("POST", "/status/fetch/", ok({"status": "PUBLISH_COMPLETE"}))],
        )
        self.assertEqual(tasks.check_tiktok_status(), 0)
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.PROCESSING)

    def test_a_private_post_waits_for_a_person_to_make_it_public(self):
        post = self._processing()
        self.patch_http(
            tiktok,
            [("POST", "/status/fetch/", ok({"status": "PUBLISH_COMPLETE"}))],
        )
        with mock.patch("publishing.service.notify_users") as notify:
            self.assertEqual(tasks.check_tiktok_status(), 1)
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.AWAITING_LINK)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.DRAFTED)
        self.assertIn("private", notify.call_args.args[2]["title"])
        # Pasting the link once it's public finishes it as before.
        with mock.patch("publishing.service.notify_user"):
            service.mark_tiktok_posted(
                self.submission.pk,
                self.superuser,
                "https://www.tiktok.com/@minmatarfleet/video/1",
            )
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.POSTED)

    def test_a_public_post_with_no_link_after_a_day_asks_for_it(self):
        post = self._processing(privacy="PUBLIC_TO_EVERYONE")
        TikTokPost.objects.filter(pk=post.pk).update(
            uploaded_at=timezone.now() - timedelta(hours=25)
        )
        self.patch_http(
            tiktok,
            [("POST", "/status/fetch/", ok({"status": "PUBLISH_COMPLETE"}))],
        )
        with mock.patch("publishing.service.notify_users") as notify:
            self.assertEqual(tasks.check_tiktok_status(), 1)
        post.refresh_from_db()
        self.assertEqual(post.status, TikTokStatus.AWAITING_LINK)
        self.assertIn("without its link", notify.call_args.args[2]["title"])

    def test_a_creator_info_refusal_uses_the_drafts(self):
        post = self._approve()
        routes = self._routes()
        routes[0] = (
            "POST",
            "/creator_info/query/",
            refused(401, "scope_not_authorized"),
        )
        fake = self.patch_http(tiktok, routes)
        self.assertEqual(tasks.upload_tiktok(self.submission.pk), "p1")
        self.assertEqual(fake.count("POST", "/inbox/video/init/"), 1)
        post.refresh_from_db()
        self.assertFalse(post.direct)
        self.assertIn("scope_not_authorized", post.drafts_reason)

    def test_a_private_post_left_14_days_is_flagged(self):
        post = self._processing()
        Submission.objects.filter(pk=self.submission.pk).update(
            status=SubmissionStatus.DRAFTED
        )
        TikTokPost.objects.filter(pk=post.pk).update(
            status=TikTokStatus.AWAITING_LINK,
            in_drafts_at=timezone.now() - timedelta(days=15),
        )
        with mock.patch("publishing.service.notify_users"):
            self.assertEqual(tasks.flag_stale_tiktok_drafts(), 1)

    def test_setup_warns_about_a_sandbox_key(self):
        with self.settings(TIKTOK_CLIENT_KEY="sbawexample"):
            response = self.client.get(
                f"{API}/setup", **auth_headers(self.superuser)
            )
        step = next(
            s for s in response.json()["steps"] if s["key"] == "tiktok"
        )
        self.assertTrue(any("sandbox key" in c for c in step["checks"]))

    def test_approving_needs_a_privacy_choice(self):
        for privacy in ("", "EVERYONE_PLEASE"):
            with self.assertRaises(service.SubmissionError) as caught:
                self._approve(privacy=privacy)
            self.assertIn("who can see", caught.exception.message)
        self.assertFalse(TikTokPost.objects.exists())

    def test_branded_content_cant_be_private(self):
        with self.assertRaises(service.SubmissionError):
            self._approve(privacy="SELF_ONLY", tiktok_brand_content=True)
        post = self._approve(
            privacy="PUBLIC_TO_EVERYONE", tiktok_brand_content=True
        )
        self.assertTrue(post.brand_content)

    def test_nothing_is_allowed_unless_the_approver_ticks_it(self):
        post = self._approve()
        self.assertEqual(post.privacy_level, "SELF_ONLY")
        self.assertFalse(post.allow_comment)
        self.assertFalse(post.allow_duet)
        self.assertFalse(post.allow_stitch)
        self.assertFalse(post.brand_organic)

    def test_the_story_form_carries_the_choices(self):
        story = Story.objects.create(
            title="Knife fight", proposed_for=timezone.now()
        )
        Submission.objects.filter(pk=self.submission.pk).update(story=story)
        body = {
            "channels": [
                {
                    "id": self.submission.pk,
                    "include": True,
                    "caption": "Go",
                    "tiktok_privacy": "MUTUAL_FOLLOW_FRIENDS",
                    "tiktok_stitch": True,
                }
            ]
        }
        with mock.patch.object(tasks.upload_tiktok, "apply_async"):
            response = self.client.post(
                f"{API}/stories/{story.pk}/approve",
                body,
                content_type="application/json",
                **auth_headers(self.superuser),
            )
        self.assertEqual(response.status_code, 200, response.content)
        post = TikTokPost.objects.get(submission=self.submission)
        self.assertEqual(post.privacy_level, "MUTUAL_FOLLOW_FRIENDS")
        self.assertTrue(post.allow_stitch)
        self.assertFalse(post.allow_comment)

    def _creator(self, user=None):
        return self.client.get(
            f"{API}/tiktok/creator", **auth_headers(user or self.superuser)
        )

    def test_the_form_reads_the_account_from_tiktok(self):
        self.patch_http(
            tiktok, [("POST", "/creator_info/query/", ok(CREATOR))]
        )
        body = self._creator().json()
        self.assertTrue(body["direct"])
        self.assertEqual(body["nickname"], "Minmatar Fleet")
        self.assertEqual(
            body["privacy_options"], CREATOR["privacy_level_options"]
        )
        self.assertTrue(body["duet_disabled"])
        self.assertEqual(body["max_seconds"], 600)

    def test_the_form_says_when_tiktok_wont_let_the_account_post(self):
        self.patch_http(
            tiktok,
            [
                (
                    "POST",
                    "/creator_info/query/",
                    refused(403, "spam_risk_too_many_posts"),
                )
            ],
        )
        body = self._creator().json()
        self.assertIn("most TikTok allows today", body["problem"])

    def test_the_form_has_no_choices_while_clips_go_to_the_drafts(self):
        PublishingSettings.objects.filter(pk=1).update(
            tiktok_direct_post=False
        )
        self.assertEqual(self._creator().json()["direct"], False)

    def test_only_approvers_read_the_account(self):
        self.assertEqual(self._creator(self.submitter).status_code, 403)
