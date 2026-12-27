"""Stories: one approval for every channel, at its time (#3654)."""

from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest import mock

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.utils import timezone

from app.testing import auth_headers
from eveonline.models import EveCorporation
from groups.helpers.feature_access import can_use_feature, clear_feature_cache
from publishing import service, stories, tasks
from publishing.models import (
    InstagramPost,
    Platform,
    PublishingSettings,
    Story,
    StoryStatus,
    Submission,
    SubmissionKind,
    SubmissionSource,
    SubmissionStatus,
    TikTokPost,
    YouTubePost,
    YouTubeStatus,
)
from publishing.tests.helpers import PublishingTestMixin
from reddit.models import RedditPost, RedditPostTemplate

SOON = timedelta(hours=2)


class StoryTestMixin(PublishingTestMixin):
    def setUp(self):
        super().setUp()
        self.link(Platform.YOUTUBE)
        self.link(Platform.INSTAGRAM, account_id="1784")
        self.link(Platform.TIKTOK, account_id="tt")
        PublishingSettings.objects.update_or_create(
            pk=1, defaults={"news_discord_channel_id": "555"}
        )
        self.story = Story.objects.create(
            title="Athanor paused with 0 seconds left",
            source=SubmissionSource.AGENT,
            created_by=self.superuser,
            proposed_for=timezone.now() + SOON,
            discord_text="New AAR: Athanor paused https://my.minmatar.org/x",
        )
        self.video = self.channel(SubmissionKind.VIDEO, title="Athanor")
        self.shots = self.channel(
            SubmissionKind.SCREENSHOTS, caption="Outnumbered 2 to 1."
        )

    def channel(self, kind, status=SubmissionStatus.WAITING, **fields):
        return Submission.objects.create(
            kind=kind,
            source=SubmissionSource.AGENT,
            submitter=self.superuser,
            story=self.story,
            status=status,
            object_key=f"incoming/{kind}.mp4",
            size_bytes=1000,
            **fields,
        )

    def payload(self, **over):
        video = service.draft_copy(self.video)
        shots = service.draft_copy(self.shots)
        channels = [
            {"id": self.video.pk, "include": True, **video},
            {"id": self.shots.pk, "include": True, **shots},
        ]
        return {
            "channels": over.pop("channels", channels),
            "discord": over.pop(
                "discord", {"include": True, "text": self.story.discord_text}
            ),
            "private_first": over.pop("private_first", False),
        }


class ApproveStoryTests(StoryTestMixin, TestCase):
    def test_one_approval_schedules_every_channel_at_the_agents_time(self):
        with mock.patch.object(
            tasks.upload_youtube, "apply_async"
        ) as upload, mock.patch.object(
            tasks.post_instagram, "apply_async"
        ) as post, self.captureOnCommitCallbacks(
            execute=True
        ):
            stories.approve(self.story.pk, self.superuser, self.payload())
        self.story.refresh_from_db()
        self.shots.refresh_from_db()
        self.video.refresh_from_db()
        self.assertEqual(self.story.status, StoryStatus.APPROVED)
        self.assertEqual(self.shots.status, SubmissionStatus.SCHEDULED)
        self.assertEqual(self.shots.scheduled_for, self.story.proposed_for)
        post.assert_not_called()
        # The video uploads now, so it is ready at its slot.
        upload.assert_called_once()
        self.assertEqual(self.video.status, SubmissionStatus.PUBLISHING)
        self.assertEqual(
            self.video.youtube_post.publish_at, self.story.proposed_for
        )
        self.assertEqual(
            self.story.discord_scheduled_for, self.story.proposed_for
        )
        self.assertEqual(self.story.human_touches, 0)

    def test_a_channel_switched_off_is_left_out_not_published(self):
        channels = [
            {"id": self.video.pk, "include": False},
            {"id": self.shots.pk, "include": True, "caption": "Outnumbered."},
        ]
        with self.captureOnCommitCallbacks(execute=True):
            stories.approve(
                self.story.pk, self.superuser, self.payload(channels=channels)
            )
        self.video.refresh_from_db()
        self.assertEqual(self.video.status, SubmissionStatus.DISCARDED)
        self.assertFalse(YouTubePost.objects.exists())
        self.assertIsNotNone(self.video.files_deleted_at)

    def test_a_time_in_the_past_goes_out_now(self):
        channels = [
            {"id": self.video.pk, "include": False},
            {
                "id": self.shots.pk,
                "include": True,
                "caption": "Outnumbered.",
                "scheduled_for": timezone.now() - timedelta(days=1),
            },
        ]
        with mock.patch.object(
            tasks.post_instagram, "apply_async"
        ) as post, self.captureOnCommitCallbacks(execute=True):
            stories.approve(
                self.story.pk, self.superuser, self.payload(channels=channels)
            )
        post.assert_called_once_with(args=(self.shots.pk,))
        self.shots.refresh_from_db()
        self.assertEqual(self.shots.status, SubmissionStatus.PUBLISHING)

    def test_private_first_keeps_the_video_for_make_public(self):
        stories.approve(
            self.story.pk, self.superuser, self.payload(private_first=True)
        )
        self.assertIsNone(YouTubePost.objects.get().publish_at)

    def test_every_channel_off_is_refused(self):
        channels = [
            {"id": self.video.pk, "include": False},
            {"id": self.shots.pk, "include": False},
        ]
        with self.assertRaises(service.SubmissionError):
            stories.approve(
                self.story.pk,
                self.superuser,
                self.payload(channels=channels, discord={"include": False}),
            )
        self.story.refresh_from_db()
        self.assertEqual(self.story.status, StoryStatus.OPEN)

    def test_a_channel_that_arrived_after_the_page_loaded_is_refused(self):
        self.channel(SubmissionKind.CLIP, caption="Cope clip")
        with self.assertRaises(service.SubmissionError) as caught:
            stories.approve(self.story.pk, self.superuser, self.payload())
        self.assertEqual(caught.exception.status, 409)
        self.assertFalse(YouTubePost.objects.exists())

    def test_a_bad_caption_rolls_the_whole_story_back(self):
        channels = [
            {"id": self.video.pk, "include": True, "title": "Athanor"},
            {"id": self.shots.pk, "include": True, "caption": " "},
        ]
        with self.assertRaises(service.SubmissionError):
            stories.approve(
                self.story.pk, self.superuser, self.payload(channels=channels)
            )
        self.assertFalse(YouTubePost.objects.exists())
        self.video.refresh_from_db()
        self.assertEqual(self.video.status, SubmissionStatus.WAITING)

    def test_approving_twice_is_refused(self):
        stories.approve(self.story.pk, self.superuser, self.payload())
        with self.assertRaises(service.SubmissionError) as caught:
            stories.approve(self.story.pk, self.superuser, self.payload())
        self.assertEqual(caught.exception.status, 409)

    def test_discord_needs_the_news_channel(self):
        PublishingSettings.objects.filter(pk=1).update(
            news_discord_channel_id=""
        )
        with self.assertRaises(service.SubmissionError) as caught:
            stories.approve(self.story.pk, self.superuser, self.payload())
        self.assertIn("#news", caught.exception.message)

    def test_edited_copy_counts_as_a_human_touch(self):
        channels = [
            {"id": self.video.pk, "include": True, "title": "Retitled"},
            {"id": self.shots.pk, "include": True, "caption": "Edited."},
        ]
        stories.approve(
            self.story.pk, self.superuser, self.payload(channels=channels)
        )
        self.story.refresh_from_db()
        self.assertEqual(self.story.human_touches, 1)


class SendBackTests(StoryTestMixin, TestCase):
    def test_send_back_closes_its_channels_with_the_note(self):
        with self.captureOnCommitCallbacks(execute=True):
            stories.send_back(self.story.pk, self.superuser, "Lead with 0s")
        self.story.refresh_from_db()
        self.assertEqual(self.story.status, StoryStatus.SENT_BACK)
        self.assertEqual(self.story.sent_back_note, "Lead with 0s")
        for submission in (self.video, self.shots):
            submission.refresh_from_db()
            self.assertEqual(submission.status, SubmissionStatus.DENIED)
            self.assertEqual(submission.decision_note, "Lead with 0s")

    def test_send_back_needs_a_note(self):
        with self.assertRaises(service.SubmissionError):
            stories.send_back(self.story.pk, self.superuser, "  ")


class DueTests(StoryTestMixin, TestCase):
    def _approve(self, **over):
        stories.approve(self.story.pk, self.superuser, self.payload(**over))

    def test_nothing_goes_out_before_its_time(self):
        self._approve()
        with mock.patch.object(tasks.post_instagram, "apply_async") as post:
            with self.captureOnCommitCallbacks(execute=True):
                tasks.publish_due()
        post.assert_not_called()
        self.shots.refresh_from_db()
        self.assertEqual(self.shots.status, SubmissionStatus.SCHEDULED)

    def test_at_its_time_each_channel_goes_out_once(self):
        self._approve()
        later = timezone.now() + SOON + timedelta(minutes=1)
        YouTubePost.objects.update(status=YouTubeStatus.PRIVATE)
        Submission.objects.filter(pk=self.video.pk).update(
            status=SubmissionStatus.PRIVATE
        )
        with mock.patch(
            "publishing.stories.timezone.now", return_value=later
        ), mock.patch(
            "publishing.tasks.timezone.now", return_value=later
        ), mock.patch.object(
            tasks.post_instagram, "apply_async"
        ) as post, mock.patch.object(
            tasks.make_youtube_public, "apply_async"
        ) as public, mock.patch(
            "discord.outbox.queue_channel_message"
        ) as news:
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(tasks.publish_due(), 3)
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(tasks.publish_due(), 0)
        post.assert_called_once_with(args=(self.shots.pk,))
        public.assert_called_once_with(args=(self.video.pk,))
        news.assert_called_once()
        self.assertEqual(news.call_args.args[0], "555")
        self.video.youtube_post.refresh_from_db()
        self.assertEqual(
            self.video.youtube_post.made_public_by, self.superuser
        )

    def test_a_scheduled_clip_goes_to_the_tiktok_drafts_at_its_time(self):
        clip = self.channel(SubmissionKind.CLIP, caption="Cope")
        channels = [
            {"id": self.video.pk, "include": False},
            {"id": self.shots.pk, "include": False},
            {"id": clip.pk, "include": True, "caption": "Cope #EVEOnline"},
        ]
        self._approve(channels=channels, discord={"include": False})
        self.assertTrue(TikTokPost.objects.filter(submission=clip).exists())
        Submission.objects.filter(pk=clip.pk).update(
            scheduled_for=timezone.now() - timedelta(minutes=1)
        )
        with mock.patch.object(tasks.upload_tiktok, "apply_async") as upload:
            with self.captureOnCommitCallbacks(execute=True):
                tasks.publish_due()
        upload.assert_called_once_with(args=(clip.pk,))

    def test_a_processed_video_with_a_slot_needs_nobody(self):
        self._approve()
        post = YouTubePost.objects.get()
        YouTubePost.objects.filter(pk=post.pk).update(
            status=YouTubeStatus.PROCESSING, video_id="abc"
        )
        with mock.patch(
            "publishing.youtube.processing_state", return_value="succeeded"
        ), mock.patch.object(service, "tell_approvers") as told:
            tasks.check_youtube_processing()
        told.assert_not_called()
        self.video.refresh_from_db()
        self.assertEqual(self.video.status, SubmissionStatus.PRIVATE)

    def test_a_private_first_video_still_asks_for_a_look(self):
        self._approve(private_first=True)
        YouTubePost.objects.update(
            status=YouTubeStatus.PROCESSING, video_id="abc"
        )
        with mock.patch(
            "publishing.youtube.processing_state", return_value="succeeded"
        ), mock.patch.object(service, "tell_approvers") as told:
            tasks.check_youtube_processing()
        told.assert_called_once()


class ReminderTests(StoryTestMixin, TestCase):
    """The daily DM counts only what waits for a person."""

    def setUp(self):
        super().setUp()
        Submission.objects.all().delete()

    def private_video(self, title, publish_at):
        video = self.channel(
            SubmissionKind.VIDEO,
            status=SubmissionStatus.PRIVATE,
            title=title,
        )
        YouTubePost.objects.create(
            submission=video,
            status=YouTubeStatus.PRIVATE,
            title=title,
            total_bytes=1000,
            video_id=f"vid-{video.pk}",
            publish_at=publish_at,
        )
        return video

    def remind(self):
        with mock.patch.object(service, "tell_approvers") as told:
            sent = tasks.remind_superusers()
        self.assertEqual(sent, told.called)
        return told.call_args.args[1] if told.called else None

    def test_only_scheduled_videos_send_no_reminder(self):
        self.private_video("Slot one", timezone.now() + SOON)
        self.private_video("Slot two", timezone.now() + 2 * SOON)
        self.assertIsNone(self.remind())

    def test_a_private_video_without_a_time_is_the_only_one_counted(self):
        self.private_video("Scheduled", timezone.now() + SOON)
        self.private_video("Kept private", None)
        self.assertEqual(
            self.remind(),
            "1 private on YouTube, waiting to be made public.",
        )

    def test_a_scheduled_video_that_failed_to_go_public_is_counted(self):
        video = self.private_video("Failed", timezone.now())
        with mock.patch.object(
            tasks.youtube,
            "make_public",
            side_effect=tasks.youtube.YouTubeError("quota"),
        ), mock.patch.object(service, "tell_approvers"):
            tasks.make_youtube_public(video.pk)
        self.assertEqual(
            self.remind(),
            "1 private on YouTube, waiting to be made public.",
        )

    def test_other_waiting_media_still_reminds_beside_a_scheduled_video(self):
        self.private_video("Scheduled", timezone.now() + SOON)
        self.channel(SubmissionKind.VIDEO, title="Undecided")
        summary = self.remind()
        self.assertIn("1 waiting for a decision", summary)
        self.assertNotIn("private on YouTube", summary)


class MoveAndPullBackTests(StoryTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        stories.approve(self.story.pk, self.superuser, self.payload())

    def test_move_keeps_each_channels_spacing(self):
        Submission.objects.filter(pk=self.shots.pk).update(
            scheduled_for=self.story.proposed_for + timedelta(hours=2)
        )
        when = timezone.now() + timedelta(days=1)
        stories.move(self.story.pk, self.superuser, when)
        self.shots.refresh_from_db()
        self.story.refresh_from_db()
        post = YouTubePost.objects.get()
        self.assertEqual(post.publish_at, when)
        self.assertEqual(self.shots.scheduled_for, when + timedelta(hours=2))
        self.assertEqual(self.story.discord_scheduled_for, when)
        self.assertEqual(self.story.human_touches, 1)

    def test_move_to_the_past_is_refused(self):
        with self.assertRaises(service.SubmissionError):
            stories.move(self.story.pk, self.superuser, timezone.now() - SOON)

    def test_pull_back_returns_it_to_approve(self):
        stories.pull_back(self.story.pk, self.superuser)
        self.story.refresh_from_db()
        self.shots.refresh_from_db()
        self.assertEqual(self.story.status, StoryStatus.OPEN)
        self.assertEqual(self.shots.status, SubmissionStatus.WAITING)
        self.assertFalse(InstagramPost.objects.exists())
        # The uploading video can't be unsent: it waits private.
        self.assertIsNone(YouTubePost.objects.get().publish_at)
        self.assertIsNone(self.story.discord_scheduled_for)
        self.assertEqual(self.story.human_touches, 1)

    def test_nothing_left_to_pull_back_is_refused(self):
        Submission.objects.filter(pk=self.shots.pk).update(
            status=SubmissionStatus.PUBLISHED
        )
        YouTubePost.objects.update(status=YouTubeStatus.PUBLIC)
        Story.objects.filter(pk=self.story.pk).update(
            discord_sent_at=timezone.now()
        )
        with self.assertRaises(service.SubmissionError) as caught:
            stories.pull_back(self.story.pk, self.superuser)
        self.assertEqual(caught.exception.status, 409)


class ViewTests(StoryTestMixin, TestCase):
    def test_the_queue_shows_a_story_once_with_each_channel(self):
        queue = stories.queue()
        self.assertEqual([s["id"] for s in queue], [self.story.pk])
        kinds = sorted(c["kind"] for c in queue[0]["channels"])
        self.assertEqual(kinds, ["screenshots", "video"])

    def test_a_story_still_being_checked_waits(self):
        self.channel(SubmissionKind.CLIP, status=SubmissionStatus.CHECKING)
        self.assertEqual(stories.queue(), [])

    def test_the_queue_takes_a_fixed_number_of_queries(self):
        stories.queue()
        for n in range(5):
            other = Story.objects.create(title=f"Story {n}")
            Submission.objects.create(
                kind=SubmissionKind.SCREENSHOTS,
                story=other,
                caption="x",
                status=SubmissionStatus.WAITING,
            )
        with self.assertNumQueries(9):
            self.assertEqual(len(stories.queue()), 6)

    def test_link_language_in_an_instagram_caption_is_flagged(self):
        self.assertTrue(
            stories.copy_warnings("screenshots", "Full story on our website")
        )
        self.assertFalse(
            stories.copy_warnings("screenshots", "Join us: link in bio")
        )
        self.assertFalse(stories.copy_warnings("video", "https://x"))

    def test_the_week_shows_stories_and_the_reddit_rotation(self):

        monday = date(2026, 12, 14)
        saturday = datetime(2026, 12, 19, 13, tzinfo=dt_timezone.utc)
        Story.objects.filter(pk=self.story.pk).update(proposed_for=saturday)
        self.story.refresh_from_db()
        with mock.patch(
            "publishing.stories.timezone.now",
            return_value=datetime(2026, 12, 18, tzinfo=dt_timezone.utc),
        ), mock.patch(
            "publishing.service.timezone.now",
            return_value=datetime(2026, 12, 18, tzinfo=dt_timezone.utc),
        ):
            stories.approve(self.story.pk, self.superuser, self.payload())
        corporation = EveCorporation.objects.create(
            corporation_id=98000001, name="REDUX"
        )
        template = RedditPostTemplate.objects.create(
            corporation=corporation,
            subreddit="evejobs",
            title="REDUX recruiting",
            content="Join us.",
        )
        RedditPost.objects.create(
            template=template,
            scheduled_for=datetime(2026, 12, 20, 9, tzinfo=dt_timezone.utc),
            status=RedditPost.CONFIRMED,
        )
        week = stories.schedule(stories.week_start(monday + timedelta(days=3)))
        self.assertEqual(week["start"], monday)
        saturday_entries = week["days"][5]["entries"]
        self.assertEqual(len(saturday_entries), 1)
        self.assertEqual(
            sorted(saturday_entries[0]["platforms"]),
            ["discord", "instagram", "youtube"],
        )
        self.assertTrue(saturday_entries[0]["can_move"])
        sunday = week["days"][6]["entries"]
        self.assertEqual(sunday[0]["kind"], "reddit")
        self.assertEqual(sunday[0]["title"], "REDUX recruiting")

    def test_out_lists_links_and_what_needs_a_person(self):
        stories.approve(
            self.story.pk, self.superuser, self.payload(private_first=True)
        )
        YouTubePost.objects.update(status=YouTubeStatus.PUBLIC, video_id="abc")
        Submission.objects.filter(pk=self.video.pk).update(
            status=SubmissionStatus.PUBLISHED
        )
        Submission.objects.filter(pk=self.shots.pk).update(
            status=SubmissionStatus.FAILED
        )
        result = stories.out()
        links = {
            link["platform"]: link for link in result["stories"][0]["links"]
        }
        self.assertEqual(
            links["youtube"]["url"], "https://www.youtube.com/watch?v=abc"
        )
        self.assertIn("discord", links)
        self.assertEqual(
            [a["id"] for a in result["attention"]], [self.shots.pk]
        )


class AgentStoryTests(StoryTestMixin, TestCase):
    def test_a_draft_joins_its_own_open_story(self):
        with mock.patch(
            "publishing.service._private_address", return_value=False
        ), self.captureOnCommitCallbacks(execute=False):
            clip = service.create_agent_draft(
                SubmissionKind.CLIP,
                ["https://cdn.example/c.mp4"],
                {"credit_name": "Pilot", "caption": "Cope"},
                user=self.superuser,
                story_id=self.story.pk,
                scheduled_for=timezone.now() + SOON,
            )
        self.assertEqual(clip.story, self.story)

    def test_a_draft_cant_join_someone_elses_story(self):
        other = User.objects.create_user("other-pilot")
        with mock.patch(
            "publishing.service._private_address", return_value=False
        ), self.assertRaises(service.SubmissionError) as caught:
            service.create_agent_draft(
                SubmissionKind.CLIP,
                ["https://cdn.example/c.mp4"],
                {"credit_name": "Pilot", "caption": "Cope"},
                user=other,
                story_id=self.story.pk,
            )
        self.assertEqual(caught.exception.status, 404)

    def test_a_story_takes_one_version_per_channel(self):
        with mock.patch(
            "publishing.service._private_address", return_value=False
        ), self.assertRaises(service.SubmissionError):
            service.create_agent_draft(
                SubmissionKind.SCREENSHOTS,
                ["https://cdn.example/1.png"],
                {"credit_name": "Pilot", "caption": "Again"},
                user=self.superuser,
                story_id=self.story.pk,
            )

    def test_a_member_upload_is_a_one_channel_story(self):
        submission, _ = service.create_member_submission(
            self.submitter,
            SubmissionKind.VIDEO,
            [{"content_type": "video/mp4", "size": 1000}],
            {
                "title": "Providence",
                "summary": "We went back.",
                "music": "eve",
                "accept_terms": True,
            },
        )
        self.assertEqual(submission.story.title, "Providence")
        self.assertEqual(submission.story.created_by, self.submitter)


class EditorTests(StoryTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.editor = User.objects.create_user("editor")
        self.editor.groups.add(Group.objects.get(name="Media Editors"))
        clear_feature_cache()

    def test_editors_hear_about_the_queue_and_outsiders_dont(self):
        names = set(service.approvers().values_list("username", flat=True))
        self.assertIn("editor", names)
        self.assertIn("boss", names)
        self.assertNotIn("outsider", names)
        self.assertNotIn("submitter", names)

    def test_editors_approve_but_dont_set_up(self):

        self.assertTrue(can_use_feature(self.editor, "publishing.approve"))
        self.assertFalse(can_use_feature(self.editor, "publishing.setup"))
        self.assertTrue(can_use_feature(self.superuser, "publishing.setup"))


class StoryEndpointTests(StoryTestMixin, TestCase):
    API = "/api/publishing"

    def setUp(self):
        super().setUp()
        self.editor = User.objects.create_user("editor")
        self.editor.groups.add(Group.objects.get(name="Media Editors"))
        clear_feature_cache()

    def _post(self, path, body, user):

        return self.client.post(
            f"{self.API}{path}",
            body,
            content_type="application/json",
            **auth_headers(user),
        )

    def _get(self, path, user):

        return self.client.get(f"{self.API}{path}", **auth_headers(user))

    def test_outsiders_and_submitters_cant_see_or_approve(self):
        for user in (self.outsider, self.submitter):
            self.assertEqual(self._get("/stories", user).status_code, 403)
            self.assertEqual(self._get("/schedule", user).status_code, 403)
            self.assertEqual(self._get("/out", user).status_code, 403)
            response = self._post(
                f"/stories/{self.story.pk}/approve", self.payload(), user
            )
            self.assertEqual(response.status_code, 403)

    def test_an_editor_approves_a_story_through_the_api(self):
        self.assertEqual(len(self._get("/stories", self.editor).json()), 1)
        body = self.payload()
        body["channels"][1]["scheduled_for"] = (
            timezone.now() + timedelta(days=1)
        ).isoformat()
        response = self._post(
            f"/stories/{self.story.pk}/approve", body, self.editor
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "approved")
        week = self._get("/schedule", self.editor).json()
        self.assertEqual(len(week["days"]), 7)
        moved = self._post(
            f"/stories/{self.story.pk}/move",
            {
                "scheduled_for": (
                    timezone.now() + timedelta(days=2)
                ).isoformat()
            },
            self.editor,
        )
        self.assertEqual(moved.status_code, 200, moved.content)
        pulled = self._post(
            f"/stories/{self.story.pk}/pull-back", {}, self.editor
        )
        self.assertEqual(pulled.json()["status"], "open")
        self.assertEqual(self._get("/out", self.editor).status_code, 200)

    def test_send_back_without_a_note_is_a_400(self):
        response = self._post(
            f"/stories/{self.story.pk}/send-back", {"note": ""}, self.editor
        )
        self.assertEqual(response.status_code, 400)
        response = self._post(
            f"/stories/{self.story.pk}/send-back",
            {"note": "Shorter"},
            self.editor,
        )
        self.assertEqual(response.json()["status"], "sent_back")

    def test_editors_cant_open_the_setup(self):
        self.assertEqual(self._get("/setup", self.editor).status_code, 403)
        self.assertEqual(self._get("/setup", self.superuser).status_code, 200)

    def test_the_news_channel_is_saved_on_setup(self):

        response = self.client.put(
            f"{self.API}/setup/discord",
            {"news_channel_id": "777"},
            content_type="application/json",
            **auth_headers(self.superuser),
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["news_discord_channel_id"], "777")


class ReviewFixTests(StoryTestMixin, TestCase):
    """What the reviews of #3654 found: races at the slot, the #news post
    with no channel, the schedule's out marks, stories that never close."""

    def _approve(self, **over):
        stories.approve(self.story.pk, self.superuser, self.payload(**over))

    def _later(self):
        return timezone.now() + SOON + timedelta(minutes=1)

    def test_a_post_moved_after_publish_due_read_it_waits(self):
        self._approve()
        later = self._later()
        with mock.patch("publishing.stories.timezone.now", return_value=later):
            due = list(stories.due_submissions(later))
        self.assertIn(self.shots.pk, due)
        stories.move(
            self.story.pk, self.superuser, timezone.now() + timedelta(days=2)
        )
        with mock.patch(
            "publishing.stories.timezone.now", return_value=later
        ), mock.patch.object(tasks.post_instagram, "apply_async") as post:
            with self.captureOnCommitCallbacks(execute=True):
                self.assertFalse(stories.start_due_submission(self.shots.pk))
        post.assert_not_called()

    def test_a_video_pulled_back_after_publish_due_read_it_stays_private(self):
        self._approve()
        YouTubePost.objects.update(status=YouTubeStatus.PRIVATE)
        Submission.objects.filter(pk=self.video.pk).update(
            status=SubmissionStatus.PRIVATE
        )
        stories.pull_back(self.story.pk, self.superuser)
        with mock.patch(
            "publishing.stories.timezone.now", return_value=self._later()
        ):
            self.assertFalse(stories.start_due_video(self.video.pk))
        self.video.refresh_from_db()
        self.assertEqual(self.video.status, SubmissionStatus.PRIVATE)

    def test_a_pulled_back_news_post_isnt_sent(self):
        self._approve()
        stories.pull_back(self.story.pk, self.superuser)
        with mock.patch(
            "publishing.stories.timezone.now", return_value=self._later()
        ), mock.patch("discord.outbox.queue_channel_message") as news:
            self.assertFalse(stories.send_due_discord(self.story.pk))
        news.assert_not_called()

    def test_no_news_channel_tells_approvers_and_doesnt_mark_it_sent(self):
        self._approve()
        PublishingSettings.objects.update(news_discord_channel_id="")
        with mock.patch(
            "publishing.stories.timezone.now", return_value=self._later()
        ), mock.patch(
            "discord.outbox.queue_channel_message"
        ) as news, mock.patch.object(
            service, "tell_approvers"
        ) as told:
            self.assertFalse(stories.send_due_discord(self.story.pk))
        news.assert_not_called()
        told.assert_called_once()
        self.story.refresh_from_db()
        self.assertIsNone(self.story.discord_sent_at)
        self.assertIsNone(self.story.discord_scheduled_for)

    def test_a_failed_scheduled_make_public_waits_instead_of_looping(self):
        self._approve()
        post = YouTubePost.objects.get(submission=self.video)
        post.status = YouTubeStatus.PRIVATE
        post.video_id = "abc"
        post.save()
        Submission.objects.filter(pk=self.video.pk).update(
            status=SubmissionStatus.PUBLISHING
        )
        with mock.patch(
            "publishing.tasks.youtube.make_public",
            side_effect=tasks.youtube.YouTubeError("quota"),
        ), mock.patch.object(service, "tell_approvers"):
            self.assertEqual(tasks.make_youtube_public(self.video.pk), "error")
        post.refresh_from_db()
        self.assertIsNone(post.publish_at)
        self.assertEqual(
            list(stories.due_videos(timezone.now() + timedelta(days=9))), []
        )

    def test_the_schedule_marks_out_only_what_went_out(self):
        clip = self.channel(SubmissionKind.CLIP, caption="Cope")
        when = timezone.now() + timedelta(hours=1)
        Submission.objects.filter(pk=clip.pk).update(
            status=SubmissionStatus.DRAFTED, scheduled_for=when
        )
        self.story.status = StoryStatus.APPROVED
        self.story.discord_text = ""
        self.story.save()
        week = stories.schedule(stories.week_start(when.date()))
        entries = [e for d in week["days"] for e in d["entries"]]
        self.assertEqual(len(entries), 1)
        self.assertFalse(entries[0]["out"])
        self.assertFalse(entries[0]["can_move"])

    def test_pull_back_with_discord_left_out_doesnt_reopen_an_empty_story(
        self,
    ):
        channels = [
            {"id": self.video.pk, "include": False},
            {"id": self.shots.pk, "include": True, "caption": "Out."},
        ]
        self._approve(channels=channels, discord={"include": False})
        Submission.objects.filter(pk=self.shots.pk).update(
            status=SubmissionStatus.PUBLISHED
        )
        with self.assertRaises(service.SubmissionError):
            stories.pull_back(self.story.pk, self.superuser)
        self.story.refresh_from_db()
        self.assertEqual(self.story.status, StoryStatus.APPROVED)

    def test_denying_the_last_channel_closes_the_story(self):
        self.story.discord_text = ""
        self.story.save()
        service.deny(self.video.pk, self.superuser, "No")
        stories.settle(self.story.pk)
        self.story.refresh_from_db()
        self.assertEqual(self.story.status, StoryStatus.OPEN)
        service.deny(self.shots.pk, self.superuser, "No")
        stories.settle(self.story.pk)
        self.story.refresh_from_db()
        self.assertEqual(self.story.status, StoryStatus.SENT_BACK)

    def test_auto_deny_closes_the_story_and_stale_news_only_stories(self):
        old = timezone.now() - timedelta(days=31)
        Submission.objects.filter(story=self.story).update(created_at=old)
        Story.objects.filter(pk=self.story.pk).update(created_at=old)
        news_only = Story.objects.create(
            title="News only", discord_text="Hello", created_by=self.superuser
        )
        Story.objects.filter(pk=news_only.pk).update(created_at=old)
        with mock.patch.object(service, "tell_submitter"):
            tasks.auto_deny_stale()
        self.story.refresh_from_db()
        news_only.refresh_from_db()
        self.assertEqual(self.story.status, StoryStatus.SENT_BACK)
        self.assertEqual(news_only.status, StoryStatus.SENT_BACK)
        self.assertEqual(stories.queue(), [])

    def test_a_submission_made_without_a_story_reaches_the_queue(self):
        orphan = Submission.objects.create(
            kind=SubmissionKind.SCREENSHOTS,
            source=SubmissionSource.MEMBER,
            submitter=self.superuser,
            status=SubmissionStatus.WAITING,
            caption="Made by the old code",
        )
        with mock.patch.object(tasks.post_instagram, "apply_async"):
            tasks.publish_due()
        orphan.refresh_from_db()
        self.assertIsNotNone(orphan.story)
        self.assertEqual(orphan.story.status, StoryStatus.OPEN)
        self.assertIn(
            orphan.story_id, [story["id"] for story in stories.queue()]
        )

    def test_the_queue_skips_a_story_with_a_channel_still_checking(self):
        Submission.objects.filter(pk=self.shots.pk).update(
            status=SubmissionStatus.CHECKING
        )
        self.assertEqual(stories.queue(), [])


class SettleNewsTests(StoryTestMixin, TestCase):
    def test_a_story_approved_channel_by_channel_still_posts_its_news(self):
        for submission in (self.video, self.shots):
            Submission.objects.filter(pk=submission.pk).update(
                status=SubmissionStatus.PUBLISHED, decided_by=self.superuser
            )
        stories.settle(self.story.pk)
        self.story.refresh_from_db()
        self.assertEqual(self.story.status, StoryStatus.APPROVED)
        self.assertEqual(
            self.story.discord_scheduled_for, self.story.proposed_for
        )

    def test_close_stale_leaves_a_story_with_an_approved_channel(self):
        Submission.objects.filter(pk=self.video.pk).update(
            status=SubmissionStatus.SCHEDULED
        )
        Submission.objects.filter(pk=self.shots.pk).update(
            status=SubmissionStatus.FAILED_CHECK
        )
        stories.close_stale(timezone.now() + timedelta(days=1))
        self.story.refresh_from_db()
        self.assertEqual(self.story.status, StoryStatus.OPEN)
