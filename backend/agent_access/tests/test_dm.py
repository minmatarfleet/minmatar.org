"""send_direct_message and find_corporation_ceo on the Discord MCP."""

import json
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db.models import signals
from django.test import TestCase

from agent_access.keys import create_key
from agent_access.models import (
    AgentDiscordCall,
    AgentDiscordSettings,
    AgentKey,
)
from discord.models import DiscordUser
from eveonline.constants import (
    MINMATAR_FLEET_ALLIANCE_ID,
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationPreference,
)
from notifications.feedback import save_feedback
from notifications.forms import save_form

URL = "/api/agent/discord/mcp"
CEO_DISCORD = 400000000000000001
UNLINKED_DISCORD = "400000000000000002"


class DmTestCase(TestCase):
    def setUp(self):
        for uid in (
            "populate_eve_character_public_data",
            "populate_eve_character_private_data",
        ):
            signals.post_save.disconnect(sender=EveCharacter, dispatch_uid=uid)
        self.officer = User.objects.create_user("officer")
        self.key, self.raw = create_key(
            "test", created_by=self.officer, can_send_dms=True
        )
        self.ceo = User.objects.create_user("ceo_user")
        DiscordUser.objects.create(
            id=CEO_DISCORD, discord_tag="ceo#0001", user=self.ceo
        )

    def call(self, name, **arguments):
        response = self.client.post(
            URL,
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": arguments},
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.raw}",
        )
        self.assertEqual(response.status_code, 200)
        return response.json()["result"]

    def ok(self, name, **arguments) -> dict:
        result = self.call(name, **arguments)
        self.assertFalse(result["isError"], result)
        return result["structuredContent"]

    def refused(self, name, **arguments) -> str:
        result = self.call(name, **arguments)
        self.assertTrue(result["isError"], result)
        return result["content"][0]["text"]

    def send(self, **extra):
        return {
            "user_id": str(CEO_DISCORD),
            "content": "New lead\n```\nreply\n```",
            **extra,
        }


class SendDirectMessageTests(DmTestCase):
    def test_sends_through_notifications(self):
        result = self.ok(
            "send_direct_message",
            **self.send(title="New lead", kind="recruitment_lead"),
        )
        self.assertEqual(result["status"], "pending")
        self.assertEqual(result["recipient"], "ceo_user")
        delivery = NotificationDelivery.objects.get(id=result["delivery_id"])
        self.assertEqual(delivery.user, self.ceo)
        self.assertEqual(delivery.notification_type, "recruitment.lead")
        self.assertEqual(delivery.channel, NotificationChannel.DISCORD)
        self.assertTrue(delivery.payload["ask_helpful"])
        message = delivery.payload["discord_message"]
        self.assertIn("```\nreply\n```", message)
        self.assertTrue(
            message.endswith("-# Sent by the alliance assistant for officer")
        )
        call = AgentDiscordCall.objects.get(tool="send_direct_message")
        self.assertTrue(call.is_write and call.ok)
        self.assertEqual(call.arguments["user_id"], str(CEO_DISCORD))

    def test_plain_message_has_no_feedback_button(self):
        result = self.ok("send_direct_message", **self.send())
        delivery = NotificationDelivery.objects.get(id=result["delivery_id"])
        self.assertEqual(delivery.notification_type, "agent.direct_message")
        self.assertNotIn("ask_helpful", delivery.payload)

    def test_footer_falls_back_to_the_key_name(self):
        AgentKey.objects.filter(pk=self.key.pk).update(created_by=None)
        result = self.ok("send_direct_message", **self.send())
        delivery = NotificationDelivery.objects.get(id=result["delivery_id"])
        self.assertTrue(
            delivery.payload["discord_message"].endswith("assistant for test")
        )

    def test_same_dedupe_key_is_sent_once(self):
        thread = "https://www.reddit.com/r/evejobs/comments/1abc234/x/"
        first = self.ok("send_direct_message", **self.send(dedupe_key=thread))
        again = self.ok("send_direct_message", **self.send(dedupe_key=thread))
        self.assertEqual(again["status"], "already_sent")
        self.assertEqual(again["delivery_id"], first["delivery_id"])
        self.assertEqual(NotificationDelivery.objects.count(), 1)
        key = NotificationDelivery.objects.get().idempotency_key
        self.assertTrue(key.startswith("agent_dm:message:"))
        self.assertLess(len(key), 80)

    def test_key_without_dm_access(self):
        AgentKey.objects.filter(pk=self.key.pk).update(can_send_dms=False)
        error = self.refused("send_direct_message", **self.send())
        self.assertIn("may not send direct messages", error)
        self.assertFalse(NotificationDelivery.objects.exists())

    def test_read_only_key(self):
        AgentKey.objects.filter(pk=self.key.pk).update(can_write=False)
        self.assertIn(
            "read-only", self.refused("send_direct_message", **self.send())
        )

    def test_writes_switched_off(self):
        AgentDiscordSettings.objects.update_or_create(
            pk=1, defaults={"writes_enabled": False}
        )
        self.assertIn(
            "switched off", self.refused("send_direct_message", **self.send())
        )

    def test_unlinked_recipient(self):
        error = self.refused(
            "send_direct_message", **self.send(user_id=UNLINKED_DISCORD)
        )
        self.assertIn("hasn't linked Discord", error)

    def test_recipient_turned_it_off(self):
        NotificationPreference.objects.create(
            user=self.ceo,
            notification_type="recruitment.lead",
            channel=NotificationChannel.DISCORD,
            enabled=False,
        )
        error = self.refused(
            "send_direct_message", **self.send(kind="recruitment_lead")
        )
        self.assertIn("turned these messages off", error)
        self.assertFalse(NotificationDelivery.objects.exists())

    def test_daily_limit(self):
        AgentDiscordSettings.objects.update_or_create(
            pk=1, defaults={"dms_per_day": 1}
        )
        thread = "https://www.reddit.com/r/evejobs/comments/1abc234/x/"
        self.ok("send_direct_message", **self.send(dedupe_key=thread))
        self.assertIn(
            "Daily direct message limit",
            self.refused("send_direct_message", **self.send()),
        )
        again = self.ok("send_direct_message", **self.send(dedupe_key=thread))
        self.assertEqual(
            again["status"],
            "already_sent",
            "a repeat is answered at the limit",
        )

    def test_repeats_dont_use_the_quota(self):
        AgentDiscordSettings.objects.update_or_create(
            pk=1, defaults={"dms_per_day": 1}
        )
        thread = "https://www.reddit.com/r/evejobs/comments/1abc234/x/"
        self.ok("send_direct_message", **self.send(dedupe_key=thread))
        self.ok("send_direct_message", **self.send(dedupe_key=thread))
        other = User.objects.create_user("other_ceo")
        DiscordUser.objects.create(
            id=400000000000000003, discord_tag="o#0001", user=other
        )
        self.assertIn(
            "Daily direct message limit",
            self.refused(
                "send_direct_message",
                **self.send(user_id="400000000000000003"),
            ),
        )

    def test_bad_input(self):
        self.assertIn(
            "content",
            self.refused("send_direct_message", **self.send(content=" ")),
        )
        self.assertIn(
            "kind", self.refused("send_direct_message", **self.send(kind="x"))
        )


class FindCorporationCeoTests(DmTestCase):
    def setUp(self):
        super().setUp()
        fl33t = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID, name="Minmatar Fleet"
        )
        build = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID, name="BUILD"
        )
        ceo_character = EveCharacter.objects.create(
            character_id=2001, character_name="Soltech Ceo", user=self.ceo
        )
        unlinked = EveCharacter.objects.create(
            character_id=2002, character_name="Lone Ceo"
        )
        EveCorporation.objects.create(
            corporation_id=98000001,
            name="Soltech Armada",
            ticker="SLTAR",
            ceo=ceo_character,
            alliance=fl33t,
        )
        EveCorporation.objects.create(
            corporation_id=98000002,
            name="Minmatar Extraction Company",
            ticker="MEXC",
            ceo=unlinked,
            alliance=build,
        )
        EveCorporation.objects.create(
            corporation_id=98000003,
            name="Outsiders",
            ticker="OUT",
            ceo=unlinked,
        )

    def test_by_ticker_with_linked_ceo(self):
        result = self.ok("find_corporation_ceo", corporation="[sltar]")
        self.assertEqual(result["name"], "Soltech Armada")
        self.assertEqual(result["ceo_character_name"], "Soltech Ceo")
        self.assertTrue(result["linked"])
        self.assertEqual(result["discord_user_id"], str(CEO_DISCORD))

    def test_associate_with_unlinked_ceo(self):
        result = self.ok(
            "find_corporation_ceo", corporation="minmatar extraction company"
        )
        self.assertFalse(result["linked"])
        self.assertIsNone(result["discord_user_id"])

    def test_corporations_outside_the_alliances_are_refused(self):
        self.assertIn(
            "No FL33T or BUILD",
            self.refused("find_corporation_ceo", corporation="OUT"),
        )

    def test_ambiguous_match_lists_the_candidates(self):
        EveCorporation.objects.filter(corporation_id=98000002).update(
            ticker="SLTAR"
        )
        error = self.refused("find_corporation_ceo", corporation="SLTAR")
        self.assertIn("98000001", error)
        self.assertIn("98000002", error)

    def test_by_id(self):
        result = self.ok("find_corporation_ceo", corporation="98000001")
        self.assertEqual(result["ticker"], "SLTAR")


class DmAccessDefaultTests(TestCase):
    def test_every_new_key_may_send_dms(self):
        key, _ = create_key("plain")
        self.assertTrue(key.can_send_dms)

    def test_existing_keys_get_it_from_the_database_default(self):
        # AddField with db_default fills the column for keys already there,
        # and inserts from code that predates the column get it too.
        field = AgentKey._meta.get_field("can_send_dms")
        self.assertIs(field.db_default, True)


class AgentKeyDmsCommandTests(TestCase):
    def test_turns_dm_access_on_and_off(self):
        key, _ = create_key("cli")
        call_command("agent_key", "dms", key.key_prefix, stdout=StringIO())
        key.refresh_from_db()
        self.assertTrue(key.can_send_dms)
        call_command(
            "agent_key", "dms", key.key_prefix, "--off", stdout=StringIO()
        )
        key.refresh_from_db()
        self.assertFalse(key.can_send_dms)


class PermissionRequestTests(DmTestCase):
    def ask(self, **extra) -> int:
        result = self.ok(
            "send_direct_message",
            **self.send(
                content="May we post your clip on our YouTube?",
                kind="permission_request",
                **extra,
            ),
        )
        return result["delivery_id"]

    def answer(self, delivery_id: int, yes: bool, comment: str = ""):
        """What the bot does when the recipient clicks Yes or No."""
        bot, _ = User.objects.get_or_create(
            username="bot", defaults={"is_staff": True}
        )
        save_feedback(
            delivery_id,
            requester=bot,
            discord_user_id=CEO_DISCORD,
            helpful=yes,
            comment=comment,
        )

    def test_asks_with_yes_and_no(self):
        delivery = NotificationDelivery.objects.get(id=self.ask())
        self.assertEqual(
            delivery.notification_type, "agent.permission_request"
        )
        self.assertTrue(delivery.payload["ask_yes_no"])
        self.assertNotIn("ask_helpful", delivery.payload)
        self.assertEqual(delivery.payload["agent_key_id"], self.key.id)

    def test_unanswered(self):
        delivery_id = self.ask()
        result = self.ok("get_dm_answer", delivery_id=delivery_id)
        self.assertEqual(result["kind"], "permission_request")
        self.assertEqual(result["recipient"], "ceo_user")
        self.assertFalse(result["answered"])
        self.assertIsNone(result["answer"])
        call = AgentDiscordCall.objects.get(tool="get_dm_answer")
        self.assertFalse(call.is_write)

    def test_yes_then_changed_to_no(self):
        delivery_id = self.ask()
        self.answer(delivery_id, True)
        result = self.ok("get_dm_answer", delivery_id=str(delivery_id))
        self.assertTrue(result["answered"])
        self.assertEqual(result["answer"], "yes")
        self.assertIn("answered_at", result)
        self.answer(delivery_id, False)
        result = self.ok("get_dm_answer", delivery_id=delivery_id)
        self.assertEqual(result["answer"], "no")

    def test_helpful_answer_on_a_recruitment_lead(self):
        result = self.ok(
            "send_direct_message", **self.send(kind="recruitment_lead")
        )
        self.answer(result["delivery_id"], True, "good lead")
        result = self.ok("get_dm_answer", delivery_id=result["delivery_id"])
        self.assertEqual(result["question"], "Was this helpful?")
        self.assertEqual(result["answer"], "yes")
        self.assertEqual(result["comment"], "good lead")

    def test_plain_message_asks_nothing(self):
        result = self.ok("send_direct_message", **self.send())
        result = self.ok("get_dm_answer", delivery_id=result["delivery_id"])
        self.assertFalse(result["answered"])
        self.assertIsNone(result["question"])
        self.assertIn("permission_request", result["note"])

    def test_another_keys_dm_is_refused(self):
        delivery_id = self.ask()
        self.answer(delivery_id, True)
        _, other = create_key("other", created_by=self.officer)
        self.raw = other
        error = self.refused("get_dm_answer", delivery_id=delivery_id)
        self.assertIn("No direct message with that delivery_id", error)

    def test_other_notifications_are_refused(self):
        delivery = NotificationDelivery.objects.create(
            user=self.ceo,
            notification_type="community.status_changed",
            channel=NotificationChannel.DISCORD,
            payload={"agent_key_id": self.key.id},
        )
        error = self.refused("get_dm_answer", delivery_id=delivery.id)
        self.assertIn("No direct message with that delivery_id", error)

    def test_bad_delivery_id(self):
        for value in (0, -1, "abc", True):
            error = self.refused("get_dm_answer", delivery_id=value)
            self.assertIn("delivery_id is required", error)

    def test_counts_toward_the_daily_limit(self):
        AgentDiscordSettings.objects.update_or_create(
            pk=1, defaults={"dms_per_day": 1}
        )
        self.ask()
        error = self.refused(
            "send_direct_message",
            **self.send(kind="permission_request", content="Again?"),
        )
        self.assertIn("Daily direct message limit", error)


class FeedbackFormTests(DmTestCase):
    questions = [
        {"label": "Are the leads helpful?"},
        {"label": "What would you change?", "description": "Anything"},
    ]

    def ask(self) -> int:
        result = self.ok(
            "send_direct_message",
            **self.send(kind="feedback_form", questions=self.questions),
        )
        return result["delivery_id"]

    def test_sends_the_questions(self):
        delivery = NotificationDelivery.objects.get(id=self.ask())
        self.assertEqual(delivery.notification_type, "agent.feedback_form")
        self.assertTrue(delivery.payload["ask_form"])
        self.assertEqual(
            delivery.payload["form"],
            [
                {"label": "Are the leads helpful?", "description": ""},
                self.questions[1],
            ],
        )

    def test_reads_the_answers_back(self):
        delivery_id = self.ask()
        result = self.ok("get_dm_answer", delivery_id=delivery_id)
        self.assertFalse(result["answered"])
        self.assertIsNone(result["answered_at"])
        bot = User.objects.create_user("bot", is_staff=True)
        save_form(
            delivery_id,
            requester=bot,
            discord_user_id=CEO_DISCORD,
            answers=["Yes", ""],
        )
        result = self.ok("get_dm_answer", delivery_id=delivery_id)
        self.assertTrue(result["answered"])
        self.assertIsNotNone(result["answered_at"])
        self.assertEqual(
            result["answers"],
            [
                {"question": "Are the leads helpful?", "answer": "Yes"},
                {"question": "What would you change?", "answer": ""},
            ],
        )

    def test_bad_questions_are_refused(self):
        for questions in (
            None,
            [],
            "text",
            ["text"],
            [{}],
            [{"label": "x" * 46}],
            [{"label": "ok", "description": "x" * 101}],
            [{"label": "ok"}] * 6,
        ):
            self.refused(
                "send_direct_message",
                **self.send(kind="feedback_form", questions=questions),
            )
        self.assertFalse(NotificationDelivery.objects.exists())

    def test_questions_need_the_form_kind(self):
        error = self.refused(
            "send_direct_message", **self.send(questions=self.questions)
        )
        self.assertIn("feedback_form", error)

    def test_another_key_cant_read_the_answers(self):
        delivery_id = self.ask()
        _, self.raw = create_key("other", created_by=self.officer)
        error = self.refused("get_dm_answer", delivery_id=delivery_id)
        self.assertNotIn("helpful", error)

    def test_discords_exact_limits_are_accepted(self):
        questions = [{"label": "x" * 45, "description": "y" * 100}] * 5
        self.ok(
            "send_direct_message",
            **self.send(kind="feedback_form", questions=questions),
        )
