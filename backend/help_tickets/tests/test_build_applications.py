"""BUILD applications: checklist, reminders, ready ping and auto-close."""

from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone
from esi.models import Scope, Token

from app.testing import make_token
from discord.models import DiscordUser
from eveonline.constants import MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from eveonline.scopes import TokenType, gated_scopes
from help_tickets import build_applications as build
from help_tickets.models import (
    BuildApplication,
    HelpRequestCategory,
    HelpTicket,
)

BASE_URL = "/api/help-tickets"
OPENER_DISCORD_ID = 111
ZIGG_DISCORD_ID = 222
THREAD_ID = 900
CEO_ID = 2112000001
CORP_ID = 98700001


class FakeResponse:
    def __init__(self, rows, ok=True):
        self.rows = rows
        self.ok = ok

    def success(self):
        return self.ok

    def results(self):
        return self.rows


class FakeEsi:
    def __init__(self, structures=(), customs_offices=()):
        self.structures = list(structures)
        self.customs_offices = list(customs_offices)

    def get_corp_structures(self, corp_id):
        return FakeResponse(self.structures)

    def get_corp_customs_offices_page(self, corp_id):
        return FakeResponse(self.customs_offices)


def discord_client():
    client = mock.MagicMock()
    client.create_message.return_value.json.return_value = {"id": "555"}
    return client


def posted_texts(client):
    texts = []
    for call in client.create_message.call_args_list:
        payload = call.kwargs["payload"]
        texts.append(
            payload.get("content")
            or payload["embeds"][0]["description"]
        )
    return texts


class BuildApplicationTestCase(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.applicant = User.objects.create_user(username="applicant")
        DiscordUser.objects.create(
            id=OPENER_DISCORD_ID,
            user=self.applicant,
            discord_tag="applicant",
        )
        zigg = User.objects.create_user(username="zigg")
        DiscordUser.objects.create(
            id=ZIGG_DISCORD_ID, user=zigg, discord_tag="zigg"
        )
        self.category = HelpRequestCategory.objects.create(
            title="Submit a corporation application",
            code=build.BUILD_CATEGORY_CODE,
        )
        self.category.assignees.add(zigg)
        self.build_alliance = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
            name="Minmatar Fleet Associates",
            ticker="BUILD",
        )
        self.ceo = EveCharacter.objects.create(
            character_id=CEO_ID,
            character_name="Astley R",
            corporation_id=CORP_ID,
            user=self.applicant,
        )
        self.corporation = EveCorporation.objects.create(
            corporation_id=CORP_ID,
            name="Autopilot Apologists",
            ticker="APAP",
            ceo=self.ceo,
            esi_refreshed_at=self.now,
        )
        self.ticket = HelpTicket.objects.create(
            category=self.category,
            opener_discord_id=OPENER_DISCORD_ID,
            thread_id=THREAD_ID,
            thread_name="build-applicant",
            body="I submitted my alt corp Autopilot Apologists to BUILD",
        )
        HelpTicket.objects.filter(pk=self.ticket.pk).update(
            opened_at=self.now
        )
        self.ticket.refresh_from_db()
        self.esi = FakeEsi()
        patcher = mock.patch.object(
            build, "esi_for", side_effect=lambda character: self.esi
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        # Public corporation reads are stubbed: our rows are the game.
        patcher = mock.patch.object(EveCorporation, "populate")
        patcher.start()
        self.addCleanup(patcher.stop)

    def give_director_token(self):
        token = Token.objects.create(
            character_id=CEO_ID, character_name="Astley R"
        )
        for name in gated_scopes(TokenType.DIRECTOR):
            token.scopes.add(Scope.objects.get_or_create(name=name)[0])
        self.ceo.token = token
        self.ceo.save()

    def run_at(self, when, client=None):
        client = client or discord_client()
        self.ticket.refresh_from_db()
        # Keep the corporation fresh at the simulated time.
        EveCorporation.objects.filter(pk=self.corporation.pk).update(
            esi_refreshed_at=when
        )
        outcome = build.process_ticket(self.ticket, client, now=when)
        return outcome, client

    def application(self):
        return BuildApplication.objects.get(ticket=self.ticket)

    def test_finds_the_corporation_the_applicant_is_ceo_of(self):
        self.run_at(self.now)
        self.assertEqual(self.application().corporation, self.corporation)

    def test_picks_the_corporation_the_ticket_names(self):
        alt = EveCharacter.objects.create(
            character_id=CEO_ID + 1,
            character_name="Other CEO",
            corporation_id=CORP_ID + 1,
            user=self.applicant,
        )
        EveCorporation.objects.create(
            corporation_id=CORP_ID + 1,
            name="Second Corp",
            ticker="SEC",
            ceo=alt,
            esi_refreshed_at=self.now,
        )
        self.run_at(self.now)
        self.assertEqual(self.application().corporation, self.corporation)

    def test_several_unnamed_corporations_ask_which_one(self):
        self.ticket.body = "Please let us in"
        self.ticket.save()
        alt = EveCharacter.objects.create(
            character_id=CEO_ID + 1,
            character_name="Other CEO",
            corporation_id=CORP_ID + 1,
            user=self.applicant,
        )
        EveCorporation.objects.create(
            corporation_id=CORP_ID + 1,
            name="Second Corp",
            ticker="SEC",
            ceo=alt,
            esi_refreshed_at=self.now,
        )
        _, client = self.run_at(self.now)
        self.assertIsNone(self.application().corporation)
        self.assertIn("which one is applying", posted_texts(client)[0])

    def test_no_ceo_on_the_site_explains_how_to_add_one(self):
        self.ceo.user = None
        self.ceo.save()
        _, client = self.run_at(self.now)
        checklist = posted_texts(client)[0]
        self.assertIn("Update ESI access", checklist)
        self.assertIsNone(self.application().corporation)

    def test_checklist_without_director_token(self):
        _, client = self.run_at(self.now)
        payload = client.create_message.call_args.kwargs["payload"]
        description = payload["embeds"][0]["description"]
        self.assertIn(f"{build.NOT_DONE} **CEO on the site", description)
        self.assertIn("Astley R needs a Director token", description)
        self.assertEqual(
            payload["components"][0]["components"][0]["custom_id"],
            build.confirm_custom_id(self.application().pk),
        )
        self.assertEqual(self.application().checklist_message_id, 555)

    def test_unchanged_checklist_is_not_edited(self):
        self.run_at(self.now)
        _, client = self.run_at(self.now + timedelta(hours=1))
        client.update_message.assert_not_called()
        client.create_message.assert_not_called()

    def test_changed_checklist_is_edited_in_place(self):
        self.run_at(self.now)
        self.give_director_token()
        _, client = self.run_at(self.now + timedelta(hours=1))
        client.create_message.assert_not_called()
        client.update_message.assert_called_once()
        self.assertEqual(client.update_message.call_args.args[1], 555)
        description = client.update_message.call_args.kwargs["payload"][
            "embeds"
        ][0]["description"]
        self.assertIn(f"{build.DONE} **CEO on the site", description)
        self.assertIn(f"{build.DONE} **No structures", description)

    def test_structures_or_customs_offices_block_ready(self):
        self.give_director_token()
        self.esi = FakeEsi(customs_offices=[{"office_id": 1}])
        BuildApplication.objects.create(
            ticket=self.ticket, applicant_confirmed_at=self.now
        )
        outcome, client = self.run_at(self.now)
        self.assertNotEqual(outcome, "ready")
        self.assertIn("1 customs office(s)", posted_texts(client)[0])

    def test_ready_pings_the_assignees_once(self):
        self.give_director_token()
        BuildApplication.objects.create(
            ticket=self.ticket, applicant_confirmed_at=self.now
        )
        outcome, client = self.run_at(self.now)
        self.assertEqual(outcome, "ready")
        ping = client.create_message.call_args.kwargs["payload"]
        self.assertIn(f"<@{ZIGG_DISCORD_ID}>", ping["content"])
        self.assertIn("Ready to accept in game", ping["content"])
        self.assertEqual(ping["allowed_mentions"]["users"], [str(ZIGG_DISCORD_ID)])

        outcome, _ = self.run_at(self.now + timedelta(hours=1))
        self.assertEqual(outcome, "checked")

    def test_not_confirmed_is_not_ready(self):
        self.give_director_token()
        outcome, _ = self.run_at(self.now)
        self.assertEqual(outcome, "checked")
        self.assertIsNone(self.application().ready_notified_at)

    def test_reminders_follow_the_gaps_and_stop(self):
        self.run_at(self.now)
        outcome, _ = self.run_at(self.now + timedelta(hours=23))
        self.assertEqual(outcome, "checked")

        outcome, client = self.run_at(self.now + timedelta(hours=24))
        self.assertEqual(outcome, "reminded")
        reminder = client.create_message.call_args.kwargs["payload"]
        self.assertIn(f"<@{OPENER_DISCORD_ID}>", reminder["content"])
        self.assertIn("Director token", reminder["content"])
        self.assertEqual(
            reminder["allowed_mentions"],
            {"parse": [], "users": [str(OPENER_DISCORD_ID)]},
        )

        outcome, _ = self.run_at(self.now + timedelta(hours=71))
        self.assertEqual(outcome, "checked")
        outcome, _ = self.run_at(self.now + timedelta(hours=72))
        self.assertEqual(outcome, "reminded")
        outcome, _ = self.run_at(self.now + timedelta(days=30))
        self.assertEqual(outcome, "checked")
        self.assertEqual(self.application().reminders_sent, 2)

    def test_joined_corporation_closes_the_ticket(self):
        self.corporation.alliance = self.build_alliance
        self.corporation.save()
        outcome, client = self.run_at(self.now)
        self.assertEqual(outcome, "joined")
        self.assertIn("is in BUILD", posted_texts(client)[-1])
        client.close_thread.assert_called_once_with(channel_id=THREAD_ID)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, HelpTicket.STATUS_CLOSED)
        self.assertIn("joined BUILD", self.ticket.close_reason)

    def test_thread_that_cannot_close_leaves_the_ticket_open(self):
        self.corporation.alliance = self.build_alliance
        self.corporation.save()
        client = discord_client()
        client.close_thread.side_effect = RuntimeError("discord down")
        with self.assertRaises(RuntimeError):
            self.run_at(self.now, client)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, HelpTicket.STATUS_OPEN)
        # The next run retries the close without welcoming them twice.
        _, client = self.run_at(self.now + timedelta(hours=1))
        self.assertFalse(
            any("is in BUILD" in text for text in posted_texts(client))
        )
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, HelpTicket.STATUS_CLOSED)

    def test_other_categories_are_left_alone(self):
        other = HelpRequestCategory.objects.create(
            title="Other", code="general"
        )
        HelpTicket.objects.create(
            category=other,
            opener_discord_id=OPENER_DISCORD_ID,
            thread_id=THREAD_ID + 1,
            thread_name="general-applicant",
            body="hi",
        )
        self.assertEqual(
            list(build.open_build_tickets()), [self.ticket]
        )


class BuildConfirmEndpointTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.bot = User.objects.create_user(username="bot", is_staff=True)
        self.token = make_token(self.bot)
        category = HelpRequestCategory.objects.create(
            title="BUILD", code=build.BUILD_CATEGORY_CODE
        )
        self.ticket = HelpTicket.objects.create(
            category=category,
            opener_discord_id=OPENER_DISCORD_ID,
            thread_id=THREAD_ID,
            thread_name="build-applicant",
            body="hi",
        )
        self.application = BuildApplication.objects.create(ticket=self.ticket)

    def post(self, discord_user_id, application_id=None):
        application_id = application_id or self.application.pk
        return self.client.post(
            f"{BASE_URL}/build-applications/{application_id}/discord-confirm",
            data={"discord_user_id": discord_user_id},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    @mock.patch("help_tickets.endpoints.post_build_application_discord_confirm.on_commit_enqueue")
    def test_opener_confirms(self, enqueue):
        response = self.post(OPENER_DISCORD_ID)
        self.assertEqual(response.status_code, 200)
        self.application.refresh_from_db()
        self.assertIsNotNone(self.application.applicant_confirmed_at)
        enqueue.assert_called_once()

    def test_someone_else_cannot_confirm(self):
        response = self.post(ZIGG_DISCORD_ID)
        self.assertEqual(response.status_code, 403)
        self.application.refresh_from_db()
        self.assertIsNone(self.application.applicant_confirmed_at)

    def test_unknown_application(self):
        self.assertEqual(self.post(OPENER_DISCORD_ID, 99999).status_code, 404)

    @mock.patch("help_tickets.router.on_commit_enqueue")
    def test_opening_a_build_ticket_queues_its_checklist(self, enqueue):
        response = self.client.post(
            f"{BASE_URL}/",
            data={
                "category_id": self.ticket.category_id,
                "opener_discord_id": OPENER_DISCORD_ID,
                "thread_id": THREAD_ID + 5,
                "thread_name": "build-new",
                "body": "hi",
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        enqueue.assert_called_once()
        self.assertEqual(
            enqueue.call_args.kwargs["args"], (response.json()["id"],)
        )
