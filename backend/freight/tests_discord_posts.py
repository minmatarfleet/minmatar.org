"""The freight group's Discord posts: new contract alerts, daily board."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.utils import timezone

from app.test import TestCase

from eveonline.models import (
    EveCharacter,
    EveCorporation,
    EveCorporationContract,
    EveLocation,
)
from freight.helpers.discord_posts import (
    MESSAGE_LIMIT,
    URGENT_COLOR,
    announce_new_contracts,
    daily_summary_message,
    format_isk,
    new_contract_payload,
    post_daily_summary,
)
from freight.models import (
    EveFreightRoute,
    FREIGHT_CONTRACT_TYPE,
    FREIGHT_CORPORATION_ID,
    FREIGHT_TRIBE_GROUP_CODE,
    FreightContract,
    FreightContractAnnouncement,
    FreightContractCheck,
    FreightServiceCorporation,
)
from tribes.models import Tribe, TribeGroup, TribeGroupMembership
from tribes.tests.publishing_fixtures import (
    GROUP_CHANNEL_ID,
    ROLE_ID,
    make_tribe_group,
)

CLIENT = "freight.helpers.discord_posts.DiscordClient"


class FreightPostsBase(TestCase):
    def setUp(self):
        super().setUp()
        self.now = timezone.now()
        self.corp = EveCorporation.objects.create(
            corporation_id=FREIGHT_CORPORATION_ID,
            name="Freight Corp",
            ticker="FRT",
        )
        for location_id, name in ((1001, "Jita"), (1002, "Amamake")):
            EveLocation.objects.create(
                location_id=location_id,
                location_name=f"{name} station",
                short_name=name,
                solar_system_id=location_id,
                solar_system_name=name,
                freight_active=True,
            )
        EveCharacter.objects.create(
            character_id=777, character_name="Issuer Pilot"
        )
        EveCharacter.objects.create(
            character_id=888, character_name="Hauler Pilot"
        )
        self.group = make_tribe_group(
            "Freighters",
            FREIGHT_TRIBE_GROUP_CODE,
            role_id=None,
            freight_contract_alerts=True,
            freight_daily_summary=True,
        )

    def contract(self, contract_id, **overrides):
        fields = {
            "contract_id": contract_id,
            "corporation": self.corp,
            "type": FREIGHT_CONTRACT_TYPE,
            "status": "outstanding",
            "issuer_id": 777,
            "assignee_id": FREIGHT_CORPORATION_ID,
            "start_location_id": 1001,
            "end_location_id": 1002,
            "volume": 120000,
            "collateral": 1_250_000_000,
            "reward": 45_000_000,
            "days_to_complete": 3,
            "date_issued": self.now - timedelta(minutes=5),
            "date_expired": self.now + timedelta(days=3),
        }
        fields.update(overrides)
        EveCorporationContract.objects.create(**fields)
        return FreightContract.objects.get(pk=contract_id)


class FreightDiscordPostsTests(FreightPostsBase):
    def test_format_isk(self):
        self.assertEqual(format_isk(45_000_000), "45M")
        self.assertEqual(format_isk(1_250_000_000), "1.25B")
        self.assertEqual(format_isk(850_000), "850K")
        self.assertEqual(format_isk(None), "0")

    def test_new_contract_embed(self):
        payload = new_contract_payload(self.contract(1, title="Fragile"))
        embed = payload["embeds"][0]
        self.assertEqual(embed["title"], "Jita → Amamake")
        self.assertIn(
            "**Issuer Pilot** needs **120,000 m³**", embed["description"]
        )
        self.assertIn("> Fragile", embed["description"])
        fields = {f["name"]: f["value"] for f in embed["fields"]}
        self.assertEqual(fields["💰 Reward"], "45M ISK")
        self.assertEqual(fields["🛡️ Collateral"], "1.25B ISK")
        self.assertEqual(fields["📈 ISK per m³"], "375")
        self.assertTrue(fields["⏳ Expires"].startswith("<t:"))
        self.assertIn("/777/portrait", embed["thumbnail"]["url"])
        self.assertEqual(payload["allowed_mentions"], {"parse": []})

    @patch(CLIENT)
    def test_announces_each_new_contract_once(self, client):
        self.contract(1)
        self.contract(2, date_issued=self.now - timedelta(hours=5))
        self.contract(3, status="in_progress")

        self.assertEqual(announce_new_contracts(self.now), 1)
        client.return_value.create_message.assert_called_once()
        self.assertEqual(
            client.return_value.create_message.call_args.kwargs["channel_id"],
            GROUP_CHANNEL_ID,
        )
        self.assertTrue(
            FreightContractAnnouncement.objects.filter(pk=1).exists()
        )

        self.assertEqual(announce_new_contracts(self.now), 0)
        client.return_value.create_message.assert_called_once()

    def test_title_markdown_is_escaped(self):
        payload = new_contract_payload(
            self.contract(1, title="[free isk](https://evil.example)")
        )
        self.assertIn(
            r"\[free isk\]\(https://evil.example\)",
            payload["embeds"][0]["description"],
        )

    @patch(CLIENT)
    def test_shadow_route_contracts_stay_off_discord(self, client):
        EveFreightRoute.objects.create(
            origin_location_id=1001,
            destination_location_id=1002,
            isk_per_m3=400,
            shadow_contracts=True,
        )
        self.contract(1)
        self.contract(2, status="in_progress")

        self.assertEqual(announce_new_contracts(self.now), 0)
        client.return_value.create_message.assert_not_called()
        self.assertNotIn("Jita", daily_summary_message(self.now))

    @patch(CLIENT)
    def test_failed_post_is_retried(self, client):
        self.contract(1)
        client.return_value.create_message.side_effect = RuntimeError()
        self.assertEqual(announce_new_contracts(self.now), 0)
        self.assertFalse(FreightContractAnnouncement.objects.exists())

        client.return_value.create_message.side_effect = None
        self.assertEqual(announce_new_contracts(self.now), 1)

    @patch(CLIENT)
    def test_nothing_posted_when_switched_off(self, client):
        self.group.freight_contract_alerts = False
        self.group.freight_daily_summary = False
        self.group.save()
        self.contract(1)
        self.assertEqual(announce_new_contracts(self.now), 0)
        self.assertEqual(post_daily_summary(self.now), 0)
        client.return_value.create_message.assert_not_called()
        # Not claimed, so turning alerts on still posts a recent one.
        self.assertFalse(FreightContractAnnouncement.objects.exists())

    def test_daily_summary_lists_and_totals(self):
        self.contract(1, date_issued=self.now - timedelta(hours=30))
        self.contract(
            2,
            status="in_progress",
            acceptor_id=888,
            date_accepted=self.now - timedelta(days=4),
        )
        self.contract(
            3,
            status="finished",
            reward=20_000_000,
            date_completed=self.now - timedelta(hours=2),
        )
        message = daily_summary_message(self.now)
        self.assertIn("**Outstanding (1)**", message)
        self.assertIn("**In progress (1)**", message)
        self.assertIn(
            "- **Jita → Amamake** · 120,000 m³ · 45M reward", message
        )
        self.assertIn("Hauler Pilot", message)
        self.assertIn("**overdue**", message)
        summary = message.split("**Summary**")[1]
        self.assertIn(
            "Outstanding: 1 contract · 120,000 m³ · 45M ISK", summary
        )
        self.assertIn("1.25B ISK collateral in transit", summary)
        self.assertIn("Oldest waiting: 30 hours", summary)
        self.assertIn("Overdue: ⚠️ 1 contract", summary)
        self.assertIn("last 24 hours: 1 contract · 20M ISK earned", summary)

    def test_daily_summary_fits_discord(self):
        for contract_id in range(1, 60):
            self.contract(contract_id)
        message = daily_summary_message(self.now)
        self.assertLessEqual(len(message), MESSAGE_LIMIT)
        self.assertIn("…and", message)
        self.assertIn("**Summary**", message)

    def test_daily_summary_empty_board(self):
        self.assertIn("No outstanding", daily_summary_message(self.now))

    @patch(CLIENT)
    def test_daily_summary_is_silent(self, client):
        self.assertEqual(post_daily_summary(self.now), 1)
        payload = client.return_value.create_message.call_args.kwargs[
            "payload"
        ]
        self.assertEqual(payload["flags"], 4096)
        self.assertIn("Freight board", payload["content"])

    @patch("freight.management.commands.freight_discord_preview.DiscordClient")
    def test_dms_both_posts(self, client):
        # pylint: disable-next=import-outside-toplevel
        from django.core.management import call_command

        self.contract(1, status="in_progress")
        self.contract(2)
        call_command("freight_discord_preview", "124039469488799746")
        calls = client.return_value.send_dm.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].args[0], "124039469488799746")
        embed = calls[0].kwargs["payload"]["embeds"][0]
        self.assertEqual(embed["footer"]["text"], "Contract 2")
        self.assertIn("Freight board", calls[1].kwargs["payload"]["content"])
        self.assertFalse(FreightContractAnnouncement.objects.exists())


class FreightUrgentPingTests(FreightPostsBase):
    """An Urgent contract pings the Freighters role, but only when a Fleet
    Commander issued it. An Express contract pings it too."""

    def setUp(self):
        super().setUp()
        self.group.delete()
        self.group = make_tribe_group(
            "Freighters",
            FREIGHT_TRIBE_GROUP_CODE,
            role_id=ROLE_ID,
            freight_contract_alerts=True,
        )
        FreightServiceCorporation.objects.create(
            corporation_id=98000001, name="Rattini Tribe", ticker="RAT"
        )
        self.issuer = User.objects.create(username="issuer")
        EveCharacter.objects.filter(character_id=777).update(user=self.issuer)

    def urgent(self, contract_id=1):
        return self.contract(
            contract_id,
            title="URGENT",
            for_corporation=True,
            issuer_corporation_id=98000001,
        )

    def sent_payload(self, client):
        return client.return_value.create_message.call_args.kwargs["payload"]

    def make_fleet_commander(self):
        tribe, _ = Tribe.objects.get_or_create(
            slug="pulse", defaults={"name": "Pulse"}
        )
        fc_group, _ = TribeGroup.objects.get_or_create(
            code="pulse.fleet-commanders",
            defaults={"tribe": tribe, "name": "Fleet Commanders"},
        )
        TribeGroupMembership.objects.create(
            user=self.issuer,
            tribe_group=fc_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )

    @patch(CLIENT)
    def test_fleet_commander_urgent_contract_pings_the_role(self, client):
        self.make_fleet_commander()
        self.urgent()
        announce_new_contracts(self.now)
        sent = self.sent_payload(client)
        self.assertIn(f"<@&{ROLE_ID}>", sent["content"])
        self.assertEqual(
            sent["allowed_mentions"], {"parse": [], "roles": [str(ROLE_ID)]}
        )
        self.assertIn("Urgent", sent["embeds"][0]["author"]["name"])

    @patch(CLIENT)
    def test_freight_manager_urgent_contract_pings_nobody(self, client):
        self.issuer.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="freight",
                codename="change_evefreightroute",
            )
        )
        self.urgent()
        announce_new_contracts(self.now)
        self.assertNotIn("content", self.sent_payload(client))

    @patch(CLIENT)
    def test_urgent_from_anyone_else_is_not_urgent(self, client):
        # The word alone doesn't make a contract Urgent: no ping, no red
        # "Urgent courier contract" embed.
        self.urgent()
        announce_new_contracts(self.now)
        sent = self.sent_payload(client)
        self.assertNotIn("content", sent)
        embed = sent["embeds"][0]
        self.assertNotIn("Urgent", embed["author"]["name"])
        self.assertIn("Corporation", embed["author"]["name"])
        self.assertNotEqual(embed["color"], URGENT_COLOR)

    @patch(CLIENT)
    def test_express_needs_the_express_fee_in_the_reward(self, client):
        self.contract(1, title="EXPRESS", reward=10_000_000)
        self.contract(2, title="EXPRESS", reward=200_000_000)
        announce_new_contracts(self.now)
        authors = [
            call.kwargs["payload"]["embeds"][0]["author"]["name"]
            for call in client.return_value.create_message.call_args_list
        ]
        self.assertEqual(
            authors,
            [
                "Freight · New courier contract",
                "Freight · Express courier contract",
            ],
        )

    @patch(CLIENT)
    def test_express_contract_pings_the_role(self, client):
        self.contract(1, title="EXPRESS", reward=200_000_000)
        announce_new_contracts(self.now)
        sent = self.sent_payload(client)
        self.assertEqual(sent["content"], f"<@&{ROLE_ID}> express haul")
        self.assertEqual(
            sent["allowed_mentions"], {"parse": [], "roles": [str(ROLE_ID)]}
        )
        self.assertIn("Express", sent["embeds"][0]["author"]["name"])

    def make_route_alliance_only(self):
        EveFreightRoute.objects.create(
            origin_location_id=1001,
            destination_location_id=1002,
            shadow_contracts=True,
        )

    @patch(CLIENT)
    def test_express_on_an_alliance_route_pings_without_details(self, client):
        self.make_route_alliance_only()
        self.contract(239316725, title="EXPRESS", reward=200_000_000)
        self.assertEqual(announce_new_contracts(self.now), 1)
        sent = self.sent_payload(client)
        self.assertEqual(sent["content"], f"<@&{ROLE_ID}> express haul")
        self.assertEqual(
            sent["allowed_mentions"], {"parse": [], "roles": [str(ROLE_ID)]}
        )
        self.assertIn("Express", sent["embeds"][0]["author"]["name"])
        for secret in (
            "Jita",
            "Amamake",
            "Issuer Pilot",
            "/777/",
            "200M",
            "1.25B",
            "120,000",
            "239316725",
        ):
            self.assertNotIn(secret, str(sent))
        # Announced once, like any other contract.
        self.assertEqual(announce_new_contracts(self.now), 0)

    @patch(CLIENT)
    def test_urgent_on_an_alliance_route_pings_without_details(self, client):
        self.make_fleet_commander()
        self.make_route_alliance_only()
        self.urgent()
        announce_new_contracts(self.now)
        sent = self.sent_payload(client)
        self.assertIn(f"<@&{ROLE_ID}>", sent["content"])
        self.assertEqual(sent["embeds"][0]["color"], URGENT_COLOR)
        self.assertNotIn("Jita", str(sent))

    @patch(CLIENT)
    def test_unpaid_express_on_an_alliance_route_stays_off_discord(
        self, client
    ):
        self.make_route_alliance_only()
        self.contract(1, title="EXPRESS", reward=10_000_000)
        self.assertEqual(announce_new_contracts(self.now), 0)
        client.return_value.create_message.assert_not_called()

    @patch(CLIENT)
    def test_express_by_price_pings_without_the_tag(self, client):
        # No EXPRESS in the description, issued for a listed corporation:
        # the reward check found the Express price paid, so it is Express,
        # not Corporation, and the role is pinged.
        self.contract(
            1,
            reward=200_000_000,
            for_corporation=True,
            issuer_corporation_id=98000001,
        )
        FreightContractCheck.objects.create(
            contract_id=1, expected_reward=200_000_000, express=True
        )
        announce_new_contracts(self.now)
        sent = self.sent_payload(client)
        self.assertIn(f"<@&{ROLE_ID}>", sent["content"])
        self.assertEqual(
            sent["embeds"][0]["author"]["name"],
            "Freight · Express courier contract",
        )

    @patch(CLIENT)
    def test_standard_and_corporation_contracts_ping_nobody(self, client):
        self.contract(1, reward=200_000_000)
        self.contract(
            2,
            reward=200_000_000,
            for_corporation=True,
            issuer_corporation_id=98000001,
        )
        FreightContractCheck.objects.create(
            contract_id=2, expected_reward=200_000_000, express=False
        )
        announce_new_contracts(self.now)
        for call in client.return_value.create_message.call_args_list:
            self.assertNotIn("content", call.kwargs["payload"])
