"""Timer API tokens: a third party adds timers to a campaign (#3573)."""

from datetime import timedelta
from typing import get_args

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from campaigns.endpoints.schemas import CampaignTimerSubmitRequest
from campaigns.models import (
    CampaignParty,
    CampaignStatus,
    CampaignStructure,
    CampaignTimerToken,
    PartyKind,
    PartySide,
)
from campaigns.services import discord_posts, timer_tokens
from campaigns.tests.helpers import KAMELA, auth_headers, make_campaign
from feed.models import FeedMonitoredSystem
from structures.models import EveStructureTimer


def bearer(token: str) -> dict:
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


class TimerTokenTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        FeedMonitoredSystem.objects.update_or_create(
            solar_system_id=KAMELA, defaults={"name": "Kamela"}
        )
        self.campaign = make_campaign(timers_enabled=True)
        self.manager = User.objects.create(
            username="manager", is_superuser=True
        )
        self.pilot = User.objects.create(username="pilot")
        self.ally = CampaignParty.objects.create(
            campaign=self.campaign,
            kind=PartyKind.ALLIANCE,
            side=PartySide.ALLY,
            alliance_id=99000001,
            name="Friendly Alliance",
            ticker="FRND",
        )
        self.enemy = CampaignParty.objects.create(
            campaign=self.campaign,
            kind=PartyKind.ALLIANCE,
            side=PartySide.ENEMY,
            alliance_id=99000002,
            name="Hostile Alliance",
            ticker="HOST",
        )
        self.url = f"/api/campaigns/{self.campaign.slug}"

    def mint(self, party=None, label="Their bot") -> str:
        response = Client().post(
            f"{self.url}/timer-tokens",
            {"party_id": (party or self.ally).id, "label": label},
            content_type="application/json",
            **auth_headers(self.manager),
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["token"]

    def timer_body(self, **overrides) -> dict:
        body = {
            "structure_name": "Kamela - Big Box",
            "system_name": "Kamela",
            "type": "fortizar",
            "state": "armor",
            "timer": (timezone.now() + timedelta(hours=6)).isoformat(),
            "corporation_name": "Hostile Corp",
            "alliance_name": "Hostile Alliance",
        }
        body.update(overrides)
        return body

    def submit(self, token: str, slug: str | None = None, **overrides):
        return Client().post(
            f"/api/campaigns/{slug or self.campaign.slug}/timers",
            self.timer_body(**overrides),
            content_type="application/json",
            **bearer(token),
        )


class MintAndRevokeTestCase(TimerTokenTestCase):
    def test_mint_shows_the_token_once_and_stores_its_hash(self):
        response = Client().post(
            f"{self.url}/timer-tokens",
            {"party_id": self.ally.id, "label": "Their bot"},
            content_type="application/json",
            **auth_headers(self.manager),
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        token = body["token"]
        self.assertTrue(token.startswith("mtt_"))
        self.assertEqual(body["row"]["party_name"], "Friendly Alliance")
        self.assertEqual(body["row"]["label"], "Their bot")
        self.assertTrue(body["row"]["active"])
        self.assertTrue(token.startswith(body["row"]["prefix"]))
        row = CampaignTimerToken.objects.get()
        self.assertNotEqual(row.token_hash, token)
        self.assertEqual(row.token_hash, timer_tokens.hash_token(token))

        listed = (
            Client()
            .get(f"{self.url}/timer-tokens", **auth_headers(self.manager))
            .json()
        )
        self.assertEqual(len(listed), 1)
        self.assertNotIn("token", listed[0])

    def test_enemies_get_no_token(self):
        response = Client().post(
            f"{self.url}/timer-tokens",
            {"party_id": self.enemy.id},
            content_type="application/json",
            **auth_headers(self.manager),
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(CampaignTimerToken.objects.exists())

    def test_a_party_from_another_campaign_is_refused(self):
        other = make_campaign(slug="other-push", short_code="OTH")
        stranger = CampaignParty.objects.create(
            campaign=other,
            side=PartySide.ALLY,
            alliance_id=99000003,
            name="Elsewhere",
        )
        response = Client().post(
            f"{self.url}/timer-tokens",
            {"party_id": stranger.id},
            content_type="application/json",
            **auth_headers(self.manager),
        )
        self.assertEqual(response.status_code, 400)

    def test_only_managers_list_mint_or_revoke(self):
        token = self.mint()
        row = CampaignTimerToken.objects.get()
        headers = auth_headers(self.pilot)
        self.assertEqual(
            Client().get(f"{self.url}/timer-tokens", **headers).status_code,
            403,
        )
        self.assertEqual(
            Client()
            .post(
                f"{self.url}/timer-tokens",
                {"party_id": self.ally.id},
                content_type="application/json",
                **headers,
            )
            .status_code,
            403,
        )
        self.assertEqual(
            Client()
            .delete(f"{self.url}/timer-tokens/{row.id}", **headers)
            .status_code,
            403,
        )
        self.assertEqual(self.submit(token).status_code, 200)

    def test_a_campaign_the_pilot_may_not_know_reads_as_missing(self):
        self.mint()
        row = CampaignTimerToken.objects.get()
        body = {"party_id": self.ally.id, "label": "x"}

        def answers(base, user):
            headers = auth_headers(user)
            client = Client()
            return [
                client.get(f"{base}/timer-tokens", **headers),
                client.post(
                    f"{base}/timer-tokens",
                    body,
                    content_type="application/json",
                    **headers,
                ),
                client.delete(f"{base}/timer-tokens/{row.id}", **headers),
            ]

        missing = [
            (r.status_code, r.content)
            for r in answers("/api/campaigns/no-such-campaign", self.pilot)
        ]
        for change in (
            {"status": CampaignStatus.DRAFT, "undisclosed": False},
            {"status": CampaignStatus.ACTIVE, "undisclosed": True},
        ):
            with self.subTest(**change):
                type(self.campaign).objects.filter(pk=self.campaign.pk).update(
                    **change
                )
                self.assertEqual(
                    missing,
                    [
                        (r.status_code, r.content)
                        for r in answers(self.url, self.pilot)
                    ],
                )
                self.assertEqual({404}, {status for status, _ in missing})
                self.assertEqual(
                    200, answers(self.url, self.manager)[0].status_code
                )

    def test_revoked_token_stops_working_and_keeps_its_timers(self):
        token = self.mint()
        self.assertEqual(self.submit(token).status_code, 200)
        row = CampaignTimerToken.objects.get()
        response = Client().delete(
            f"{self.url}/timer-tokens/{row.id}", **auth_headers(self.manager)
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["active"])
        self.assertEqual(response.json()["timers"], 1)
        refused = self.submit(token, structure_name="Kamela - Other Box")
        self.assertEqual(refused.status_code, 401)
        self.assertEqual(
            EveStructureTimer.objects.get().submitted_via_id, row.id
        )

    def test_removing_the_party_ends_its_token(self):
        token = self.mint()
        Client().delete(
            f"{self.url}/parties/{self.ally.id}", **auth_headers(self.manager)
        )
        self.assertEqual(self.submit(token).status_code, 401)
        listed = (
            Client()
            .get(f"{self.url}/timer-tokens", **auth_headers(self.manager))
            .json()
        )
        self.assertFalse(listed[0]["active"])
        self.assertEqual(listed[0]["party_name"], "Friendly Alliance")

    def test_an_ally_turned_enemy_loses_its_token(self):
        token = self.mint()
        # Re-adding the alliance as an enemy updates the same party row.
        self.ally.side = PartySide.ENEMY
        self.ally.save(update_fields=["side"])
        self.assertEqual(self.submit(token).status_code, 401)
        listed = (
            Client()
            .get(f"{self.url}/timer-tokens", **auth_headers(self.manager))
            .json()
        )
        self.assertFalse(listed[0]["active"])


class SubmitTimerTestCase(TimerTokenTestCase):
    def setUp(self):
        super().setUp()
        self.token = self.mint()

    def test_timer_lands_on_the_campaign_marked_as_the_party(self):
        response = self.submit(self.token)
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["submitted_by"], "Friendly Alliance")
        self.assertEqual(body["campaign"], self.campaign.slug)

        timer = EveStructureTimer.objects.get()
        self.assertEqual(timer.campaign_id, self.campaign.id)
        self.assertIsNone(timer.created_by)
        self.assertEqual(timer.corporation_name, "Hostile Corp")
        self.assertTrue(
            CampaignStructure.objects.filter(
                campaign=self.campaign, timer=timer
            ).exists()
        )
        self.assertIsNotNone(CampaignTimerToken.objects.get().last_used_at)

        board = (
            Client()
            .get(f"{self.url}/timers", **auth_headers(self.manager))
            .json()
        )
        self.assertEqual(board[0]["submitted_by"], "Friendly Alliance")

    def test_our_own_timers_say_nothing(self):
        EveStructureTimer.objects.create(
            name="Our Box",
            type="astrahus",
            state="hull",
            timer=timezone.now() + timedelta(hours=2),
            system_name="Kamela",
            campaign=self.campaign,
        )
        board = (
            Client()
            .get(f"{self.url}/timers", **auth_headers(self.manager))
            .json()
        )
        self.assertEqual(board[0]["submitted_by"], "")

    def test_discord_intel_names_the_sender(self):
        self.submit(self.token)
        timer = EveStructureTimer.objects.get()
        embed = discord_posts.timer_intel(self.campaign, timer)["embeds"][0]
        sent_by = [f for f in embed["fields"] if f["name"] == "Sent by"]
        self.assertEqual(sent_by[0]["value"], "Friendly Alliance (timer API)")

    def test_no_token_or_a_bad_token_is_401(self):
        response = Client().post(
            f"{self.url}/timers",
            self.timer_body(),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.submit("mtt_not-a-token").status_code, 401)
        # A pilot's own login is not a timer token.
        response = Client().post(
            f"{self.url}/timers",
            self.timer_body(),
            content_type="application/json",
            **auth_headers(self.manager),
        )
        self.assertEqual(response.status_code, 401)
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_token_only_reaches_its_own_campaign(self):
        make_campaign(slug="other-push", short_code="OTH")
        response = self.submit(self.token, slug="other-push")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_finished_campaign_takes_no_timers(self):
        self.campaign.status = CampaignStatus.COMPLETED
        self.campaign.save(update_fields=["status"])
        self.assertEqual(self.submit(self.token).status_code, 403)

    def test_campaign_without_the_timers_tab_takes_no_timers(self):
        self.campaign.timers_enabled = False
        self.campaign.save(update_fields=["timers_enabled"])
        self.assertEqual(self.submit(self.token).status_code, 403)

    def test_bad_input_is_400(self):
        past = (timezone.now() - timedelta(days=2)).isoformat()
        self.assertEqual(self.submit(self.token, timer=past).status_code, 400)
        response = self.submit(self.token, system_name="Nowhere-Real")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.submit(self.token, type="titan").status_code, 422
        )
        self.assertFalse(EveStructureTimer.objects.exists())

    def test_a_timer_already_on_the_board_is_409(self):
        first = self.submit(self.token).json()
        response = self.submit(self.token)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["timer_id"], first["id"])
        self.assertEqual(EveStructureTimer.objects.count(), 1)

    def test_a_duplicate_off_this_board_is_not_named(self):
        EveStructureTimer.objects.create(
            name="Kamela - Big Box",
            type="fortizar",
            state="armor",
            timer=timezone.now() + timedelta(hours=6),
            system_name="Kamela",
        )
        response = self.submit(self.token)
        self.assertEqual(response.status_code, 409)
        self.assertIsNone(response.json()["timer_id"])

    def test_rate_limited_after_the_hourly_allowance(self):
        for index in range(timer_tokens.RATE_LIMIT):
            response = self.submit(
                self.token, structure_name=f"Kamela - Box {index}"
            )
            self.assertEqual(response.status_code, 200, response.content)
        response = self.submit(self.token, structure_name="Kamela - One More")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(
            EveStructureTimer.objects.count(), timer_tokens.RATE_LIMIT
        )

    def test_request_types_match_the_timer_model(self):
        fields = CampaignTimerSubmitRequest.model_fields
        self.assertEqual(
            set(get_args(fields["type"].annotation)),
            {key for key, _ in EveStructureTimer.type_choices},
        )
        self.assertEqual(
            set(get_args(fields["state"].annotation)),
            {key for key, _ in EveStructureTimer.state_choices},
        )


class ReadTimersTestCase(TimerTokenTestCase):
    """A token also reads every timer on its campaign's board."""

    def setUp(self):
        super().setUp()
        self.token = self.mint()

    def read(self, token: str, slug: str | None = None):
        return Client().get(
            f"/api/campaigns/{slug or self.campaign.slug}/timers",
            **bearer(token),
        )

    def test_token_reads_every_timer_on_the_board(self):
        self.submit(self.token)
        EveStructureTimer.objects.create(
            name="Our Box",
            type="astrahus",
            state="hull",
            timer=timezone.now() + timedelta(hours=2),
            system_name="Kamela",
            campaign=self.campaign,
        )
        EveStructureTimer.objects.create(
            name="Old Box",
            type="raitaru",
            state="hull",
            timer=timezone.now() - timedelta(hours=2),
            system_name="Kamela",
            campaign=self.campaign,
        )
        response = self.read(self.token)
        self.assertEqual(response.status_code, 200, response.content)
        board = response.json()
        self.assertEqual(
            [row["name"] for row in board],
            ["Our Box", "Kamela - Big Box", "Old Box"],
        )
        self.assertEqual(board[1]["submitted_by"], "Friendly Alliance")
        self.assertTrue(board[2]["done"])
        self.assertIsNotNone(CampaignTimerToken.objects.get().last_used_at)

    def test_bad_or_revoked_token_is_401(self):
        self.assertEqual(self.read("mtt_not-a-token").status_code, 401)
        row = CampaignTimerToken.objects.get()
        timer_tokens.revoke(row, self.manager)
        self.assertEqual(self.read(self.token).status_code, 401)

    def test_token_only_reads_its_own_campaign(self):
        make_campaign(slug="other-push", short_code="OTH")
        self.assertEqual(self.read(self.token, "other-push").status_code, 403)

    def test_no_reads_once_the_campaign_stops_taking_timers(self):
        self.campaign.status = CampaignStatus.COMPLETED
        self.campaign.save(update_fields=["status"])
        self.assertEqual(self.read(self.token).status_code, 403)

    def test_no_reads_once_the_timers_tab_is_off(self):
        self.campaign.timers_enabled = False
        self.campaign.save(update_fields=["timers_enabled"])
        response = self.read(self.token)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json()["detail"],
            "This campaign isn't taking timers right now.",
        )

    def test_an_ally_turned_enemy_reads_nothing(self):
        self.ally.side = PartySide.ENEMY
        self.ally.save(update_fields=["side"])
        self.assertEqual(self.read(self.token).status_code, 401)

    def test_removing_the_party_stops_its_reads(self):
        Client().delete(
            f"{self.url}/parties/{self.ally.id}", **auth_headers(self.manager)
        )
        self.assertEqual(self.read(self.token).status_code, 401)

    def test_reads_have_their_own_rate_limit(self):
        for _ in range(timer_tokens.READ_RATE_LIMIT):
            self.assertEqual(self.read(self.token).status_code, 200)
        self.assertEqual(self.read(self.token).status_code, 429)
        # Polling the board leaves the allowance for sending timers alone.
        self.assertEqual(self.submit(self.token).status_code, 200)

    def test_undisclosed_campaign_follows_what_managers_share(self):
        self.campaign.undisclosed = True
        self.campaign.coordinator_scopes = ["sides", "timers"]
        self.campaign.save(update_fields=["undisclosed", "coordinator_scopes"])
        self.assertEqual(self.read(self.token).status_code, 200)

        self.campaign.coordinator_scopes = ["sides"]
        self.campaign.save(update_fields=["coordinator_scopes"])
        self.assertEqual(self.read(self.token).status_code, 403)

    def test_pilots_and_visitors_read_as_before(self):
        self.submit(self.token)
        board = Client().get(
            f"{self.url}/timers", **auth_headers(self.manager)
        )
        self.assertEqual(board.status_code, 200)
        self.assertEqual(board.json(), self.read(self.token).json())
        # make_campaign is not public: a visitor needs the campaigns feature.
        self.assertEqual(Client().get(f"{self.url}/timers").status_code, 403)
        # A malformed bearer is neither a token nor a login.
        self.assertEqual(self.read("not-a-jwt").status_code, 401)


class QueryCountTestCase(TimerTokenTestCase):
    """Lists cost the same with one row or many."""

    def count_queries(self, url: str) -> int:
        with CaptureQueriesContext(connection) as queries:
            response = Client().get(url, **auth_headers(self.manager))
        self.assertEqual(response.status_code, 200)
        return len(queries)

    def test_token_list_is_not_a_query_per_token(self):
        self.mint()
        one = self.count_queries(f"{self.url}/timer-tokens")
        self.mint(label="Second")
        self.mint(label="Third")
        self.assertEqual(self.count_queries(f"{self.url}/timer-tokens"), one)

    def test_timerboard_is_not_a_query_per_sent_timer(self):
        token = self.mint()
        self.submit(token)
        one = self.count_queries(f"{self.url}/timers")
        self.submit(token, structure_name="Kamela - Second Box")
        self.submit(token, structure_name="Kamela - Third Box")
        self.assertEqual(self.count_queries(f"{self.url}/timers"), one)
