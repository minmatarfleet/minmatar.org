"""Sharing videos, combat logs and screenshots (docs/fleets/share-the-fight.md)."""

import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import requests
from django.contrib.auth.models import User
from django.db import connection
from django.test import SimpleTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.testing import make_token
from combatlog.models import CombatLog
from eveonline.models import EveCharacter
from fleets.helpers import media_ask, youtube_check
from fleets.models import (
    EveFleetInstance,
    EveFleetInstanceMember,
    EveFleetMedia,
    close_fleet_cleanup,
)
from fleets.notifications import get_share_fight_notification
from fleets.tasks import ask_fleet_for_media
from fleets.test_aar import JPEG, AarTestCase
from fleets.test_fleet_coming_discord import _ping
from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationPreference,
)
from publishing.tasks import sweep_orphan_files

VIDEO = "k3Fq8Zt1xLw"
GET = "fleets.helpers.youtube_check.requests.get"


def answer(status=200, title="Huola ihub"):
    return SimpleNamespace(status_code=status, json=lambda: {"title": title})


class VideoLinkTests(SimpleTestCase):
    def test_every_kind_of_youtube_link(self):
        for link in (
            f"https://youtu.be/{VIDEO}",
            f" youtu.be/{VIDEO}?t=90 ",
            f"https://www.youtube.com/watch?v={VIDEO}&list=PL1",
            f"https://m.youtube.com/watch?feature=share&v={VIDEO}",
            f"https://www.youtube.com/live/{VIDEO}?si=x",
            f"https://youtube.com/shorts/{VIDEO}",
        ):
            self.assertEqual(VIDEO, youtube_check.video_id(link), link)

    def test_anything_else_is_not_a_video(self):
        for link in (
            "",
            "nonsense",
            "https://[bad",
            f"https://example.com/watch?v={VIDEO}",
            f"https://youtube.com.example.com/watch?v={VIDEO}",
            f"javascript://youtu.be/{VIDEO}",
            "https://www.youtube.com/@minmatarfleet",
            "https://www.youtube.com/watch?v=short",
            f"https://youtu.be/{VIDEO}'><script>",
        ):
            self.assertIsNone(youtube_check.video_id(link), link)

    def test_a_private_or_missing_video_cannot_be_opened(self):
        for status in (400, 401, 403, 404):
            with patch(GET, return_value=answer(status)):
                with self.assertRaises(youtube_check.CannotOpen):
                    youtube_check.read_title(VIDEO)

    def test_youtube_being_down_does_not_stop_a_pilot(self):
        with patch(GET, side_effect=requests.ConnectTimeout()):
            self.assertEqual("", youtube_check.read_title(VIDEO))
        with patch(GET, return_value=answer(503)):
            self.assertEqual("", youtube_check.read_title(VIDEO))


class ShareTestCase(AarTestCase):
    """The FC (``self.user``) and Ann Lee, who flew in the fleet."""

    def setUp(self):
        super().setUp()
        self.ann = User.objects.get(username="annlee")
        patcher = patch(GET, side_effect=lambda *args, **kwargs: answer())
        self.youtube = patcher.start()
        self.addCleanup(patcher.stop)

    def media_url(self, path=""):
        return f"/api/fleets/{self.fleet.id}/media{path}"

    def as_user(self, user):
        self.token = make_token(user)

    def send(self, path, body=None, method="post"):
        with self.captureOnCommitCallbacks(execute=False):
            return getattr(self.client, method)(
                self.media_url(path),
                data=json.dumps(body or {}),
                content_type="application/json",
                **self.auth(),
            )

    def read(self):
        return self.client.get(self.media_url(), **self.auth()).json()

    def video(self, user=None, video_id=VIDEO):
        return EveFleetMedia.objects.create(
            eve_fleet=self.fleet,
            user=user or self.ann,
            kind="video",
            video_id=video_id,
            attached=True,
        )

    def let_everyone_see(self):
        patcher = patch(
            "fleets.endpoints.fleet.aar_access._fleet_authorized",
            return_value=True,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def upload(self, data=JPEG):
        shot = self.send("/screenshots/upload", {"size": len(JPEG)}).json()
        row = EveFleetMedia.objects.get(pk=shot["id"])
        if data:
            self.bucket.objects[row.object_key] = data
        return row


class ShareVideoTests(ShareTestCase):
    def test_a_shared_video_shows_who_and_what_they_flew(self):
        EveFleetInstanceMember.objects.filter(character_id=2002).update(
            ship_name="Guardian"
        )
        self.let_everyone_see()
        self.as_user(self.ann)
        self.assertFalse(self.read()["shared_video"])
        response = self.send("/videos", {"url": f"https://youtu.be/{VIDEO}"})
        self.assertEqual(
            {"video_id": VIDEO, "title": "Huola ihub"}, response.json()
        )
        body = self.read()
        self.assertTrue(body["shared_video"])
        self.assertFalse(body["shared_screenshots"])
        [video] = body["videos"]
        self.assertEqual("Ann Lee", video["pilot"]["character_name"])
        self.assertEqual("Guardian", video["pilot"]["ship_name"])
        self.assertTrue(video["mine"] and video["can_remove"])

    def test_more_videos_take_no_more_queries(self):
        def share(number):
            return EveFleetMedia.objects.create(
                eve_fleet=self.fleet,
                user=self.ann if number % 2 else self.fleet.created_by,
                kind=EveFleetMedia.Kind.VIDEO,
                video_id=f"abcdefgh{number:03}",
                attached=True,
            )

        share(0)
        share(1)
        self.read()
        with CaptureQueriesContext(connection) as few:
            self.read()
        for number in range(2, 12):
            share(number)
        with self.assertNumQueries(len(few)):
            self.assertEqual(12, len(self.read()["videos"]))

    def test_a_check_shares_nothing(self):
        response = self.send(
            "/videos", {"url": f"https://youtu.be/{VIDEO}", "check": True}
        )
        self.assertEqual("Huola ihub", response.json()["title"])
        self.assertFalse(EveFleetMedia.objects.exists())

    def test_a_private_video_a_repeat_and_a_wrong_link_are_refused(self):
        self.youtube.side_effect = lambda *args, **kwargs: answer(403)
        link = {"url": f"https://youtu.be/{VIDEO}"}
        response = self.send("/videos", link)
        self.assertEqual(400, response.status_code)
        self.assertEqual("private", response.json()["detail"])

        self.youtube.side_effect = lambda *args, **kwargs: answer()
        self.assertEqual(200, self.send("/videos", link).status_code)
        self.assertEqual(400, self.send("/videos", link).status_code)
        self.assertEqual(
            400, self.send("/videos", {"url": "https://a.b"}).status_code
        )
        self.assertEqual(1, EveFleetMedia.objects.count())

    def test_a_pilot_has_a_limit(self):
        for number in range(10):
            self.video(self.user, f"video{number:06d}")
        response = self.send("/videos", {"url": f"https://youtu.be/{VIDEO}"})
        self.assertEqual(400, response.status_code)

    def test_nothing_is_shared_from_a_fleet_that_never_flew(self):
        link = {"url": f"https://youtu.be/{VIDEO}"}
        self.fleet.status = "cancelled"
        self.fleet.save()
        self.assertEqual(400, self.send("/videos", link).status_code)
        self.assertFalse(self.read()["can_share"])
        EveFleetInstance.objects.all().delete()
        self.fleet.status = "pending"
        self.fleet.start_time = timezone.now() + timedelta(hours=1)
        self.fleet.save()
        self.assertEqual(400, self.send("/videos", link).status_code)


class ShareScreenshotTests(ShareTestCase):
    def test_screenshots_are_checked_kept_and_swept(self):
        shot = self.upload(data=None)
        share = {"ids": [shot.id]}
        self.assertEqual(400, self.send("/screenshots", share).status_code)
        self.bucket.objects[shot.object_key] = b"<svg" + b"x" * 96
        self.assertEqual(400, self.send("/screenshots", share).status_code)
        self.assertEqual([], self.read()["screenshots"])

        self.bucket.objects[shot.object_key] = JPEG
        self.assertEqual(
            {"shared": 1}, self.send("/screenshots", share).json()
        )
        [row] = self.read()["screenshots"]
        self.assertIn(shot.object_key, row["url"])
        self.assertTrue(self.read()["shared_screenshots"])
        sweep_orphan_files()
        self.assertIn(shot.object_key, self.bucket.objects)

        self.send(f"/{shot.id}", method="delete")
        sweep_orphan_files()
        self.assertNotIn(shot.object_key, self.bucket.objects)

    def test_nobody_shares_another_pilots_upload(self):
        shot = self.upload()
        self.let_everyone_see()
        self.as_user(self.ann)
        response = self.send("/screenshots", {"ids": [shot.id]})
        self.assertEqual(400, response.status_code)
        shot.refresh_from_db()
        self.assertFalse(shot.attached)

    def test_size_and_count_have_a_limit(self):
        response = self.send("/screenshots/upload", {"size": 6 * 1024 * 1024})
        self.assertEqual(400, response.status_code)
        with patch("fleets.helpers.media.MAX_SCREENSHOTS", 1):
            first, second = self.upload(), self.upload()
            both = {"ids": [first.id, second.id]}
            self.assertEqual(400, self.send("/screenshots", both).status_code)
            self.send("/screenshots", {"ids": [first.id]})
            response = self.send("/screenshots/upload", {"size": len(JPEG)})
            self.assertEqual(400, response.status_code)


class ShareAccessTests(ShareTestCase):
    def test_someone_who_cannot_see_the_fleet_sees_and_sends_nothing(self):
        video = self.video()
        self.as_user(User.objects.create_user("stranger"))
        link = {"url": "https://youtu.be/aaaaaaaaaaa"}
        for path, body, method in (
            ("", None, "get"),
            ("/videos", link, "post"),
            ("/screenshots/upload", {"size": 100}, "post"),
            ("/screenshots", {"ids": [1]}, "post"),
            ("/log-link", None, "post"),
            (f"/{video.id}/request", None, "post"),
            (f"/{video.id}", None, "delete"),
        ):
            response = self.client.generic(
                method.upper(),
                self.media_url(path),
                json.dumps(body or {}),
                content_type="application/json",
                **self.auth(),
            )
            self.assertEqual(403, response.status_code, path)
        self.assertEqual(1, EveFleetMedia.objects.count())

    def test_only_the_pilot_and_whoever_looks_after_it_remove_it(self):
        video = self.video()
        self.let_everyone_see()
        other = User.objects.create_user("other")
        self.as_user(other)
        self.assertFalse(self.read()["videos"][0]["can_remove"])
        self.assertEqual(
            403, self.send(f"/{video.id}", method="delete").status_code
        )
        self.as_user(self.ann)
        self.assertEqual(
            204, self.send(f"/{video.id}", method="delete").status_code
        )
        video = self.video()
        self.as_user(self.user)
        self.assertEqual(
            204, self.send(f"/{video.id}", method="delete").status_code
        )

    def test_only_pilots_who_flew_are_asked(self):
        self.let_everyone_see()
        self.as_user(self.ann)
        self.assertTrue(self.read()["asks_me"])
        self.as_user(User.objects.create_user("other"))
        self.assertFalse(self.read()["asks_me"])
        # Nobody was tracked, so anyone may have been in it.
        EveFleetInstanceMember.objects.all().delete()
        self.assertTrue(self.read()["asks_me"])

    def test_combat_logs_are_counted_once_a_character(self):
        self.let_everyone_see()
        self.as_user(self.ann)
        for name in ("Ann Lee", "Ann Lee", "Ann's alt"):
            CombatLog.objects.create(
                fleet=self.fleet,
                created_by=self.ann,
                character_name=name,
                log_text="x",
            )
        body = self.read()
        self.assertEqual((2, 3), (body["combat_logs"], body["pilots"]))
        self.assertTrue(body["shared_log"])


class ShareRequestTests(ShareTestCase):
    def setUp(self):
        super().setUp()
        self.let_everyone_see()
        self.other = User.objects.create_user("other")
        EveCharacter.objects.create(
            character_id=2009, character_name="Tovi Karsk", user=self.other
        )

    def test_asking_to_be_removed_tells_the_pilot_and_the_fc_once(self):
        video = self.video()
        self.as_user(self.other)
        ask = f"/{video.id}/request"
        first = self.send(ask, {"note": "Mute me at 12:30"})
        self.assertEqual({"sent": True}, first.json())
        self.assertEqual({"sent": False}, self.send(ask).json())

        told = NotificationDelivery.objects.filter(
            notification_type="fleets.media_request"
        )
        self.assertEqual(
            {self.ann.id, self.user.id},
            set(told.values_list("user_id", flat=True)),
        )
        self.assertEqual(2, told.count())
        self.assertIn("Mute me at 12:30", str(told[0].payload))
        self.assertTrue(self.read()["videos"][0]["asked"])

    def test_a_screenshot_or_another_fleets_video_cannot_be_asked_about(self):
        shot = self.upload()
        EveFleetMedia.objects.filter(pk=shot.pk).update(attached=True)
        self.assertEqual(400, self.send(f"/{shot.id}/request").status_code)
        self.assertEqual(404, self.send("/999999/request").status_code)

    def test_the_log_form_goes_to_the_pilots_own_dms(self):
        self.as_user(self.ann)
        self.assertEqual(204, self.send("/log-link").status_code)
        sent = NotificationDelivery.objects.get()
        self.assertEqual(self.ann.id, sent.user_id)
        self.assertIn(
            f"/fleets/history/{self.fleet.id}/?share=log", str(sent.payload)
        )

    def test_a_pilot_with_our_dms_off_is_told(self):
        NotificationPreference.objects.create(
            user=self.ann,
            notification_type="fleets.log_link",
            channel=NotificationChannel.DISCORD,
            enabled=False,
        )
        self.as_user(self.ann)
        self.assertEqual(400, self.send("/log-link").status_code)


class FleetOverTests(ShareTestCase):
    """The bot's "Fleet over. Share the fight."."""

    def setUp(self):
        super().setUp()
        ping = SimpleNamespace(channel_id=4242, payload={})
        for target, value in (
            ("fleets.models.EveFleet.start_ping", ping),
            ("fleets.helpers.media_ask.queue_channel_message", None),
        ):
            patcher = patch(target, return_value=value)
            self.sent = patcher.start()
            self.addCleanup(patcher.stop)

    def test_it_asks_once_in_the_pings_channel(self):
        self.fight()
        self.assertEqual("asked", media_ask.ask(self.fleet.id))
        self.assertEqual("already asked", media_ask.ask(self.fleet.id))
        self.sent.assert_called_once()
        self.assertEqual(4242, self.sent.call_args.args[0])

    def test_it_mentions_nobody_and_each_button_opens_its_form(self):
        payload = get_share_fight_notification(7, "Defend", "FC", 1)
        self.assertNotIn("@", payload["content"])
        self.assertEqual({"parse": []}, payload["allowed_mentions"])
        buttons = payload["components"][0]["components"]
        self.assertEqual(
            ["Video", "Combat log", "Screenshots"],
            [button["label"] for button in buttons],
        )
        self.assertTrue(
            buttons[0]["url"].endswith("/fleets/history/7/?share=video")
        )

    def test_it_stays_quiet_without_a_fight(self):
        with patch("fleets.tasks.ask_fleet_for_media.apply_async") as queued:
            self.assertEqual(
                "no fight", media_ask.ask(self.fleet.id, last_look=True)
            )
        queued.assert_not_called()
        self.sent.assert_not_called()

    def test_late_killmails_get_a_second_look(self):
        with patch("fleets.tasks.ask_fleet_for_media.apply_async") as queued:
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual("no fight yet", media_ask.ask(self.fleet.id))
        queued.assert_called_once_with(
            args=(self.fleet.id, True), countdown=1500
        )
        self.sent.assert_not_called()
        self.fight()
        self.assertEqual("asked", ask_fleet_for_media(self.fleet.id, True))
        self.sent.assert_called_once()

    def test_it_stays_quiet_for_a_private_cancelled_or_live_fleet(self):
        self.fight()
        self.fleet.invite_only = True
        self.fleet.save()
        media_ask.ask(self.fleet.id)
        self.fleet.invite_only = False
        self.fleet.status = "cancelled"
        self.fleet.save()
        media_ask.ask(self.fleet.id)
        self.fleet.status = "active"
        self.fleet.save()
        EveFleetInstance.objects.update(
            end_time=None, last_updated=timezone.now()
        )
        media_ask.ask(self.fleet.id)
        self.sent.assert_not_called()

    def test_closing_a_fleet_asks_ten_minutes_later(self):
        with patch("fleets.tasks.ask_fleet_for_media.apply_async") as queued:
            with self.captureOnCommitCallbacks(execute=True):
                close_fleet_cleanup(self.fleet)
        queued.assert_called_once_with(
            args=(self.fleet.id, False), countdown=600
        )


class PingCaptureTests(SimpleTestCase):
    def test_both_pings_ask_and_say_comms_may_be_recorded(self):
        for ping in (
            _ping(),
            _ping(is_pre_ping=True, fleet_start_time=timezone.now()),
        ):
            text = ping["embeds"][0]["description"]
            self.assertIn(
                "**CAPTURE**: Video with fleet voice, combat log, screenshots",
                text,
            )
            self.assertIn(
                "Fleet comms may be recorded and posted publicly.", text
            )
