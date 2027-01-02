import importlib

from django.apps import apps as django_apps
from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone
from datetime import timedelta
from unittest.mock import patch

from app.testing import auth_headers, make_community_member
from eveonline.models import (
    EveCorporation,
    EveCorporationContract,
    EveLocation,
)

from buyback.models import (
    BUYBACK_CONTRACT_TYPE,
    BUYBACK_CORPORATION_ID,
    BuybackContract,
    EveBuybackSettings,
)

BASE_URL = "/api/buyback"

accepted_locations_migration = importlib.import_module(
    "buyback.migrations.0015_accepted_locations"
)


class BuybackContractProxyTestCase(TestCase):
    """Verify BuybackContract filters EveCorporationContract correctly."""

    def setUp(self):
        super().setUp()
        self.corp = EveCorporation.objects.create(
            corporation_id=BUYBACK_CORPORATION_ID,
            name="Minmatar Extraction Company",
            ticker="M-EXC",
        )
        self.other_corp = EveCorporation.objects.create(
            corporation_id=12345,
            name="Other Corp",
            ticker="OTH",
        )

    def _make_contract(self, corporation=None, **overrides):
        defaults = {
            "corporation": corporation or self.corp,
            "type": BUYBACK_CONTRACT_TYPE,
            "status": "outstanding",
            "issuer_id": 99999,
            "assignee_id": BUYBACK_CORPORATION_ID,
            "start_location_id": 100001,
            "end_location_id": 100001,
            "volume": 5000,
            "price": 100000000,
            "title": "https://janice.e-351.com/a/test",
            "date_issued": timezone.now(),
        }
        defaults.update(overrides)
        return EveCorporationContract.objects.create(**defaults)

    def test_proxy_includes_contracts_synced_under_another_corp(self):
        """Assignee is M-EXC even if another corp's ESI ingest stored the row."""
        self._make_contract(contract_id=1)
        self._make_contract(contract_id=2, corporation=self.other_corp)
        self.assertEqual(BuybackContract.objects.count(), 2)
        self.assertEqual(
            set(BuybackContract.objects.values_list("contract_id", flat=True)),
            {1, 2},
        )

    def test_proxy_filters_to_item_exchange_type(self):
        self._make_contract(contract_id=1)
        self._make_contract(contract_id=2, type="courier")
        self.assertEqual(BuybackContract.objects.count(), 1)

    def test_proxy_filters_to_assignee(self):
        self._make_contract(contract_id=1)
        self._make_contract(contract_id=2, assignee_id=77777)
        self.assertEqual(BuybackContract.objects.count(), 1)

    def test_active_queryset(self):
        self._make_contract(contract_id=1, status="outstanding")
        self._make_contract(contract_id=2, status="in_progress")
        self._make_contract(contract_id=3, status="finished")
        self._make_contract(contract_id=4, status="expired")
        self.assertEqual(BuybackContract.objects.active().count(), 2)

    def test_active_and_stats_leave_out_expired_contracts(self):
        """ESI keeps an expired contract outstanding until it is cleared."""
        now = timezone.now()
        self._make_contract(
            contract_id=1, date_expired=now - timedelta(minutes=1)
        )
        self._make_contract(contract_id=2, date_expired=now + timedelta(1))
        self._make_contract(contract_id=3, date_expired=None)
        self.assertCountEqual(
            BuybackContract.objects.active().values_list(
                "contract_id", flat=True
            ),
            [2, 3],
        )
        stats = self.client.get(f"{BASE_URL}/contracts/stats").json()
        self.assertEqual(stats["outstanding_count"], 2)
        self.assertEqual(stats["outstanding_isk"], 200000000)

    def test_finished_queryset(self):
        self._make_contract(contract_id=1, status="outstanding")
        self._make_contract(contract_id=2, status="finished")
        self._make_contract(contract_id=3, status="finished")
        self.assertEqual(BuybackContract.objects.finished().count(), 2)


class BuybackSettingsEndpointTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        super().setUp()
        self.location = EveLocation.objects.create(
            location_id=1044444444444,
            location_name="Amo - Minmatar Ore Reprocessing",
            solar_system_id=30002788,
            solar_system_name="Amo",
            short_name="Amo",
        )
        # The migration skips seeding in tests; seed the stations here.
        accepted_locations_migration.seed_accepted_locations(django_apps)

    def test_get_settings_defaults(self):
        response = self.client.get(f"{BASE_URL}/settings")
        self.assertEqual(200, response.status_code)
        data = response.json()
        # Active requires a configured location.
        self.assertFalse(data["active"])
        self.assertEqual(data["corporation_id"], BUYBACK_CORPORATION_ID)
        self.assertEqual(data["assignee_name"], "Minmatar Extraction Company")
        self.assertTrue(
            any(
                "supply-chain" in category.lower()
                or "import" in category.lower()
                for category in data["accepted_categories"]
            )
        )
        self.assertEqual(data["exclusions"], [])
        self.assertEqual(data["accepted_items"], [])
        self.assertEqual(data["rate_rules"]["ore_refine"], 0.85)
        self.assertEqual(data["rate_rules"]["demand_jita_buy"], 1.0)
        self.assertEqual(data["rate_rules"]["surplus_jita_buy"], 0.9)
        self.assertIsNone(data["location"])

    def test_get_settings_with_location(self):
        settings = EveBuybackSettings.load()
        settings.location = self.location
        settings.save()
        response = self.client.get(f"{BASE_URL}/settings")
        self.assertEqual(200, response.status_code)
        data = response.json()
        self.assertTrue(data["active"])
        self.assertEqual(
            data["location"]["name"], "Amo - Minmatar Ore Reprocessing"
        )
        self.assertEqual(data["location"]["short_name"], "Amo")
        self.assertEqual(
            data["location"]["location_id"], self.location.location_id
        )

    def test_locations_lists_main_then_extra(self):
        settings = EveBuybackSettings.load()
        settings.location = self.location
        settings.save()
        data = self.client.get(f"{BASE_URL}/settings").json()
        ids = [loc["location_id"] for loc in data["locations"]]
        self.assertEqual(ids[0], self.location.location_id)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn(60014131, ids)
        self.assertIn(1055209321122, ids)

    def test_main_location_not_repeated_when_also_extra(self):
        settings = EveBuybackSettings.load()
        settings.location = self.location
        settings.save()
        settings.extra_locations.add(self.location)
        data = self.client.get(f"{BASE_URL}/settings").json()
        ids = [loc["location_id"] for loc in data["locations"]]
        self.assertEqual(ids.count(self.location.location_id), 1)

    def test_migration_added_stations(self):
        settings = EveBuybackSettings.load()
        thukker = settings.extra_locations.get(location_id=60014131)
        self.assertFalse(thukker.is_structure)
        self.assertEqual(thukker.solar_system_name, "Auner")
        hydra = settings.extra_locations.get(location_id=1055209321122)
        self.assertTrue(hydra.is_structure)

    def test_no_location_means_no_locations(self):
        settings = EveBuybackSettings.load()
        settings.extra_locations.clear()
        data = self.client.get(f"{BASE_URL}/settings").json()
        self.assertEqual(data["locations"], [])


class BuybackContractsEndpointTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        super().setUp()
        public_data = patch("eveonline.signals.update_character_public_data")
        public_data.start()
        self.addCleanup(public_data.stop)
        self.member = make_community_member(
            User.objects.create(username="member")
        )
        self.corp = EveCorporation.objects.create(
            corporation_id=BUYBACK_CORPORATION_ID,
            name="Minmatar Extraction Company",
            ticker="M-EXC",
        )
        EveLocation.objects.create(
            location_id=100001,
            location_name="Amo - Minmatar Ore Reprocessing",
            solar_system_id=30002788,
            solar_system_name="Amo",
            short_name="Amo",
        )

    def _make_contract(self, **overrides):
        defaults = {
            "corporation": self.corp,
            "type": BUYBACK_CONTRACT_TYPE,
            "status": "outstanding",
            "issuer_id": 99999,
            "assignee_id": BUYBACK_CORPORATION_ID,
            "start_location_id": 100001,
            "end_location_id": 100001,
            "volume": 5000,
            "price": 100000000,
            "title": "https://janice.e-351.com/a/test",
            "date_issued": timezone.now(),
        }
        defaults.update(overrides)
        return EveCorporationContract.objects.create(**defaults)

    def test_get_active_contracts(self):
        self._make_contract(contract_id=12345)
        response = self._get_contracts(self.member)
        self.assertEqual(200, response.status_code)
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["contract_id"], 12345)
        self.assertEqual(data[0]["price"], 100000000)
        self.assertEqual(data[0]["location_name"], "Amo")
        self.assertEqual(data[0]["title"], "https://janice.e-351.com/a/test")

    def test_get_active_contracts_keeps_unknown_issuer(self):
        """External issuers may not exist as EveCharacter; still return the row."""
        self._make_contract(contract_id=12345, issuer_id=1825797880)
        response = self._get_contracts(self.member)
        self.assertEqual(200, response.status_code)
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["contract_id"], 12345)
        self.assertEqual(data[0]["issuer_id"], 1825797880)
        self.assertEqual(data[0]["issuer_character_name"], "Unknown")

    def test_only_members_get_the_contracts(self):
        self._make_contract(contract_id=1)
        stranger = User.objects.create(username="stranger")
        self.assertEqual(self._get_contracts(None).status_code, 401)
        response = self._get_contracts(stranger)
        self.assertEqual(response.status_code, 403)
        self.assertIn("Only members", response.json()["detail"])

    def test_the_old_finished_list_is_gone(self):
        """`/history` replaced it, and that one checks who is asking."""
        response = self.client.get(f"{BASE_URL}/contracts/history")
        self.assertEqual(response.status_code, 404)

    def _get_contracts(self, viewer):
        headers = auth_headers(viewer) if viewer else {}
        return self.client.get(f"{BASE_URL}/contracts", **headers)

    def test_stats_in_out(self):
        self._make_contract(
            contract_id=1, status="outstanding", price=50_000_000
        )
        self._make_contract(
            contract_id=2,
            status="finished",
            price=75_000_000,
            date_issued=timezone.now() - timedelta(hours=2),
            date_completed=timezone.now(),
        )
        response = self.client.get(f"{BASE_URL}/contracts/stats")
        self.assertEqual(200, response.status_code)
        data = response.json()
        self.assertEqual(data["outstanding_count"], 1)
        self.assertEqual(data["outstanding_isk"], 50_000_000)
        self.assertEqual(data["finished_count"], 1)
        self.assertEqual(data["finished_isk"], 75_000_000)
        self.assertIsNotNone(data["average_processing_seconds"])
        self.assertEqual(data["window_days"], 30)
