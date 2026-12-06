"""Stall nudges in application threads (#3446). Discord is faked."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

import requests
from django.contrib.auth.models import User
from django.utils import timezone

from app.test import TestCase
from applications.models import ApplicationNudge, EveCorporationApplication
from applications.nudges import nudge_application, nudge_candidates
from applications.tasks import nudge_stalled_applications_task
from discord.models import DiscordUser
from eveonline.models import (
    EveCharacter,
    EveCharacterCorporationHistory,
    EveCorporation,
)

APPLICANT_ID = "1001"
RECRUITER_ID = "2002"
BOT_ID = "3003"
ROLE_ID = 777
THREAD_ID = 555


def _message(author_id, at, bot=False, kind=0):
    return {
        "type": kind,
        "timestamp": at.isoformat(),
        "author": {"id": author_id, "bot": bot},
    }


def _client(messages, locked=False):
    client = MagicMock()
    client.get_channel.return_value = {
        "id": str(THREAD_ID),
        "thread_metadata": {"archived": locked, "locked": locked},
    }
    client.get_messages.return_value = messages
    return client


class ApplicationNudgeTest(TestCase):
    def setUp(self):
        super().setUp()
        role_patch = patch(
            "applications.nudges.recruiter_role_id", return_value=ROLE_ID
        )
        role_patch.start()
        self.addCleanup(role_patch.stop)
        self.now = timezone.now()
        DiscordUser.objects.create(
            id=int(APPLICANT_ID), discord_tag="applicant", user=self.user
        )
        EveCorporation.objects.create(corporation_id=123, name="Corp")
        self.application = self._apply(hours_ago=100)

    def _apply(self, hours_ago, **fields):
        fields.setdefault("discord_thread_id", THREAD_ID)
        application = EveCorporationApplication.objects.create(
            user=self.user, corporation_id=123, description="hi", **fields
        )
        created_at = self.now - timedelta(hours=hours_ago)
        EveCorporationApplication.objects.filter(pk=application.pk).update(
            created_at=created_at
        )
        application.refresh_from_db()
        return application

    def _ago(self, hours):
        return self.now - timedelta(hours=hours)

    def _sent(self, step, quiet_since, hours_ago):
        nudge = ApplicationNudge.objects.create(
            application=self.application,
            step=step,
            quiet_since=quiet_since,
            corporation_id=123,
        )
        ApplicationNudge.objects.filter(pk=nudge.pk).update(
            created_at=self._ago(hours_ago)
        )

    def _run(self, messages, now=None, locked=False):
        client = _client(messages, locked=locked)
        step = nudge_application(self.application, client, now or self.now)
        return step, client

    def _step(self, messages, now=None):
        return self._run(messages, now=now)[0]

    def _posted(self, client):
        return client.create_message.call_args.kwargs["payload"]

    def test_no_reply_pings_recruiters_after_24_hours(self):
        self.application = self._apply(hours_ago=25)
        step, client = self._run([_message(BOT_ID, self._ago(25), bot=True)])
        self.assertEqual(step, ApplicationNudge.STEP_RECRUITERS)
        payload = self._posted(client)
        self.assertIn(f"<@&{ROLE_ID}>", payload["content"])
        self.assertIn("No recruiter has replied", payload["content"])
        self.assertEqual(
            payload["allowed_mentions"], {"parse": [], "roles": ["777"]}
        )
        client.create_message.assert_called_once()
        self.assertEqual(
            client.create_message.call_args.kwargs["channel_id"], THREAD_ID
        )

    def test_no_reply_waits_before_24_hours(self):
        self.application = self._apply(hours_ago=23)
        step, client = self._run([])
        self.assertIsNone(step)
        client.create_message.assert_not_called()

    def test_applicant_waiting_mid_conversation_waits_48_hours(self):
        messages = [
            _message(APPLICANT_ID, self._ago(30)),
            _message(RECRUITER_ID, self._ago(60)),
        ]
        step = self._step(messages)
        self.assertIsNone(step)

        step, client = self._run(messages, now=self.now + timedelta(hours=19))
        self.assertEqual(step, ApplicationNudge.STEP_RECRUITERS)
        self.assertIn(
            "waiting for a recruiter", self._posted(client)["content"]
        )

    def test_recruiters_pinged_again_48_hours_after_first_nudge(self):
        quiet_since = self._ago(97)
        messages = [
            _message(APPLICANT_ID, quiet_since),
            _message(RECRUITER_ID, self._ago(98)),
        ]
        self._sent(ApplicationNudge.STEP_RECRUITERS, quiet_since, 47)
        step = self._step(messages)
        self.assertIsNone(step)

        ApplicationNudge.objects.filter(application=self.application).update(
            created_at=self._ago(49)
        )
        step, client = self._run(messages)
        self.assertEqual(step, ApplicationNudge.STEP_RECRUITERS_AGAIN)
        self.assertIn("has waited 4 days", self._posted(client)["content"])

    def test_no_third_recruiter_nudge(self):
        quiet_since = self._ago(200)
        self.application = self._apply(hours_ago=300)
        messages = [_message(APPLICANT_ID, quiet_since)]
        self._sent(ApplicationNudge.STEP_RECRUITERS, quiet_since, 150)
        self._sent(ApplicationNudge.STEP_RECRUITERS_AGAIN, quiet_since, 100)
        step, client = self._run(messages)
        self.assertIsNone(step)
        client.create_message.assert_not_called()

    def test_recruiter_last_pings_applicant_after_48_hours(self):
        messages = [
            _message(RECRUITER_ID, self._ago(49)),
            _message(APPLICANT_ID, self._ago(80)),
        ]
        step, client = self._run(messages)
        self.assertEqual(step, ApplicationNudge.STEP_APPLICANT)
        payload = self._posted(client)
        self.assertTrue(payload["content"].startswith(f"<@{APPLICANT_ID}>"))
        self.assertEqual(
            payload["allowed_mentions"], {"parse": [], "users": [APPLICANT_ID]}
        )

    def test_applicant_not_pinged_before_48_hours(self):
        step = self._step([_message(RECRUITER_ID, self._ago(47))])
        self.assertIsNone(step)

    def test_applicant_silent_5_days_after_nudge_is_closable(self):
        self.application = self._apply(hours_ago=400)
        quiet_since = self._ago(7 * 24 + 1)
        messages = [_message(RECRUITER_ID, quiet_since)]
        self._sent(ApplicationNudge.STEP_APPLICANT, quiet_since, 4 * 24)
        step = self._step(messages)
        self.assertIsNone(step)

        ApplicationNudge.objects.filter(application=self.application).update(
            created_at=self._ago(5 * 24 + 1)
        )
        step, client = self._run(messages)
        self.assertEqual(step, ApplicationNudge.STEP_CLOSABLE)
        payload = self._posted(client)
        self.assertIn(f"<@&{ROLE_ID}>", payload["content"])
        self.assertIn("can be closed", payload["content"])

    def test_closable_is_the_last_step(self):
        quiet_since = self._ago(20 * 24)
        self.application = self._apply(hours_ago=30 * 24)
        messages = [_message(RECRUITER_ID, quiet_since)]
        self._sent(ApplicationNudge.STEP_APPLICANT, quiet_since, 18 * 24)
        self._sent(ApplicationNudge.STEP_CLOSABLE, quiet_since, 10 * 24)
        step, client = self._run(messages)
        self.assertIsNone(step)
        client.create_message.assert_not_called()

    def test_same_stall_is_never_nudged_twice(self):
        messages = [_message(RECRUITER_ID, self._ago(60))]
        first = self._step(messages)
        second, client = self._run(messages)
        self.assertEqual(first, ApplicationNudge.STEP_APPLICANT)
        self.assertIsNone(second)
        client.create_message.assert_not_called()
        self.assertEqual(
            ApplicationNudge.objects.filter(
                application=self.application
            ).count(),
            1,
        )

    def test_new_message_starts_a_new_quiet_stretch(self):
        old = self._ago(99)
        self._sent(ApplicationNudge.STEP_APPLICANT, old, 50)
        messages = [
            _message(RECRUITER_ID, self._ago(49)),
            _message(RECRUITER_ID, old),
        ]
        step = self._step(messages)
        self.assertEqual(step, ApplicationNudge.STEP_APPLICANT)
        self.assertEqual(
            ApplicationNudge.objects.filter(
                application=self.application,
                step=ApplicationNudge.STEP_APPLICANT,
            ).count(),
            2,
        )

    def test_bot_and_system_messages_do_not_reset_the_timer(self):
        messages = [
            _message(BOT_ID, self._ago(1), bot=True),
            _message(RECRUITER_ID, self._ago(2), kind=7),
            _message(RECRUITER_ID, self._ago(50)),
        ]
        step = self._step(messages)
        self.assertEqual(step, ApplicationNudge.STEP_APPLICANT)

    def test_transfer_restarts_the_recruiter_clock(self):
        self.application.transferred_at = self._ago(10)
        self.application.save()
        messages = [_message(RECRUITER_ID, self._ago(60))]
        step = self._step(messages)
        self.assertIsNone(step)

        step, client = self._run(messages, now=self.now + timedelta(hours=15))
        self.assertEqual(step, ApplicationNudge.STEP_RECRUITERS)
        self.assertIn(
            "No recruiter has replied", self._posted(client)["content"]
        )

    def test_ended_pause_restarts_the_quiet_clock(self):
        self.application.nudges_paused_until = self._ago(10)
        self.application.save()
        messages = [_message(RECRUITER_ID, self._ago(90))]
        step = self._step(messages)
        self.assertIsNone(step)

        step = self._step(messages, now=self.now + timedelta(hours=39))
        self.assertEqual(step, ApplicationNudge.STEP_APPLICANT)

    def test_locked_thread_is_left_alone(self):
        step, client = self._run(
            [_message(RECRUITER_ID, self._ago(60))], locked=True
        )
        self.assertIsNone(step)
        client.get_messages.assert_not_called()
        client.create_message.assert_not_called()

    def test_failed_post_keeps_the_step_claimed(self):
        client = _client([_message(RECRUITER_ID, self._ago(60))])
        client.create_message.side_effect = RuntimeError("timed out")
        with self.assertRaises(RuntimeError):
            nudge_application(self.application, client, self.now)
        second = self._step([_message(RECRUITER_ID, self._ago(60))])
        self.assertIsNone(second)
        self.assertEqual(
            ApplicationNudge.objects.filter(
                application=self.application
            ).count(),
            1,
        )

    def test_deleted_thread_is_skipped_without_error(self):
        client = _client([])
        response = MagicMock(status_code=404)
        client.get_channel.side_effect = requests.HTTPError(response=response)
        step = nudge_application(self.application, client, self.now)
        self.assertIsNone(step)
        client.get_messages.assert_not_called()
        client.create_message.assert_not_called()

    def test_applicant_without_discord_is_skipped(self):
        other = User.objects.create(username="no-discord")
        self.application = EveCorporationApplication.objects.create(
            user=other,
            corporation_id=123,
            description="hi",
            discord_thread_id=THREAD_ID,
        )
        step, client = self._run([_message(RECRUITER_ID, self._ago(60))])
        self.assertIsNone(step)
        client.get_messages.assert_not_called()


class NudgeCandidatesTest(TestCase):
    def setUp(self):
        super().setUp()
        DiscordUser.objects.create(
            id=int(APPLICANT_ID), discord_tag="applicant", user=self.user
        )

    def _apply(self, **fields):
        fields.setdefault("discord_thread_id", THREAD_ID)
        fields.setdefault("corporation_id", 123)
        return EveCorporationApplication.objects.create(
            user=self.user, description="hi", **fields
        )

    def test_closed_and_threadless_applications_are_skipped(self):
        pending = self._apply()
        self._apply(status="accepted")
        self._apply(status="rejected")
        self._apply(discord_thread_id=None)
        self.assertEqual(list(nudge_candidates()), [pending])

    def test_paused_application_is_skipped_until_the_date(self):
        now = timezone.now()
        paused = self._apply(nudges_paused_until=now + timedelta(days=3))
        ended = self._apply(nudges_paused_until=now - timedelta(hours=1))
        candidates = list(nudge_candidates())
        self.assertNotIn(paused, candidates)
        self.assertIn(ended, candidates)

    def test_applicant_who_joined_in_game_is_skipped(self):
        application = self._apply()
        character = EveCharacter.objects.create(
            character_id=4321,
            character_name="Joiner",
            user=self.user,
            corporation_id=123,
        )
        EveCharacterCorporationHistory.objects.create(
            character=character,
            record_id=1,
            corporation_id=123,
            start_date=timezone.now() + timedelta(minutes=5),
        )
        self.assertNotIn(application, list(nudge_candidates()))

    @patch("applications.nudges.DiscordClient", MagicMock())
    @patch("applications.nudges.nudge_application")
    def test_one_failing_thread_does_not_stop_the_rest(self, nudge_mock):
        first = self._apply()
        second = self._apply(discord_thread_id=THREAD_ID + 1)
        nudge_mock.side_effect = [
            RuntimeError("boom"),
            ApplicationNudge.STEP_APPLICANT,
        ]
        nudge_stalled_applications_task()
        checked = [call.args[0] for call in nudge_mock.call_args_list]
        self.assertEqual(checked, [first, second])
