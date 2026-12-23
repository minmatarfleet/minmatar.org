"""Corporations joining Associates (#3791): checks, request, ticket, task."""

from datetime import timedelta
from unittest import mock

import requests
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from eveuniverse.models import EveSolarSystem

from app.testing import make_token
from applications import associate_tickets
from applications.associates import sweep_requests
from applications.models import AssociateRequest
from applications.tasks import update_associate_ticket_task
from discord.models import DiscordUser
from eveonline.client import NO_VALID_ESI_TOKEN, EsiResponse
from eveonline.constants import MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from help_tickets.models import (
    HelpRequestCategory,
    HelpTicket,
    HelpTicketPanel,
)
from taskboard.models import Task
from taskboard.sync import sync_rule_code
from users.test_service_account import grant_service_account

BASE = "/api/applications/associates"
CORP = 98000001
OTHER_CORP = 98000002
CEO = 90000001
OTHER_CEO = 90000002


class FakeEsiClient:
    """The ESI answers the checks read; tests change them in place."""

    def __init__(self):
        self.affiliations = {}
        self.corporations = {}
        self.structures = {}
        self.offices = {}
        self.down = False

    def __call__(self, character):
        return self

    def _answer(self, data):
        if self.down:
            return EsiResponse(503)
        if isinstance(data, int):
            return EsiResponse(data)
        return EsiResponse(0, data)

    def get_character_affiliations(self, ids):
        return self._answer(
            [
                {"character_id": i, **self.affiliations[i]}
                for i in ids
                if i in self.affiliations
            ]
        )

    def get_corporation(self, corporation_id):
        return self._answer(self.corporations[corporation_id])

    def get_alliance(self, alliance_id):
        return self._answer({"name": f"Alliance {alliance_id}"})

    def get_corp_structures(self, corporation_id):
        return self._answer(self.structures.get(corporation_id, []))

    def get_corp_customs_offices(self, corporation_id):
        return self._answer(self.offices.get(corporation_id, []))

    def resolve_universe_names(self, ids):
        return self._answer([{"id": i, "name": f"Name {i}"} for i in ids])


class AssociatesTestCase(TestCase):
    def setUp(self):
        self.esi = FakeEsiClient()
        patcher = mock.patch(
            "applications.associate_checks.EsiClient", self.esi
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.discord = mock.Mock(guild_id=1)
        self.discord.create_private_thread.return_value = {"id": "700"}
        self.discord.create_message.return_value.json.return_value = {
            "id": "800"
        }
        patcher = mock.patch.object(associate_tickets, "discord", self.discord)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.ceo = self.pilot("ceo", 501, CEO, "Arda Vell")
        self.staff = self.pilot("staff", 502, 90000009, "Staff Pilot")
        self.stranger = self.pilot("stranger", 503, 90000010, "Stranger")
        self.category = HelpRequestCategory.objects.create(
            title="Submit a corporation application", code="build"
        )
        self.category.assignees.add(self.staff)
        panel = HelpTicketPanel.get_solo()
        panel.channel_id = 600
        panel.save()
        self.corporation(CORP, "Boreal Foundry", CEO)

    def pilot(self, username, discord_id, character_id, name):
        user = User.objects.create_user(username=username)
        DiscordUser.objects.create(
            id=discord_id, discord_tag=username, user=user
        )
        EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=user
        )
        return user

    def corporation(self, corporation_id, name, ceo_id, alliance_id=None):
        self.esi.affiliations[ceo_id] = {
            "corporation_id": corporation_id,
            "alliance_id": alliance_id,
        }
        self.esi.corporations[corporation_id] = {
            "name": name,
            "member_count": 4,
            "ceo_id": ceo_id,
            "alliance_id": alliance_id,
        }

    def get(self, path, user):
        return self.client.get(
            f"{BASE}{path}", HTTP_AUTHORIZATION=f"Bearer {make_token(user)}"
        )

    def post(self, path, user, **body):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                f"{BASE}{path}",
                body,
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
            )

    def start(self):
        response = self.post("", self.ceo, corporation_id=CORP)
        self.assertEqual(200, response.status_code, response.content)
        return AssociateRequest.objects.get(pk=response.json()["id"])

    def act(self, request, user, action, **body):
        return self.post(
            f"/requests/{request.pk}/action", user, action=action, **body
        )

    def last_message(self):
        return self.discord.create_message.call_args.kwargs["payload"]


class ChecksTestCase(AssociatesTestCase):
    def test_lists_only_corporations_the_account_is_ceo_of(self):
        EveCharacter.objects.create(
            character_id=OTHER_CEO, character_name="Tovi", user=self.ceo
        )
        self.corporation(OTHER_CORP, "Quiet Harbour", OTHER_CEO)
        self.esi.corporations[OTHER_CORP]["ceo_id"] = 12345
        rows = self.get("", self.ceo).json()
        self.assertEqual(
            [("Boreal Foundry", "Arda Vell")],
            [(r["corporation_name"], r["ceo_name"]) for r in rows],
        )

    def test_our_corporations_and_npc_corporations_are_left_out(self):
        self.esi.affiliations[CEO][
            "alliance_id"
        ] = MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID
        self.assertEqual([], self.get("", self.ceo).json())
        self.esi.affiliations[CEO] = {"corporation_id": 1000182}
        self.assertEqual([], self.get("", self.ceo).json())

    def test_a_clean_corporation_is_ready(self):
        body = self.get(f"/{CORP}/checks", self.ceo).json()
        self.assertTrue(body["ready"])
        self.assertTrue(body["structures_checked"])

    def test_structures_and_customs_offices_block_it(self):
        EveSolarSystem.objects.all().delete()
        self.esi.structures[CORP] = [
            {"name": "Osoggur - Slag Works", "type_id": 35835}
        ]
        self.esi.offices[CORP] = [{"office_id": 1, "system_id": 30002053}]
        body = self.get(f"/{CORP}/checks", self.ceo).json()
        self.assertFalse(body["ready"])
        self.assertEqual(
            ["Osoggur - Slag Works", "Name 30002053"],
            [row["name"] for row in body["structures"]],
        )
        response = self.post("", self.ceo, corporation_id=CORP)
        self.assertEqual(409, response.status_code)
        self.assertFalse(AssociateRequest.objects.exists())

    def test_another_alliance_blocks_it(self):
        self.corporation(CORP, "Boreal Foundry", CEO, alliance_id=99000001)
        body = self.get(f"/{CORP}/checks", self.ceo).json()
        self.assertFalse(body["ready"])
        self.assertEqual("Alliance 99000001", body["alliance_name"])

    def test_without_esi_access_the_ceo_is_asked(self):
        for refusal in (NO_VALID_ESI_TOKEN, 403):
            self.esi.offices[CORP] = refusal
            body = self.get(f"/{CORP}/checks", self.ceo).json()
            self.assertTrue(body["ready"])
            self.assertFalse(body["structures_checked"])
        request = self.start()
        self.assertIn(
            "✓ No structures, says the CEO",
            self.last_message()["embeds"][0]["description"],
        )
        self.assertFalse(request.structures_checked)

    def test_esi_down_is_not_an_answer(self):
        self.esi.down = True
        self.assertEqual(503, self.get("", self.ceo).status_code)
        self.assertEqual(
            503, self.post("", self.ceo, corporation_id=CORP).status_code
        )
        self.esi.down = False
        self.esi.structures[CORP] = 502
        self.assertEqual(
            503, self.get(f"/{CORP}/checks", self.ceo).status_code
        )

    def test_someone_else_cannot_bring_it(self):
        self.assertEqual(
            404, self.get(f"/{CORP}/checks", self.stranger).status_code
        )
        self.assertEqual(
            404, self.post("", self.stranger, corporation_id=CORP).status_code
        )


class TicketTestCase(AssociatesTestCase):
    def test_the_build_ticket_is_opened_and_mentions_its_people(self):
        request = self.start()
        self.discord.create_private_thread.assert_called_once_with(
            600, "build-arda-vell"
        )
        self.discord.add_thread_member.assert_called_once_with(700, 501)
        payload = self.last_message()
        self.assertIn(
            "<@501> wants to bring Boreal Foundry", payload["content"]
        )
        self.assertIn("<@502>", payload["content"])
        self.assertEqual(
            {"parse": [], "users": ["501", "502"]},
            payload["allowed_mentions"],
        )
        self.assertEqual(
            [
                f"associate:accept:{request.pk}",
                f"associate:missing:{request.pk}",
            ],
            [
                button["custom_id"]
                for button in payload["components"][0]["components"]
            ],
        )
        ticket = HelpTicket.objects.get()
        self.assertEqual(self.category, ticket.category)
        self.assertEqual(ticket, request.ticket)
        row = self.get("", self.ceo).json()[0]["request"]
        self.assertEqual(
            "https://discord.com/channels/1/700", row["ticket_url"]
        )

    def test_pressing_twice_opens_one_ticket(self):
        first = self.start()
        self.assertEqual(first, self.start())
        self.assertEqual(1, HelpTicket.objects.count())

    def test_a_name_cannot_ping_or_format(self):
        self.corporation(CORP, "<@&9> **Boreal**", CEO)
        self.start()
        self.assertIn(
            r"\<\@&9\> \*\*Boreal\*\*", self.last_message()["content"]
        )

    def test_a_retry_carries_on_in_the_same_thread(self):
        self.discord.create_message.side_effect = requests.ConnectionError
        request = AssociateRequest.objects.create(
            corporation_id=CORP,
            corporation_name="Boreal Foundry",
            user=self.ceo,
            ceo_character_id=CEO,
            ceo_name="Arda Vell",
        )
        with self.assertRaises(requests.ConnectionError):
            associate_tickets.open_ticket(request.pk)
        self.discord.create_message.side_effect = None
        associate_tickets.open_ticket(request.pk)
        self.discord.create_private_thread.assert_called_once()
        request.refresh_from_db()
        self.assertEqual(800, request.ticket_message_id)

    def test_decided_while_the_ticket_opened(self):
        request = AssociateRequest.objects.create(
            corporation_id=CORP,
            corporation_name="Boreal Foundry",
            user=self.ceo,
            ceo_character_id=CEO,
            ceo_name="Arda Vell",
        )

        def withdraw(*_args, **_kwargs):
            AssociateRequest.objects.filter(pk=request.pk).update(
                status="withdrawn", open_corporation_id=None
            )

        self.discord.add_thread_member.side_effect = withdraw
        associate_tickets.open_ticket(request.pk)
        self.discord.close_thread.assert_called_once_with(700)
        self.assertEqual("closed", HelpTicket.objects.get().status)

    def test_a_ceo_outside_our_server_still_gets_a_ticket(self):
        self.discord.add_thread_member.side_effect = requests.HTTPError
        self.assertEqual(800, self.start().ticket_message_id or 0)

    def test_no_build_category_says_so(self):
        self.category.is_active = False
        self.category.save()
        response = self.post("", self.ceo, corporation_id=CORP)
        self.assertEqual(409, response.status_code)


class DecisionTestCase(AssociatesTestCase):
    def test_accepting_closes_the_ticket_and_says_when_they_join(self):
        request = self.start()
        response = self.act(request, self.staff, "accept")
        self.assertEqual(200, response.status_code)
        request.refresh_from_db()
        joins = int((request.status_since + timedelta(hours=24)).timestamp())
        self.assertEqual(
            f"<@501> Boreal Foundry is accepted. You join <t:{joins}:F>.",
            self.last_message()["content"],
        )
        self.discord.update_message.assert_called_once_with(
            700, 800, payload={"components": []}
        )
        self.discord.close_thread.assert_called_once_with(700)
        ticket = HelpTicket.objects.get()
        self.assertEqual("closed", ticket.status)
        self.assertEqual(self.staff, ticket.closed_by)
        # The CEO's page still says when they join.
        row = self.get("", self.ceo).json()[0]["request"]
        self.assertEqual("accepted", row["status"])
        self.assertIsNotNone(row["joins_at"])

    def test_a_second_press_says_it_was_accepted(self):
        request = self.start()
        self.act(request, self.staff, "accept")
        response = self.act(request, self.staff, "send_back", reason="other")
        self.assertEqual(409, response.status_code)
        self.assertEqual("It was already accepted.", response.json()["detail"])

    def test_only_the_ticket_people_decide(self):
        request = self.start()
        for user in (self.ceo, self.stranger):
            self.assertEqual(
                403, self.act(request, user, "accept").status_code
            )
        self.assertEqual(
            404, self.act(request, self.stranger, "withdraw").status_code
        )
        self.assertEqual(
            404, self.get(f"/requests/{request.pk}", self.stranger).status_code
        )
        self.assertEqual(
            200, self.get(f"/requests/{request.pk}", self.staff).status_code
        )

    def test_sent_back_then_fixed(self):
        request = self.start()
        self.act(request, self.staff, "send_back", reason="no_application")
        self.assertIn(
            "One thing to fix: we can't see an application",
            self.last_message()["content"],
        )
        row = self.get("", self.ceo).json()[0]["request"]
        self.assertEqual("fixing", row["status"])
        self.assertEqual("no_application", row["fix_reason"])
        self.act(request, self.ceo, "fixed")
        self.assertIn("<@502>", self.last_message()["content"])
        self.assertIn("components", self.last_message())
        request.refresh_from_db()
        self.assertEqual("waiting", request.status)
        self.assertEqual("", request.fix_reason)

    def test_something_else_needs_words(self):
        request = self.start()
        response = self.act(request, self.staff, "send_back", reason="other")
        self.assertEqual(409, response.status_code)
        self.act(
            request, self.staff, "send_back", reason="other", note="Rename it"
        )
        self.assertIn("Rename it", self.last_message()["content"])

    def test_withdrawing_closes_the_ticket_and_allows_a_new_one(self):
        request = self.start()
        self.act(request, self.ceo, "withdraw")
        self.assertEqual("closed", HelpTicket.objects.get().status)
        self.assertIsNone(self.get("", self.ceo).json()[0]["request"])
        self.discord.create_private_thread.return_value = {"id": "701"}
        self.assertNotEqual(request.pk, self.start().pk)

    def test_a_new_ceo_replaces_the_old_request(self):
        old = self.start()
        self.corporation(CORP, "Boreal Foundry", 90000010)
        self.discord.create_private_thread.return_value = {"id": "701"}
        response = self.post("", self.stranger, corporation_id=CORP)
        self.assertEqual(200, response.status_code)
        old.refresh_from_db()
        self.assertEqual("withdrawn", old.status)

    def test_a_retry_does_not_post_twice(self):
        request = self.start()
        with mock.patch("applications.tasks.update_associate_ticket_task"):
            self.act(request, self.staff, "accept")
        self.discord.create_message.reset_mock()
        self.discord.close_thread.side_effect = [
            requests.ConnectionError,
            None,
        ]
        update_associate_ticket_task.apply(
            args=(request.pk, "accepted"), throw=False
        )
        self.discord.create_message.assert_called_once()
        self.assertEqual(2, self.discord.close_thread.call_count)
        self.assertEqual("closed", HelpTicket.objects.get().status)

    def test_the_bot_acts_for_whoever_pressed(self):
        request = self.start()
        bot = User.objects.create_user(username="bot", is_staff=True)
        path = f"/requests/{request.pk}/discord-action"
        body = {"action": "accept", "discord_user_id": 502}
        self.assertEqual(403, self.post(path, self.staff, **body).status_code)
        grant_service_account(bot)
        for discord_id in (503, 999):
            self.assertEqual(
                403,
                self.post(
                    path, bot, action="accept", discord_user_id=discord_id
                ).status_code,
            )
        self.assertEqual(200, self.post(path, bot, **body).status_code)
        request.refresh_from_db()
        self.assertEqual(self.staff, request.decided_by)


class StaffTaskTestCase(AssociatesTestCase):
    def open_tasks(self):
        return Task.objects.filter(rule="accept_associate", status="open")

    def test_the_ticket_people_get_a_task_until_it_is_accepted(self):
        request = self.start()
        sync_rule_code("accept_associate")
        task = self.open_tasks().get()
        self.assertEqual(self.staff, task.user)
        self.assertEqual("Accept Boreal Foundry in EVE", task.title)
        self.assertEqual(
            f"/tasks/?accept={request.pk}"
            f"&corporation={request.corporation_id}",
            task.link_url,
        )
        self.act(request, self.staff, "accept")
        sync_rule_code("accept_associate")
        self.assertFalse(self.open_tasks().exists())

    def test_no_task_while_the_ceo_is_fixing(self):
        request = self.start()
        self.act(request, self.staff, "send_back", reason="transfers_on")
        sync_rule_code("accept_associate")
        self.assertFalse(self.open_tasks().exists())


class SweepTestCase(AssociatesTestCase):
    def sweep(self):
        with self.captureOnCommitCallbacks(execute=True):
            return sweep_requests()

    def test_a_corporation_already_in_associates_was_accepted(self):
        request = self.start()
        EveCorporation.objects.create(
            corporation_id=CORP,
            name="Boreal Foundry",
            alliance=EveAlliance.objects.create(
                alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID
            ),
        )
        self.sweep()
        request.refresh_from_db()
        self.assertEqual("accepted", request.status)
        self.assertEqual("closed", HelpTicket.objects.get().status)
        # It is in already: no "you join tomorrow".
        self.assertIn("is in Associates", self.last_message()["content"])

    def test_a_ticket_closed_in_discord_ends_the_request(self):
        request = self.start()
        HelpTicket.objects.update(status="closed")
        self.assertIsNone(self.get("", self.ceo).json()[0]["request"])
        self.sweep()
        request.refresh_from_db()
        self.assertEqual("withdrawn", request.status)

    def test_a_quiet_ceo_ends_it_after_two_weeks(self):
        request = self.start()
        self.act(request, self.staff, "send_back", reason="no_application")
        self.sweep()
        request.refresh_from_db()
        self.assertEqual("fixing", request.status)
        AssociateRequest.objects.update(
            status_since=timezone.now() - timedelta(days=15)
        )
        self.sweep()
        request.refresh_from_db()
        self.assertEqual("withdrawn", request.status)

    def test_a_ticket_that_never_opened_is_tried_again(self):
        with mock.patch("applications.tasks.open_ticket"):
            request = self.start()
        self.assertIsNone(request.ticket)
        self.sweep()
        request.refresh_from_db()
        self.assertEqual(800, request.ticket_message_id)
