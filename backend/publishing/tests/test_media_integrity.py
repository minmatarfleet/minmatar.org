"""What was checked is what is published; media tools only read what the
upload formats allow; announcements use the approved caption."""

from datetime import timedelta
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from app import safe_fetch
from publishing import probe, service, storage, tasks, youtube
from publishing.models import (
    InstagramPost,
    Platform,
    PublishingSettings,
    Submission,
    SubmissionImage,
    SubmissionKind,
    SubmissionStatus,
    YouTubePost,
    YouTubeStatus,
)
from publishing.tests.helpers import (
    PublishingTestMixin,
    png_bytes,
    probe_json,
)

VIDEO_FILE = {"content_type": "video/mp4", "size": 1000}
VIDEO_DETAILS = {
    "title": "Providence, again",
    "summary": "We went back.",
    "music": "eve",
    "accept_terms": True,
}


class CheckedFileTests(PublishingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.link(
            Platform.YOUTUBE, expires_at=timezone.now() + timedelta(hours=1)
        )
        self.link(Platform.INSTAGRAM, account_id="1784")

    def _checked_video(self, swap_during_check=False):
        submission, targets = service.create_member_submission(
            self.submitter,
            SubmissionKind.VIDEO,
            [VIDEO_FILE],
            dict(VIDEO_DETAILS),
        )
        key = targets[0].key
        self.bucket.objects[key] = b"a" * 1000
        submission.status = SubmissionStatus.CHECKING
        submission.save()

        def frame(url, seconds, width=640):
            if swap_during_check:
                self.bucket.objects[key] = b"b" * 1000
            return png_bytes(64, 36)

        with (
            mock.patch("publishing.probe.probe", return_value=probe_json()),
            mock.patch("publishing.probe.frame_at", side_effect=frame),
            self.captureOnCommitCallbacks(execute=True),
        ):
            tasks.check_submission(submission.pk)
        submission.refresh_from_db()
        return submission, key

    def test_the_check_records_the_files_etag(self):
        submission, key = self._checked_video()
        self.assertEqual(submission.status, SubmissionStatus.WAITING)
        self.assertEqual(submission.checked_etag, self.bucket.etag(key))

    def test_a_file_replaced_during_the_check_fails_it(self):
        submission, _ = self._checked_video(swap_during_check=True)
        self.assertEqual(submission.status, SubmissionStatus.FAILED_CHECK)
        self.assertIn("changed", submission.fit_line)

    def test_a_file_replaced_after_the_check_is_not_published(self):
        submission, key = self._checked_video()
        service.approve(submission.pk, self.superuser, {"title": "Title"})
        self.bucket.objects[key] = b"c" * 1000  # a second upload
        fake = self.patch_http_none()
        with mock.patch("publishing.service.notify_users"):
            self.assertEqual(tasks.upload_youtube(submission.pk), "error")
        post = YouTubePost.objects.get(submission=submission)
        self.assertEqual(post.status, YouTubeStatus.FAILED)
        self.assertIn("changed after it was checked", post.last_error)
        self.assertEqual(fake.calls, [])

    def test_the_checked_file_is_published(self):
        submission, _ = self._checked_video()
        self.assertEqual(submission.checked_etag != "", True)
        service.require_checked_file(submission, self.bucket)  # no error

    def test_a_file_checked_before_the_etag_existed_passes(self):
        submission, key = self._checked_video()
        Submission.objects.filter(pk=submission.pk).update(checked_etag="")
        submission.refresh_from_db()
        self.bucket.objects[key] = b"z" * 1000
        service.require_checked_file(submission, self.bucket)  # no error

    def patch_http_none(self):
        return self.patch_http(youtube, [])

    def test_the_upload_link_is_short_lived(self):
        self.assertLessEqual(storage.PUT_SECONDS, 30 * 60)


class AnnouncementTests(PublishingTestMixin, TestCase):
    def test_instagram_announces_the_approved_caption_without_pings(self):
        self.link(
            Platform.INSTAGRAM,
            account_id="1784",
            expires_at=timezone.now() + timedelta(days=50),
        )
        PublishingSettings.objects.update_or_create(
            pk=1, defaults={"instagram_discord_channel_id": "555"}
        )
        submission = Submission.objects.create(
            kind=SubmissionKind.SCREENSHOTS,
            submitter=self.submitter,
            caption="<@&123> ping everyone",
            credit_name="<@&456>",
            status=SubmissionStatus.WAITING,
        )
        for n in range(2):
            SubmissionImage.objects.create(
                submission=submission,
                position=n,
                original_key=f"incoming/2/{n}.png",
                rendered_key=f"rendered/2/{n}.jpg",
                alt_text=f"Shot {n}",
            )
            self.bucket.objects[f"incoming/2/{n}.png"] = b"o"
            self.bucket.objects[f"rendered/2/{n}.jpg"] = b"r"
        service.approve(submission.pk, self.superuser, {"caption": "Final"})
        post = InstagramPost.objects.get(submission=submission)
        post.permalink = "https://www.instagram.com/p/abc/"
        post.save()
        with (
            mock.patch("publishing.tasks.instagram") as ig,
            mock.patch("publishing.tasks.queue_channel_message") as announce,
            mock.patch("publishing.service.notify_user"),
        ):
            ig.InstagramError = Exception
            ig.publish_container.return_value = "published"
            result = tasks.post_instagram(submission.pk)
        self.assertNotEqual("nothing to do", result)
        payload = announce.call_args.kwargs["payload"]
        self.assertIn("**Final**", payload["content"])
        self.assertNotIn("ping everyone", payload["content"])
        self.assertEqual({"parse": []}, payload["allowed_mentions"])


class MediaInputTests(SimpleTestCase):
    def test_probe_reads_only_mp4_and_mov_over_network_protocols(self):
        with mock.patch("publishing.probe.subprocess.run") as run:
            run.return_value.stdout = "{}"
            probe.probe("https://b2.example/x")
            probe.frame_at("https://b2.example/x", 1.0)
        for call in run.call_args_list:
            command = call.args[0]
            self.assertEqual("mov", command[command.index("-f") + 1])
            whitelist = command[command.index("-protocol_whitelist") + 1]
            self.assertNotIn("file", whitelist.split(","))
            self.assertLess(
                command.index("-protocol_whitelist"),
                command.index("-i") if "-i" in command else len(command),
            )

    def test_agent_media_links_use_the_standard_port(self):
        with mock.patch(
            "publishing.service._private_address", return_value=False
        ):
            service.check_source_url("https://media.example/a.mp4")
            with self.assertRaises(service.SubmissionError):
                service.check_source_url("https://media.example:8443/a.mp4")
            with self.assertRaises(service.SubmissionError):
                service.check_source_url("http://media.example/a.mp4")


class AgentFetchPinTests(PublishingTestMixin, TestCase):
    def test_the_fetch_connects_to_the_address_that_was_checked(self):
        seen = {}

        def get(url, **kwargs):
            seen["pin"] = safe_fetch.pinned_address("media.example")
            reply = mock.MagicMock()
            reply.status_code = 404
            reply.__enter__.return_value = reply
            return reply

        with (
            mock.patch(
                "publishing.service._private_address", return_value=False
            ),
            mock.patch(
                "app.safe_fetch.socket.getaddrinfo",
                return_value=[(2, 1, 6, "", ("93.184.216.34", 0))],
            ),
            mock.patch("publishing.tasks.requests.get", side_effect=get),
        ):
            with self.assertRaises(storage.StorageError):
                tasks.fetch_into_bucket(
                    "https://media.example/a.mp4",
                    "k",
                    {"video/mp4": "mp4"},
                    10,
                    self.bucket,
                )
        self.assertEqual("93.184.216.34", seen["pin"])

    def test_the_bucket_upload_is_not_held_to_the_pin(self):
        reply = mock.MagicMock(status_code=200)
        reply.headers = {"Content-Type": "video/mp4"}
        reply.__enter__.return_value = reply
        bucket = mock.MagicMock()
        pinned = []

        def upload(*args):
            pinned.append(safe_fetch.pinned_address("media.example"))

        bucket.upload_stream.side_effect = upload
        with (
            mock.patch(
                "app.safe_fetch.socket.getaddrinfo",
                return_value=[(2, 1, 6, "", ("93.184.216.34", 0))],
            ),
            mock.patch("publishing.tasks.requests.get", return_value=reply),
        ):
            tasks.fetch_into_bucket(
                "https://media.example/a.mp4",
                "k",
                {"video/mp4": "mp4"},
                10,
                bucket,
            )
        self.assertEqual([None], pinned)

    def test_a_host_that_resolves_to_a_private_address_is_refused(self):
        with (
            mock.patch(
                "publishing.service._private_address", return_value=False
            ),
            mock.patch(
                "app.safe_fetch.socket.getaddrinfo",
                return_value=[(2, 1, 6, "", ("10.0.0.5", 0))],
            ),
            mock.patch("publishing.tasks.requests.get") as get,
        ):
            with self.assertRaises(storage.StorageError):
                tasks.fetch_into_bucket(
                    "https://media.example/a.mp4", "k", {}, 10, self.bucket
                )
        get.assert_not_called()
