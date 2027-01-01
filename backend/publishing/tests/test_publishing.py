"""Publishing to YouTube and Instagram: never twice, files deleted only once
the platform confirms, tokens encrypted."""

from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.test import TestCase, override_settings
from django.utils import timezone

from publishing import crypto, instagram, service, tasks, youtube
from publishing.models import (
    InstagramPost,
    InstagramStatus,
    Platform,
    PublishingCredential,
    Submission,
    SubmissionImage,
    SubmissionKind,
    SubmissionStatus,
    YouTubePost,
    YouTubeStatus,
)
from publishing.tests.helpers import FakeResponse, PublishingTestMixin

SESSION = "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=abc"


class CryptoTests(PublishingTestMixin, TestCase):
    def test_tokens_are_stored_encrypted(self):
        credential = self.link(Platform.YOUTUBE)
        raw = PublishingCredential.objects.get(pk=credential.pk)
        self.assertNotIn("access-token", raw.access_token_encrypted)
        self.assertNotIn("refresh-token", raw.refresh_token_encrypted)
        self.assertEqual(
            crypto.decrypt(raw.refresh_token_encrypted), "refresh-token"
        )

    def test_a_rotated_key_still_reads_old_tokens(self):
        credential = self.link(Platform.YOUTUBE)
        new_key = crypto.Fernet.generate_key().decode()
        with override_settings(
            PUBLISHING_ENCRYPTION_KEYS=f"{new_key}," + self.settings_key()
        ):
            self.assertEqual(
                crypto.decrypt(credential.access_token_encrypted),
                "access-token",
            )

    def settings_key(self):
        return settings.PUBLISHING_ENCRYPTION_KEYS

    def test_no_key_means_not_configured(self):
        with override_settings(PUBLISHING_ENCRYPTION_KEYS=""):
            self.assertFalse(crypto.is_configured())
            self.assertIn("not set", crypto.self_test())


class YouTubeTests(PublishingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.link(
            Platform.YOUTUBE, expires_at=timezone.now() + timedelta(hours=1)
        )
        self.submission = Submission.objects.create(
            kind=SubmissionKind.VIDEO,
            submitter=self.submitter,
            title="T",
            object_key="incoming/1/v.mp4",
            content_type="video/mp4",
            size_bytes=youtube.CHUNK_BYTES + 10,
            frame_sheet_key="derived/1/s.jpg",
            status=SubmissionStatus.WAITING,
        )
        self.bucket.objects["incoming/1/v.mp4"] = b"v" * (
            youtube.CHUNK_BYTES + 10
        )
        self.bucket.objects["derived/1/s.jpg"] = b"s"

    def _approve(self):
        service.approve(self.submission.pk, self.superuser, {"title": "Title"})
        return YouTubePost.objects.get(submission=self.submission)

    def test_upload_goes_up_private_and_resumes_the_saved_session(self):
        total = youtube.CHUNK_BYTES + 10
        state = {"held": 0}

        def query(method, url, kwargs):
            held = state["held"]
            headers = {"Range": f"bytes=0-{held - 1}"} if held else {}
            return FakeResponse(308, headers=headers)

        def chunk(method, url, kwargs):
            if kwargs["headers"]["Content-Range"].startswith("bytes */"):
                return query(method, url, kwargs)
            state["held"] += len(kwargs["data"])
            if state["held"] >= total:
                return FakeResponse(200, {"id": "vid123"})
            return FakeResponse(
                308, headers={"Range": f"bytes=0-{state['held'] - 1}"}
            )

        fake = self.patch_http(
            youtube,
            [
                (
                    "POST",
                    "upload/youtube",
                    FakeResponse(200, headers={"Location": SESSION}),
                ),
                ("PUT", "upload_id=abc", chunk),
            ],
        )
        post = self._approve()
        # The first run is cut short after one chunk (a deploy, a timeout).
        with mock.patch.object(tasks, "UPLOAD_BUDGET_SECONDS", -1):
            self.assertEqual(
                tasks.upload_youtube(self.submission.pk), "continuing"
            )
        post.refresh_from_db()
        self.assertEqual(post.bytes_sent, youtube.CHUNK_BYTES)
        # The retry continues the same session: no second upload starts.
        self.assertEqual(tasks.upload_youtube(self.submission.pk), "vid123")
        self.assertEqual(fake.count("POST", "upload/youtube"), 1)
        body = fake.calls[0][2]["json"]
        self.assertEqual(body["status"]["privacyStatus"], "private")
        self.assertFalse(body["status"]["selfDeclaredMadeForKids"])
        self.assertIs(body["status"]["embeddable"], True)
        post.refresh_from_db()
        self.assertEqual(post.status, YouTubeStatus.PROCESSING)
        self.assertEqual(post.bytes_sent, total)

    def test_a_retry_asks_youtube_where_it_is_before_sending(self):
        """A worker killed after a chunk reached YouTube, before it saved
        bytes_sent, must not send that chunk again."""
        post = self._approve()
        post.session_uri = SESSION
        post.save()
        fake = self.patch_http(
            youtube,
            [("PUT", "upload_id=abc", FakeResponse(201, {"id": "vid9"}))],
        )
        self.assertEqual(tasks.upload_youtube(self.submission.pk), "vid9")
        self.assertEqual(fake.count("PUT", "upload_id"), 1)
        self.assertEqual(
            fake.calls[0][2]["headers"]["Content-Range"],
            f"bytes */{post.total_bytes}",
        )

    def _private(self):
        post = self._approve()
        post.video_id = "vid1"
        post.status = YouTubeStatus.PRIVATE
        post.save()
        Submission.objects.filter(pk=self.submission.pk).update(
            status=SubmissionStatus.PRIVATE
        )
        return post

    def test_make_public_deletes_the_file_only_after_youtube_confirms(self):
        self._private()
        self.patch_http(
            youtube,
            [
                (
                    "PUT",
                    "/videos",
                    FakeResponse(500, {"error": {"message": "backend"}}),
                )
            ],
        )
        with mock.patch("publishing.service.notify_users"):
            service.request_make_public(self.submission.pk, self.superuser)
            tasks.make_youtube_public(self.submission.pk)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.PRIVATE)
        self.assertIn("incoming/1/v.mp4", self.bucket.objects)

        self.patch_http(
            youtube, [("PUT", "/videos", FakeResponse(200, {"id": "vid1"}))]
        )
        with mock.patch("publishing.service.notify_user") as notify:
            service.request_make_public(self.submission.pk, self.superuser)
            tasks.make_youtube_public(self.submission.pk)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.PUBLISHED)
        self.assertEqual(self.bucket.objects, {})
        self.assertIn(
            "youtube.com/watch?v=vid1", notify.call_args.args[2]["message"]
        )

    def test_make_public_keeps_the_video_embeddable(self):
        """YouTube turns embedding off when an update leaves it out, so a
        public video stopped playing in Discord."""
        post = self._private()
        YouTubePost.objects.filter(pk=post.pk).update(
            contains_synthetic_media=True
        )
        fake = self.patch_http(
            youtube, [("PUT", "/videos", FakeResponse(200, {"id": "vid1"}))]
        )
        with mock.patch("publishing.service.notify_user"):
            service.request_make_public(self.submission.pk, self.superuser)
            tasks.make_youtube_public(self.submission.pk)
        self.assertEqual(
            fake.calls[0][2]["json"],
            {
                "id": "vid1",
                "status": {
                    "privacyStatus": "public",
                    "embeddable": True,
                    "selfDeclaredMadeForKids": False,
                    "containsSyntheticMedia": True,
                },
            },
        )

    def test_discard_deletes_on_youtube_and_in_the_bucket(self):
        self._private()
        fake = self.patch_http(
            youtube, [("DELETE", "/videos", FakeResponse(204))]
        )
        with mock.patch("publishing.service.notify_user"):
            service.request_discard(
                self.submission.pk, self.superuser, "A claim"
            )
            tasks.discard_youtube(self.submission.pk)
        self.assertEqual(fake.count("DELETE", "/videos"), 1)
        self.assertEqual(self.bucket.objects, {})
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.DISCARDED)

    def test_a_failed_youtube_delete_is_retried_by_the_reconciler(self):
        self._private()
        self.patch_http(
            youtube,
            [("DELETE", "/videos", FakeResponse(500, {"error": {}}))],
        )
        with mock.patch("publishing.service.notify_user") as notify:
            service.request_discard(
                self.submission.pk, self.superuser, "A claim"
            )
            self.assertEqual(
                tasks.discard_youtube(self.submission.pk), "retry"
            )
        notify.assert_not_called()
        YouTubePost.objects.filter(submission=self.submission).update(
            updated_at=timezone.now() - timedelta(minutes=10)
        )
        with mock.patch.object(tasks.discard_youtube, "delay") as again:
            tasks.reconcile_publishing()
        again.assert_called_once_with(self.submission.pk)

    def test_a_lost_make_public_is_queued_again(self):
        self._private()
        with mock.patch("publishing.service.on_commit_enqueue"):
            service.request_make_public(self.submission.pk, self.superuser)
        YouTubePost.objects.filter(submission=self.submission).update(
            updated_at=timezone.now() - timedelta(minutes=10)
        )
        with mock.patch.object(tasks.make_youtube_public, "delay") as again:
            tasks.reconcile_publishing()
        again.assert_called_once_with(self.submission.pk)

    def test_retry_after_youtube_rejected_it_uploads_again(self):
        post = self._private()
        YouTubePost.objects.filter(pk=post.pk).update(
            status=YouTubeStatus.FAILED, session_uri="https://up/old"
        )
        Submission.objects.filter(pk=self.submission.pk).update(
            status=SubmissionStatus.FAILED
        )
        with mock.patch("publishing.service.on_commit_enqueue"):
            service.retry_publishing(self.submission.pk)
        post.refresh_from_db()
        self.assertEqual(post.video_id, "")
        self.assertEqual(post.session_uri, "")
        self.assertEqual(post.status, YouTubeStatus.UPLOADING)

    def test_an_unexpected_upload_error_stops_at_the_attempt_cap(self):
        """An error no branch names (a dropped read, a bad reply) still
        ends in Failed once the attempts run out, instead of retrying
        forever."""
        self.patch_http(
            youtube,
            [
                (
                    "POST",
                    "upload/youtube",
                    FakeResponse(200, headers={"Location": SESSION}),
                ),
            ],
        )
        post = self._approve()
        YouTubePost.objects.filter(pk=post.pk).update(
            attempts=tasks.MAX_UPLOAD_ATTEMPTS
        )
        self.assertEqual(tasks.upload_youtube(self.submission.pk), "error")
        post.refresh_from_db()
        self.assertEqual(post.status, YouTubeStatus.FAILED)

    def test_processing_done_makes_it_private_and_ready(self):
        post = self._approve()
        post.video_id = "vid1"
        post.status = YouTubeStatus.PROCESSING
        post.save()
        self.patch_http(
            youtube,
            [
                (
                    "GET",
                    "/videos",
                    FakeResponse(
                        200,
                        {
                            "items": [
                                {
                                    "status": {"uploadStatus": "processed"},
                                    "processingDetails": {
                                        "processingStatus": "succeeded"
                                    },
                                }
                            ]
                        },
                    ),
                )
            ],
        )
        with mock.patch("publishing.service.notify_users"):
            self.assertEqual(tasks.check_youtube_processing(), 1)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.PRIVATE)

    def test_linking_needs_both_scopes(self):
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
                            "scope": youtube.SCOPES[0],
                        },
                    ),
                )
            ],
        )
        with self.assertRaisesMessage(
            youtube.YouTubeError, "Tick every permission"
        ):
            youtube.link("code", self.superuser)


class InstagramTests(PublishingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.link(
            Platform.INSTAGRAM,
            account_id="1784",
            expires_at=timezone.now() + timedelta(days=50),
        )
        self.submission = Submission.objects.create(
            kind=SubmissionKind.SCREENSHOTS,
            submitter=self.submitter,
            caption="Rifters",
            credit_name="Pilot",
            status=SubmissionStatus.WAITING,
        )
        for n in range(2):
            SubmissionImage.objects.create(
                submission=self.submission,
                position=n,
                original_key=f"incoming/2/{n}.png",
                rendered_key=f"rendered/2/{n}.jpg",
                alt_text=f"Shot {n}",
            )
            self.bucket.objects[f"incoming/2/{n}.png"] = b"o"
            self.bucket.objects[f"rendered/2/{n}.jpg"] = b"r"

    def _routes(self, container_state="FINISHED"):
        counter = {"n": 0}

        def new_container(method, url, kwargs):
            counter["n"] += 1
            return FakeResponse(200, {"id": f"c{counter['n']}"})

        return [
            ("POST", "/1784/media_publish", FakeResponse(200, {"id": "m1"})),
            ("POST", "/1784/media", new_container),
            (
                "GET",
                "graph.facebook.com",
                lambda m, u, k: FakeResponse(
                    200,
                    (
                        {"status_code": container_state}
                        if k["params"]["fields"] == "status_code"
                        else {
                            "permalink": "https://www.instagram.com/p/abc/",
                            "data": [],
                        }
                    ),
                ),
            ),
        ]

    def test_a_carousel_posts_once_and_the_files_go(self):
        fake = self.patch_http(instagram, self._routes())
        service.approve(
            self.submission.pk, self.superuser, {"caption": "Final"}
        )
        with mock.patch("publishing.service.notify_user"):
            self.assertEqual(tasks.post_instagram(self.submission.pk), "m1")
        self.assertEqual(
            fake.count("POST", "/1784/media"), 4
        )  # 2 + carousel + publish
        self.assertEqual(fake.count("POST", "media_publish"), 1)
        carousel = [
            c for c in fake.calls if c[2].get("data", {}).get("media_type")
        ]
        self.assertEqual(carousel[0][2]["data"]["children"], "c1,c2")
        self.assertEqual(carousel[0][2]["data"]["caption"], "Final")
        post = InstagramPost.objects.get(submission=self.submission)
        self.assertEqual(post.permalink, "https://www.instagram.com/p/abc/")
        self.assertEqual(self.bucket.objects, {})

    def test_a_retry_after_publishing_never_posts_twice(self):
        service.approve(
            self.submission.pk, self.superuser, {"caption": "Final"}
        )
        post = InstagramPost.objects.get(submission=self.submission)
        post.container_ids = ["c1", "c2"]
        post.carousel_container_id = "c3"
        post.containers_created_at = timezone.now()
        post.save()
        fake = self.patch_http(
            instagram, self._routes(container_state="PUBLISHED")
        )
        with mock.patch("publishing.service.notify_user"):
            tasks.post_instagram(self.submission.pk)
        self.assertEqual(fake.count("POST", "media_publish"), 0)
        self.assertEqual(fake.count("POST", "/1784/media"), 0)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.PUBLISHED)

    def test_old_containers_already_published_are_not_posted_again(self):
        service.approve(
            self.submission.pk, self.superuser, {"caption": "Final"}
        )
        post = InstagramPost.objects.get(submission=self.submission)
        post.container_ids = ["c1", "c2"]
        post.carousel_container_id = "c3"
        post.containers_created_at = timezone.now() - timedelta(hours=25)
        post.save()
        fake = self.patch_http(
            instagram, self._routes(container_state="PUBLISHED")
        )
        with mock.patch("publishing.service.notify_user"):
            tasks.post_instagram(self.submission.pk)
        self.assertEqual(fake.count("POST", "/1784/media"), 0)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.PUBLISHED)

    def test_expired_containers_are_made_again(self):
        service.approve(
            self.submission.pk, self.superuser, {"caption": "Final"}
        )
        post = InstagramPost.objects.get(submission=self.submission)
        post.container_ids = ["old1", "old2"]
        post.carousel_container_id = "old3"
        post.containers_created_at = timezone.now() - timedelta(hours=25)
        post.save()
        fake = self.patch_http(instagram, self._routes())
        with mock.patch("publishing.service.notify_user"):
            tasks.post_instagram(self.submission.pk)
        post.refresh_from_db()
        self.assertEqual(post.carousel_container_id, "c3")
        self.assertEqual(fake.count("POST", "media_publish"), 1)

    def test_an_expired_sign_in_fails_without_posting(self):
        PublishingCredential.objects.filter(
            platform=Platform.INSTAGRAM
        ).update(token_expires_at=timezone.now() - timedelta(days=1))
        service.approve(
            self.submission.pk, self.superuser, {"caption": "Final"}
        )
        fake = self.patch_http(instagram, self._routes())
        with mock.patch("publishing.service.notify_users"):
            self.assertEqual(tasks.post_instagram(self.submission.pk), "error")
        self.assertEqual(fake.calls, [])
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.FAILED)

    def test_an_unexpected_posting_error_stops_at_the_attempt_cap(self):
        self.patch_http(instagram, self._routes())
        service.approve(self.submission.pk, self.superuser, {"caption": "x"})
        InstagramPost.objects.filter(submission=self.submission).update(
            attempts=tasks.MAX_INSTAGRAM_ATTEMPTS
        )
        self.assertEqual(tasks.post_instagram(self.submission.pk), "error")
        post = InstagramPost.objects.get(submission=self.submission)
        self.assertEqual(post.status, InstagramStatus.FAILED)

    def test_retry_after_the_attempt_cap_posts_again(self):
        self.patch_http(instagram, self._routes())
        service.approve(self.submission.pk, self.superuser, {"caption": "x"})
        InstagramPost.objects.filter(submission=self.submission).update(
            attempts=tasks.MAX_INSTAGRAM_ATTEMPTS
        )
        tasks.post_instagram(self.submission.pk)
        service.retry_publishing(self.submission.pk)
        tasks.post_instagram(self.submission.pk)
        post = InstagramPost.objects.get(submission=self.submission)
        self.assertEqual(post.status, InstagramStatus.PUBLISHED)

    def test_too_many_hashtags_are_refused(self):
        with self.assertRaisesMessage(service.SubmissionError, "30 hashtags"):
            service.approve(
                self.submission.pk, self.superuser, {"caption": "#a " * 31}
            )


class InstagramUnifiedLoginTests(PublishingTestMixin, TestCase):
    """New Meta apps sign in with Unified login (Facebook Login for Business
    with a configuration) on graph.facebook.com."""

    def _sign_in(self, accounts, expires_in=0):
        return self.patch_http(
            instagram,
            [
                (
                    "GET",
                    "/oauth/access_token",
                    FakeResponse(
                        200,
                        {"access_token": "suat", "expires_in": expires_in},
                    ),
                ),
                (
                    "GET",
                    "/me/assigned_instagram_accounts",
                    FakeResponse(200, {"data": accounts}),
                ),
            ],
        )

    def test_the_sign_in_link_sends_the_configuration_and_no_scopes(self):
        url = instagram.authorize_url("st")
        self.assertTrue(url.startswith("https://www.facebook.com/v"))
        self.assertIn("/dialog/oauth?", url)
        self.assertIn("client_id=ig-app", url)
        self.assertIn("config_id=ig-config", url)
        self.assertIn("state=st", url)
        self.assertNotIn("scope=", url)
        self.assertNotIn("instagram.com", url)

    @override_settings(INSTAGRAM_CONFIG_ID="")
    def test_without_a_configuration_id_instagram_is_not_set_up(self):
        self.assertFalse(instagram.configured())

    def test_linking_stores_the_one_account_and_a_token_that_never_ends(self):
        fake = self._sign_in([{"id": "1784", "username": "minmatarfleet"}])
        instagram.link("code", self.superuser)
        credential = PublishingCredential.objects.get(
            platform=Platform.INSTAGRAM
        )
        self.assertEqual(credential.account_id, "1784")
        self.assertEqual(credential.account_name, "minmatarfleet")
        self.assertIsNone(credential.token_expires_at)
        self.assertEqual(
            crypto.decrypt(credential.access_token_encrypted), "suat"
        )
        _, url, kwargs = fake.calls[0]
        self.assertTrue(url.startswith("https://graph.facebook.com/"))
        self.assertEqual(kwargs["params"]["client_secret"], "ig-secret")
        self.assertEqual(
            kwargs["params"]["redirect_uri"], instagram.redirect_url()
        )
        self.assertEqual(
            fake.calls[1][2]["headers"], {"Authorization": "Bearer suat"}
        )

    def test_a_token_with_a_distant_end_date_keeps_it(self):
        self._sign_in(
            [{"id": "1784", "username": "x"}], expires_in=60 * 24 * 3600
        )
        credential = instagram.link("code", self.superuser)
        self.assertIsNotNone(credential.token_expires_at)

    def test_a_short_lived_user_token_is_refused(self):
        self._sign_in([{"id": "1784", "username": "x"}], expires_in=3600)
        with self.assertRaisesMessage(instagram.InstagramError, "short-lived"):
            instagram.link("code", self.superuser)
        self.assertFalse(PublishingCredential.objects.exists())

    def test_no_account_given_is_refused(self):
        self._sign_in([])
        with self.assertRaisesMessage(
            instagram.InstagramError, "no Instagram"
        ):
            instagram.link("code", self.superuser)
        self.assertFalse(PublishingCredential.objects.exists())

    def test_more_than_one_account_given_is_refused(self):
        self._sign_in([{"id": "1"}, {"id": "2"}])
        with self.assertRaisesMessage(instagram.InstagramError, "2 Instagram"):
            instagram.link("code", self.superuser)
        self.assertFalse(PublishingCredential.objects.exists())

    def _account_route(self, status=200):
        return [
            (
                "GET",
                "graph.facebook.com",
                FakeResponse(status, {"id": "1784", "username": "m"}),
            )
        ]

    def test_the_weekly_check_passes_for_a_token_that_never_ends(self):
        self.link(Platform.INSTAGRAM, account_id="1784", expires_at=None)
        fake = self.patch_http(instagram, self._account_route())
        self.assertEqual(tasks.refresh_instagram_token(), "ok")
        self.assertIn("/1784", fake.calls[0][1])

    def test_the_weekly_check_warns_before_a_token_ends(self):
        self.link(
            Platform.INSTAGRAM,
            account_id="1784",
            expires_at=timezone.now() + timedelta(days=3),
        )
        self.patch_http(instagram, self._account_route())
        with mock.patch.object(service, "tell_superusers") as told:
            with self.assertRaises(instagram.InstagramError):
                tasks.refresh_instagram_token()
        told.assert_called_once()
        self.assertIn("needs linking again", told.call_args[0][0])

    def test_the_setup_test_reads_the_linked_account(self):
        self.link(Platform.INSTAGRAM, account_id="1784", expires_at=None)
        self.patch_http(instagram, self._account_route())
        self.assertEqual(instagram.test_connection(), "")
        self.patch_http(instagram, self._account_route(status=400))
        self.assertIn("Instagram refused", instagram.test_connection())
