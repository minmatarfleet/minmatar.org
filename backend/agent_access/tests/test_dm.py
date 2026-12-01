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
