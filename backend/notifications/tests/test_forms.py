"""Forms on Discord notification deliveries (ask_form)."""

import json
from unittest.mock import MagicMock, patch

from django.contrib.admin.sites import site
from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from app.testing import make_token
from discord.models import DiscordUser
from notifications.channels import send_channel
from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationDeliveryStatus,
    NotificationFormResponse,
)
from notifications.registry import NotificationType
from notifications.service import _render_payload
from users.test_service_account import grant_service_account

CEO_DISCORD = 111222333
QUESTIONS = [
    {"label": "Are they helpful?", "description": ""},
    {"label": "What would you change?", "description": "Anything"},
]


class RenderTestCase(SimpleTestCase):
    def test_only_form_types_are_stamped(self):
        asks = NotificationType(
            key="t.form", feature="tasks", label="x", ask_form=True
        )
        plain = NotificationType(key="t.plain", feature="tasks", label="x")
        self.assertTrue(_render_payload(asks, {"body": "b"})["ask_form"])
        self.assertNotIn("ask_form", _render_payload(plain, {"body": "b"}))


class FormTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ceo")
        DiscordUser.objects.create(
            id=CEO_DISCORD, discord_tag="ceo#0001", user=self.user
        )
        self.bot = User.objects.create_user("bot", is_staff=True)
        grant_service_account(self.bot)
        self.delivery = self.deliver(
            {"title": "Leads", "ask_form": True, "form": QUESTIONS}
        )

    def deliver(self, payload):
        return NotificationDelivery.objects.create(
            user=self.user,
            notification_type="agent.feedback_form",
            channel=NotificationChannel.DISCORD,
            payload=payload,
            status=NotificationDeliveryStatus.SENT,
        )

    def request(self, method, delivery_id=None, user=None, **kwargs):
        return getattr(self.client, method)(
            f"/api/notifications/deliveries/"
            f"{delivery_id or self.delivery.id}/form",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user or self.bot)}",
            **kwargs,
        )

    def load(self, discord_user_id=CEO_DISCORD, **kwargs):
        return self.request(
            "get", data={"discord_user_id": discord_user_id}, **kwargs
        )

    def save(self, answers, discord_user_id=CEO_DISCORD, **kwargs):
        return self.request(
            "post",
            data=json.dumps(
                {"discord_user_id": discord_user_id, "answers": answers}
            ),
            content_type="application/json",
            **kwargs,
        )

    def test_dm_gets_answer_instead_of_mark_as_read(self):
        with patch(
            "notifications.channels.acquire", return_value=(True, 0.0)
        ), patch("notifications.channels.DiscordClient") as client:
            response = MagicMock()
            response.json.return_value = {"channel_id": "1", "id": "2"}
            client.return_value.send_dm.return_value = response
            send_channel(
                NotificationChannel.DISCORD,
                self.user,
                {"body": "hi", "ask_form": True, "form": QUESTIONS},
                delivery_id=9,
            )
        sent = client.return_value.send_dm.call_args.kwargs["payload"]
        self.assertEqual(
            [
                (b["label"], b["custom_id"])
                for row in sent["components"]
                for b in row["components"]
            ],
            [("Answer", "notif_form:9")],
        )

    def test_loads_the_questions(self):
        response = self.load()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            response.json(),
            {
                "delivery_id": self.delivery.id,
                "title": "Leads",
                "questions": [{**q, "answer": ""} for q in QUESTIONS],
            },
        )

    def test_saves_and_replaces_the_answers(self):
        response = self.save([" Yes ", ""])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            [q["answer"] for q in self.load().json()["questions"]],
            ["Yes", ""],
        )
        self.save(["", "Fewer"])
        saved = NotificationFormResponse.objects.get()
        self.assertEqual(saved.answers, ["", "Fewer"])
        self.assertEqual(saved.user, self.user)

    def test_empty_form_is_refused(self):
        response = self.save(["", "  "])
        self.assertEqual(response.status_code, 400)
        self.assertIn("at least one", response.json()["detail"])
        self.assertFalse(NotificationFormResponse.objects.exists())

    def test_answers_must_match_the_questions(self):
        self.assertEqual(self.save(["only one"]).status_code, 400)
        self.assertFalse(NotificationFormResponse.objects.exists())

    def test_long_answer_is_refused(self):
        self.assertIn(self.save(["x" * 1001, ""]).status_code, (400, 422))

    def test_someone_elses_form_is_refused(self):
        other = User.objects.create_user("other")
        DiscordUser.objects.create(
            id=999888777, discord_tag="other#0001", user=other
        )
        self.assertEqual(self.load(999888777).status_code, 403)
        self.assertEqual(self.save(["a", "b"], 999888777).status_code, 403)

    def test_a_pilot_cant_open_or_answer_for_another(self):
        stranger = User.objects.create_user("stranger")
        self.assertEqual(self.load(user=stranger).status_code, 403)
        self.assertEqual(self.save(["a", "b"], user=stranger).status_code, 403)

    def test_unknown_message_or_one_without_a_form(self):
        plain = self.deliver({"body": "hi"})
        for delivery_id in (999999, plain.id):
            self.assertEqual(
                self.load(delivery_id=delivery_id).status_code, 404
            )
            self.assertEqual(
                self.save(["a"], delivery_id=delivery_id).status_code, 404
            )

    def test_admin_shows_each_question_with_its_answer(self):
        self.save(["Yes", ""])
        admin = site.get_model_admin(NotificationFormResponse)
        saved = NotificationFormResponse.objects.get()
        self.assertEqual(admin.form_title(saved), "Leads")
        self.assertEqual(
            admin.questions_and_answers(saved),
            "Are they helpful?\nYes\n\nWhat would you change?\n(skipped)",
        )

    def test_a_refused_resubmission_keeps_the_answers(self):
        self.save(["Yes", ""])
        self.assertEqual(self.save(["", ""]).status_code, 400)
        self.assertEqual(
            NotificationFormResponse.objects.get().answers, ["Yes", ""]
        )

    def test_the_recipient_can_answer_with_their_own_token(self):
        self.assertEqual(
            self.save(["Yes", ""], user=self.user).status_code, 200
        )

    def test_signed_out_is_refused(self):
        response = self.client.get(
            f"/api/notifications/deliveries/{self.delivery.id}/form",
            {"discord_user_id": CEO_DISCORD},
        )
        self.assertEqual(response.status_code, 401)
