"""Was this helpful? on Discord notification deliveries."""

import json
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.test import Client, SimpleTestCase, TestCase

from app.testing import make_token
from users.test_service_account import grant_service_account
from discord.models import DiscordUser
from notifications.channels import send_channel
from notifications.discord_buttons import (
    helpful_custom_id,
    mark_as_read_components,
    with_helpful_button,
    yes_no_components,
)
from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationDeliveryStatus,
    NotificationFeedback,
)
from notifications.registry import NotificationType
from notifications.service import _render_payload

BASE = "/api/notifications"


def _button(label):
    return {"type": 2, "style": 2, "label": label, "custom_id": label}


class HelpfulButtonTestCase(SimpleTestCase):
    def test_custom_id(self):
        self.assertEqual(helpful_custom_id(42), "notif_helpful:42")

    def test_joins_mark_as_read(self):
        rows = with_helpful_button(mark_as_read_components(7), 7)
        self.assertEqual(len(rows), 1)
        labels = [b["label"] for b in rows[0]["components"]]
        self.assertEqual(labels, ["Mark as read", "Was this helpful?"])
        self.assertEqual(
            rows[0]["components"][1]["custom_id"], "notif_helpful:7"
        )

    def test_no_components_gets_a_row(self):
        rows = with_helpful_button([], 3)
        self.assertEqual(
            rows[0]["components"][0]["custom_id"], "notif_helpful:3"
        )

    def test_full_row_gets_a_new_row(self):
        full = [{"type": 1, "components": [_button(str(i)) for i in range(5)]}]
        rows = with_helpful_button(full, 3)
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(full[0]["components"]), 5, "input not changed")

    def test_select_row_is_left_alone(self):
        select = {"type": 1, "components": [{"type": 3, "custom_id": "s"}]}
        rows = with_helpful_button([select], 3)
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            rows[0]["components"], [{"type": 3, "custom_id": "s"}]
        )

    def test_five_full_rows_stay_unchanged(self):
        full = [
            {"type": 1, "components": [_button(f"{r}{i}") for i in range(5)]}
            for r in range(5)
        ]
        self.assertEqual(with_helpful_button(full, 3), full)


class YesNoButtonsTestCase(SimpleTestCase):
    def test_yes_then_no_with_the_delivery_id(self):
        row = yes_no_components(42)[0]["components"]
        self.assertEqual([b["label"] for b in row], ["Yes", "No"])
        self.assertEqual(
            [b["custom_id"] for b in row], ["notif_yes:42", "notif_no:42"]
        )
        self.assertEqual([b["style"] for b in row], [3, 4])


class RenderTestCase(SimpleTestCase):
    def test_only_yes_no_types_are_stamped(self):
        asks = NotificationType(
            key="t.yn", feature="tasks", label="x", ask_yes_no=True
        )
        plain = NotificationType(key="t.plain", feature="tasks", label="x")
        self.assertTrue(_render_payload(asks, {"body": "b"})["ask_yes_no"])
        self.assertNotIn("ask_yes_no", _render_payload(plain, {"body": "b"}))

    def test_only_types_that_ask_are_stamped(self):
        asks = NotificationType(
            key="t.asks", feature="tasks", label="x", ask_helpful=True
        )
        plain = NotificationType(key="t.plain", feature="tasks", label="x")
        self.assertTrue(_render_payload(asks, {"body": "b"})["ask_helpful"])
        self.assertNotIn("ask_helpful", _render_payload(plain, {"body": "b"}))


class SendTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("dmuser", password="x")
        DiscordUser.objects.create(
            id=555666777, discord_tag="dmuser#0001", user=self.user
        )

    def _send(self, payload):
        with patch(
            "notifications.channels.acquire", return_value=(True, 0.0)
        ), patch("notifications.channels.DiscordClient") as client:
            response = MagicMock()
            response.json.return_value = {"channel_id": "1", "id": "2"}
            client.return_value.send_dm.return_value = response
            send_channel(
                NotificationChannel.DISCORD, self.user, payload, delivery_id=9
            )
        return client.return_value.send_dm.call_args.kwargs["payload"]

    def test_asking_delivery_gets_the_button(self):
        sent = self._send({"body": "hi", "ask_helpful": True})
        labels = [b["label"] for b in sent["components"][0]["components"]]
        self.assertEqual(labels, ["Mark as read", "Was this helpful?"])

    def test_with_the_types_own_buttons(self):
        own = [{"type": 1, "components": [_button("Open")]}]
        sent = self._send(
            {"body": "hi", "ask_helpful": True, "discord_components": own}
        )
        labels = [b["label"] for b in sent["components"][0]["components"]]
        self.assertEqual(labels, ["Open", "Was this helpful?"])

    def test_question_gets_yes_and_no_instead_of_mark_as_read(self):
        sent = self._send({"body": "May we?", "ask_yes_no": True})
        self.assertEqual(len(sent["components"]), 1)
        labels = [b["label"] for b in sent["components"][0]["components"]]
        self.assertEqual(labels, ["Yes", "No"])
        self.assertNotIn("Mark as read", json.dumps(sent))

    def test_other_deliveries_are_unchanged(self):
        sent = self._send({"body": "hi"})
        self.assertNotIn("Was this helpful?", json.dumps(sent))
        self.assertNotIn("notif_yes:", json.dumps(sent))


class FeedbackApiTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user("ceo", password="x")
        DiscordUser.objects.create(
            id=111222333, discord_tag="ceo#0001", user=self.user
        )
        self.bot = User.objects.create_user("bot", password="x", is_staff=True)
        grant_service_account(self.bot)
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {make_token(self.bot)}"}
        self.delivery = NotificationDelivery.objects.create(
            user=self.user,
            notification_type="recruitment.lead",
            channel=NotificationChannel.DISCORD,
            payload={"body": "lead"},
            status=NotificationDeliveryStatus.SENT,
        )
        self.url = f"{BASE}/deliveries/{self.delivery.id}/feedback"

    def post(self, body, auth=None):
        return self.client.post(
            self.url,
            data=json.dumps(body),
            content_type="application/json",
            **(auth or self.auth),
        )

    def test_saves_and_updates_the_answer(self):
        response = self.post(
            {"discord_user_id": 111222333, "helpful": True, "comment": " ok "}
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["comment"], "ok")
        self.post(
            {"discord_user_id": 111222333, "helpful": False, "comment": "no"}
        )
        feedback = NotificationFeedback.objects.get()
        self.assertFalse(feedback.helpful)
        self.assertEqual(feedback.comment, "no")
        self.assertEqual(feedback.notification_type, "recruitment.lead")
        self.assertEqual(feedback.user, self.user)
        self.delivery.refresh_from_db()
        self.assertEqual(
            self.delivery.status,
            NotificationDeliveryStatus.SENT,
            "answering doesn't mark it read",
        )

    def test_someone_elses_delivery_is_refused(self):
        other = User.objects.create_user("other", password="x")
        DiscordUser.objects.create(
            id=999888777, discord_tag="other#0001", user=other
        )
        response = self.post({"discord_user_id": 999888777, "helpful": True})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(NotificationFeedback.objects.exists())

    def test_a_pilot_cant_answer_for_another(self):
        stranger = User.objects.create_user("stranger", password="x")
        auth = {"HTTP_AUTHORIZATION": f"Bearer {make_token(stranger)}"}
        response = self.post(
            {"discord_user_id": 111222333, "helpful": True}, auth=auth
        )
        self.assertEqual(response.status_code, 403)

    def test_unknown_delivery(self):
        self.url = f"{BASE}/deliveries/999999/feedback"
        response = self.post({"discord_user_id": 111222333, "helpful": True})
        self.assertEqual(response.status_code, 404)

    def test_comment_is_bounded(self):
        response = self.post(
            {
                "discord_user_id": 111222333,
                "helpful": True,
                "comment": "x" * 501,
            }
        )
        self.assertIn(response.status_code, (400, 422))
