"""A submission end to end: quota, the check, decisions, retention."""

from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from publishing import probe as probe_module
from publishing import service, tasks
from publishing.models import (
    Platform,
    PublishingCredential,
    Submission,
    SubmissionKind,
    SubmissionStatus,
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
SHOT_DETAILS = {"caption": "Rifters at dawn", "accept_terms": True}


class SubmitTests(PublishingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.link(Platform.YOUTUBE)
        self.link(Platform.INSTAGRAM, account_id="1784")

    def _video(self, user=None):
        return service.create_member_submission(
            user or self.submitter,
            SubmissionKind.VIDEO,
            [VIDEO_FILE],
            dict(VIDEO_DETAILS),
        )

    def test_a_video_gets_one_presigned_put_signing_its_size(self):
        submission, targets = self._video()
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0].size, 1000)
        self.assertIn("size=1000", targets[0].url)
        self.assertEqual(submission.status, SubmissionStatus.UPLOADING)
        self.assertEqual(submission.object_key, targets[0].key)

    def test_five_a_day_then_the_sixth_is_refused(self):
        for _ in range(5):
            self._video()
        with self.assertRaises(service.SubmissionError) as caught:
            self._video()
        self.assertEqual(caught.exception.status, 429)

    def test_submissions_older_than_a_day_dont_count(self):
        for _ in range(5):
            self._video()
        Submission.objects.update(
            created_at=timezone.now() - timedelta(hours=25)
        )
        self._video()  # no error

    def test_eleven_screenshots_are_refused(self):
        files = [{"content_type": "image/png", "size": 10}] * 11
        with self.assertRaisesMessage(
            service.SubmissionError, "Send 1 to 10 screenshots."
        ):
            service.create_member_submission(
                self.submitter, SubmissionKind.SCREENSHOTS, files, SHOT_DETAILS
            )

    def test_terms_must_be_ticked(self):
        with self.assertRaisesMessage(service.SubmissionError, "terms"):
            service.create_member_submission(
                self.submitter,
                SubmissionKind.VIDEO,
                [VIDEO_FILE],
                {**VIDEO_DETAILS, "accept_terms": False},
            )

    def test_outside_music_needs_its_source(self):
        with self.assertRaisesMessage(service.SubmissionError, "licence"):
            service.create_member_submission(
                self.submitter,
                SubmissionKind.VIDEO,
                [VIDEO_FILE],
                {**VIDEO_DETAILS, "music": "licensed"},
            )

    def test_closed_until_the_platform_is_linked(self):
        PublishingCredential.objects.filter(platform=Platform.YOUTUBE).delete()
        with self.assertRaises(service.SubmissionError) as caught:
            self._video()
        self.assertEqual(caught.exception.status, 503)
        self.assertIn("YouTube isn't linked", caught.exception.message)


class CheckTests(PublishingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.link(Platform.YOUTUBE)
        self.link(Platform.INSTAGRAM, account_id="1784")

    def _uploaded_video(self, probe):
        submission, targets = service.create_member_submission(
            self.submitter,
            SubmissionKind.VIDEO,
            [VIDEO_FILE],
            dict(VIDEO_DETAILS),
        )
        self.bucket.objects[targets[0].key] = b"x" * 1000
        submission.status = SubmissionStatus.CHECKING
        submission.save()
        frame = png_bytes(64, 36)
        with mock.patch(
            "publishing.probe.probe", return_value=probe
        ), mock.patch(
            "publishing.probe.frame_at", return_value=frame
        ), self.captureOnCommitCallbacks(
            execute=True
        ):
            tasks.check_submission(submission.pk)
        submission.refresh_from_db()
        return submission, targets[0].key

    def test_a_good_video_waits_with_a_frame_sheet(self):
        submission, key = self._uploaded_video(probe_json())
        self.assertEqual(submission.status, SubmissionStatus.WAITING)
        self.assertIn(submission.frame_sheet_key, self.bucket.objects)
        self.assertIn(key, self.bucket.objects)
        self.assertEqual(
            submission.fit_line, "Fits: YouTube video, 1080p60, 2:00."
        )

    def test_a_720p_video_fails_and_its_file_is_deleted(self):
        submission, key = self._uploaded_video(
            probe_json(width=1280, height=720)
        )
        self.assertEqual(submission.status, SubmissionStatus.FAILED_CHECK)
        self.assertNotIn(key, self.bucket.objects)
        self.assertEqual(
            submission.fit_line, "Doesn't fit: 1280×720 is below 1080p."
        )

    def _uploaded_shots(self, sizes):
        files = [{"content_type": "image/png", "size": 10} for _ in sizes]
        submission, targets = service.create_member_submission(
            self.submitter, SubmissionKind.SCREENSHOTS, files, SHOT_DETAILS
        )
        for target, (w, h) in zip(targets, sizes):
            self.bucket.objects[target.key] = png_bytes(w, h)
        submission.status = SubmissionStatus.CHECKING
        submission.save()
        with self.captureOnCommitCallbacks(execute=True):
            tasks.check_submission(submission.pk)
        submission.refresh_from_db()
        return submission

    def test_screenshots_are_rendered_to_1440px_jpegs(self):
        submission = self._uploaded_shots([(2560, 1440), (1920, 1080)])
        self.assertEqual(submission.status, SubmissionStatus.WAITING)
        widths = [i.rendered_width for i in submission.images.all()]
        self.assertEqual(widths, [1440, 1440])
        self.assertEqual(
            submission.fit_line, "Fits: Instagram carousel, 2 images."
        )

    def test_one_ultrawide_screenshot_fails_the_set(self):
        submission = self._uploaded_shots([(1920, 1080), (3440, 1440)])
        self.assertEqual(submission.status, SubmissionStatus.FAILED_CHECK)
        self.assertIn("image 2", submission.fit_line)
        self.assertEqual(self.bucket.objects, {})


class CheckRaceTests(PublishingTestMixin, TestCase):
    """The worker never undoes a decision made while it was checking."""

    def setUp(self):
        super().setUp()
        self.link(Platform.YOUTUBE)
        self.submission, targets = service.create_member_submission(
            self.submitter,
            SubmissionKind.VIDEO,
            [VIDEO_FILE],
            dict(VIDEO_DETAILS),
        )
        self.key = targets[0].key
        self.bucket.objects[self.key] = b"x" * 1000
        Submission.objects.filter(pk=self.submission.pk).update(
            status=SubmissionStatus.CHECKING
        )

    def _check(self, frame_at):
        with mock.patch(
            "publishing.probe.probe", return_value=probe_json()
        ), mock.patch(
            "publishing.probe.frame_at", side_effect=frame_at
        ), mock.patch(
            "publishing.service.notify_user"
        ), self.captureOnCommitCallbacks(
            execute=True
        ):
            tasks.check_submission(self.submission.pk)
        self.submission.refresh_from_db()

    def test_a_deny_during_the_check_stays_denied(self):
        denied = []

        def deny_meanwhile(*args, **kwargs):
            if not denied:
                service.deny(self.submission.pk, self.superuser, "No")
                denied.append(True)
            return png_bytes(64, 36)

        self._check(deny_meanwhile)
        self.assertEqual(self.submission.status, SubmissionStatus.DENIED)
        self.assertEqual(self.submission.decision_note, "No")
        # Nothing the check wrote is left behind.
        self.assertEqual(
            [k for k in self.bucket.objects if k.startswith("derived/")], []
        )

    def test_frames_ffmpeg_cant_read_fail_the_check(self):
        def broken(*args, **kwargs):
            raise probe_module.ProbeError("ffmpeg couldn't read a frame.")

        self._check(broken)
        self.assertEqual(self.submission.status, SubmissionStatus.FAILED_CHECK)
        self.assertIn("couldn't read a frame", self.submission.fit_line)

    def test_a_check_that_keeps_dying_fails_after_three_runs(self):
        Submission.objects.filter(pk=self.submission.pk).update(
            check_attempts=tasks.MAX_CHECK_ATTEMPTS
        )
        with mock.patch("publishing.probe.probe") as probe_call, mock.patch(
            "publishing.service.notify_user"
        ):
            tasks.check_submission(self.submission.pk)
        probe_call.assert_not_called()
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.FAILED_CHECK)


class DecisionTests(PublishingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.link(Platform.YOUTUBE)
        self.link(Platform.INSTAGRAM, account_id="1784")
        self.submission, targets = service.create_member_submission(
            self.submitter,
            SubmissionKind.VIDEO,
            [VIDEO_FILE],
            dict(VIDEO_DETAILS),
        )
        self.key = targets[0].key
        self.bucket.objects[self.key] = b"x" * 1000
        Submission.objects.filter(pk=self.submission.pk).update(
            status=SubmissionStatus.WAITING
        )

    def test_deny_deletes_the_file_and_tells_the_submitter(self):
        with self.captureOnCommitCallbacks(execute=True), mock.patch(
            "publishing.service.notify_user"
        ) as notify:
            service.deny(self.submission.pk, self.superuser, "Too dark")
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.DENIED)
        self.assertNotIn(self.key, self.bucket.objects)
        self.assertIsNotNone(self.submission.files_deleted_at)
        self.assertIn("Too dark", notify.call_args.args[2]["message"])

    def test_deny_needs_a_note(self):
        with self.assertRaises(service.SubmissionError):
            service.deny(self.submission.pk, self.superuser, " ")

    def test_approving_twice_is_refused(self):
        service.approve(self.submission.pk, self.superuser, {"title": "T"})
        with self.assertRaises(service.SubmissionError) as caught:
            service.approve(self.submission.pk, self.superuser, {"title": "T"})
        self.assertEqual(caught.exception.status, 409)

    def test_the_description_starts_from_the_house_style(self):
        copy = service.draft_copy(self.submission)
        self.assertTrue(copy["description"].startswith("We went back."))
        self.assertIn(
            "#EVEOnline #Minmatar #FactionWarfare", copy["description"]
        )
        self.assertIn("Fenris Creations", copy["description"])

    def test_waiting_30_days_is_denied_automatically(self):
        Submission.objects.filter(pk=self.submission.pk).update(
            created_at=timezone.now() - timedelta(days=31)
        )
        with self.captureOnCommitCallbacks(execute=True), mock.patch(
            "publishing.service.notify_user"
        ):
            self.assertEqual(tasks.auto_deny_stale(), 1)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.DENIED)
        self.assertNotIn(self.key, self.bucket.objects)

    def test_waiting_29_days_is_kept(self):
        Submission.objects.filter(pk=self.submission.pk).update(
            created_at=timezone.now() - timedelta(days=29)
        )
        with mock.patch("publishing.service.notify_user"), mock.patch(
            "publishing.service.notify_users"
        ):
            self.assertEqual(tasks.auto_deny_stale(), 0)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.WAITING)
        self.assertIsNotNone(self.submission.auto_deny_warned_at)

    def test_the_sweep_keeps_open_files_and_deletes_orphans(self):
        self.bucket.objects["incoming/old/orphan.mp4"] = b"y"
        tasks.sweep_orphan_files()
        self.assertIn(self.key, self.bucket.objects)
        self.assertNotIn("incoming/old/orphan.mp4", self.bucket.objects)

    def test_the_sweep_keeps_orphans_younger_than_30_days(self):
        self.bucket.write("incoming/new/orphan.mp4", b"y", "video/mp4")
        tasks.sweep_orphan_files()
        self.assertIn("incoming/new/orphan.mp4", self.bucket.objects)

    def test_a_stuck_agent_draft_fails_instead_of_waiting_forever(self):
        Submission.objects.filter(pk=self.submission.pk).update(
            status=SubmissionStatus.UPLOADING,
            source="agent",
            updated_at=timezone.now() - timedelta(hours=3),
        )
        with mock.patch("publishing.service.notify_user"):
            tasks.reconcile_publishing()
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, SubmissionStatus.FAILED_CHECK)
