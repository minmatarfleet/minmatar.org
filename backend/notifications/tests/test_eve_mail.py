"""EVE mail to characters nobody on the site owns (notifications.eve_mail)."""

from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from celery.exceptions import Retry
from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from eveonline.models import EveCharacter
from notifications import eve_mail, registry
from notifications.channels import ChannelSendError, EveMailRefused
from notifications.models import CharacterMail, NotificationChannel
from notifications.registry import NotificationType
from notifications.tasks import deliver_character_mail

SEND = "notifications.channels.send_eve_mail_to_character"
KEY = "test.mail:1"


def _render(ctx):
    return {"title": "Hello", "body": f"About {ctx['thing']}"}


def _context(character_id, stored):  # pylint: disable=unused-argument
    return None if stored.get("gone") else {"thing": "fresh"}


TYPES = {
    "test.mail": NotificationType(
        key="test.mail", feature="test", label="Test", render=_render
    ),
    "test.late": NotificationType(
        key="test.late",
        feature="test",
        label="Late",
        render=_render,
        mail_context=_context,
    ),
    "test.discord": NotificationType(
        key="test.discord",
        feature="test",
        label="Discord only",
        channels=(NotificationChannel.DISCORD,),
        render=_render,
    ),
}


class CharacterMailTestCase(TestCase):
    def setUp(self):
        types = patch.dict(
            registry._REGISTRY, TYPES  # pylint: disable=protected-access
        )
        types.start()
        self.addCleanup(types.stop)
        send = patch(SEND)
        self.send = send.start()
        self.addCleanup(send.stop)

    def _mail(self, type_key="test.mail", context=None, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            return eve_mail.mail_character(
                99,
                type_key,
                context or {"thing": "<b>x</b>"},
                key=KEY,
                **kwargs,
            )

    def _age(self, **ago):
        at = timezone.now() - timedelta(**ago)
        CharacterMail.objects.update(queued_at=at, sent_at=at)

    def _state(self):
        return eve_mail.states([KEY])[KEY]

    def test_it_is_sent_once_and_the_page_can_say_when(self):
        self.assertEqual(eve_mail.states([KEY]), {})
        self.assertTrue(self._mail())
        # Without an eve_mail_body the plain body is used, escaped.
        self.send.assert_called_once_with(
            99, "Hello", "About &lt;b&gt;x&lt;/b&gt;"
        )
        self.assertIsNotNone(self._state().mailed_at)
        self.assertFalse(self._state().sending)
        self.assertTrue(eve_mail.was_mailed(KEY))
        self._age(days=30)
        self.assertFalse(self._mail())
        self.send.assert_called_once()

    def test_again_sends_it_at_most_once_an_hour(self):
        self._mail()
        self.assertFalse(self._mail(again=True))
        self._age(hours=2)
        self.assertTrue(self._mail(again=True))
        self.assertEqual(self.send.call_count, 2)

    def test_two_asking_at_once_queue_one(self):
        self._mail()
        self._age(hours=2)
        stale = CharacterMail.objects.get()
        with patch.object(deliver_character_mail, "delay") as delay:
            self.assertTrue(self._mail(again=True))
            with patch.object(
                CharacterMail.objects,
                "get_or_create",
                return_value=(stale, False),
            ):
                self.assertFalse(self._mail(again=True))
        delay.assert_called_once()

    def test_what_it_says_is_looked_up_as_it_is_sent(self):
        self._mail("test.late", {"id": 1})
        self.assertEqual(self.send.call_args.args[2], "About fresh")

    def test_one_no_longer_wanted_is_dropped_and_may_go_out_later(self):
        self._mail("test.late", {"gone": True})
        self.send.assert_not_called()
        self.assertFalse(CharacterMail.objects.exists())
        self.assertTrue(self._mail("test.late", {"id": 1}))
        self.send.assert_called_once()

    def test_someone_who_signed_in_since_is_not_mailed(self):
        EveCharacter.objects.create(
            character_id=99,
            character_name="P",
            user=User.objects.create(username="p"),
        )
        self._mail()
        self.send.assert_not_called()

    def test_a_refusal_says_why_and_can_be_tried_again(self):
        self.send.side_effect = EveMailRefused("CSPA")
        self._mail()
        self.assertEqual(self._state().error, eve_mail.REFUSED)
        self.assertFalse(eve_mail.was_mailed(KEY))
        self.send.side_effect = None
        self.assertTrue(self._mail())
        self.assertIsNone(self._state().error)

    def test_a_mail_esi_rejects_is_not_tried_again(self):
        self.send.side_effect = ChannelSendError("400", retryable=False)
        self._mail()
        self.send.assert_called_once()
        self.assertEqual(self._state().error, eve_mail.FAILED)

    def test_a_failing_mail_is_tried_again_then_given_up(self):
        with patch.object(deliver_character_mail, "delay"):
            self._mail()
        pk = CharacterMail.objects.get().pk
        self.send.side_effect = ChannelSendError("busy", retry_after=90)
        task = deliver_character_mail
        with patch.object(task, "retry", side_effect=Retry) as retry:
            with self.assertRaises(Retry):
                task(pk)
            # EVE's own wait wins over the shorter backoff.
            self.assertEqual(retry.call_args.kwargs["countdown"], 90)
            self.assertTrue(self._state().sending)
            task.push_request(retries=task.max_retries)
            try:
                self.assertEqual(task.run(pk), "failed")
            finally:
                task.pop_request()
        self.assertEqual(self._state().error, eve_mail.FAILED)

    def test_a_bug_in_a_feature_is_reported_and_shown(self):
        with patch.object(deliver_character_mail, "delay"):
            self._mail(context={"wrong": 1})
        with self.assertRaises(KeyError):
            deliver_character_mail(CharacterMail.objects.get().pk)
        self.assertEqual(self._state().error, eve_mail.FAILED)

    def test_the_action_goes_through_when_the_queue_is_down(self):
        with patch.object(
            deliver_character_mail, "delay", side_effect=ConnectionError
        ):
            self.assertTrue(self._mail())
        self.assertEqual(self._state().error, eve_mail.FAILED)

    def test_a_type_without_eve_mail_is_refused(self):
        with self.assertRaises(ValueError):
            self._mail("test.discord")


class MailTextTestCase(SimpleTestCase):
    def test_text_and_links_are_escaped(self):
        self.assertEqual(eve_mail.text("<a>"), "&lt;a&gt;")
        self.assertEqual(
            eve_mail.link('https://x/?a=1&b="', "<b>"),
            '<a href="https://x/?a=1&amp;b=&quot;">&lt;b&gt;</a>',
        )

    def test_body_leaves_out_empty_paragraphs(self):
        body = eve_mail.body(["One", "", "Two"])
        self.assertTrue(body.startswith("One<br><br>Two<br><br>Fly safe"))

    def test_the_link_signs_in_then_adds_the_character_then_opens_it(self):
        sign_in = urlsplit(eve_mail.sign_in_url("/fleets/1/?a=b"))
        self.assertEqual(sign_in.path, "/redirects/auth_init")
        add = urlsplit(parse_qs(sign_in.query)["redirect_url"][0])
        self.assertEqual(add.path, "/redirects/add_character_init")
        self.assertEqual(parse_qs(add.query)["redirect"], ["/fleets/1/?a=b"])
