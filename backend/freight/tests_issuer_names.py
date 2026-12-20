"""Freight contract issuers are named at sync, not on the page (#3511)."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

from celery.schedules import crontab
from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from app.testing import auth_headers
from eveonline.client import EsiResponse
from eveonline.helpers.characters import set_primary_character
from eveonline.models import (
    EveCharacter,
    EveCorporation,
    EveCorporationContract,
)
from eveonline.tasks.corporations import sync_freight_contracts
from freight.helpers import issuer_names
from freight.helpers.issuer_names import fill_issuer_names
from freight.models import (
    FREIGHT_CONTRACT_TYPE,
    FREIGHT_CORPORATION_ID,
)
from freight.tests_contract_queue import make_hauler
from groups.helpers.feature_access import clear_feature_cache

CONTRACTS_URL = "/api/freight/contracts"


def names_response(rows):
    return EsiResponse(response_code=200, data=rows)


def resolver(known):
    """A fake /universe/names/: 404 for the whole call when any id is
    unknown, as ESI does."""

    def resolve(ids):
        if any(i not in known for i in ids):
            return EsiResponse(response_code=404)
        return names_response(
            [{"id": i, "name": known[i], "category": "character"} for i in ids]
        )

    return resolve


class IssuerNamesTestCase(TestCase):
    def setUp(self):
        super().setUp()
        public_data = patch("eveonline.signals.update_character_public_data")
        public_data.start()
        self.addCleanup(public_data.stop)
        self.addCleanup(clear_feature_cache)
        self.corp = EveCorporation.objects.create(
            corporation_id=FREIGHT_CORPORATION_ID,
            name="Freight Corp",
            ticker="FRT",
        )
        esi = patch.object(issuer_names, "EsiClient")
        self.esi_class = esi.start()
        self.addCleanup(esi.stop)
        self.esi = MagicMock()
        self.esi_class.return_value = self.esi

    def _contract(self, contract_id, issuer_id, **kw):
        fields = {
            "contract_id": contract_id,
            "corporation": self.corp,
            "type": FREIGHT_CONTRACT_TYPE,
            "assignee_id": FREIGHT_CORPORATION_ID,
            "status": "outstanding",
            "issuer_id": issuer_id,
            "start_location_id": 100001,
            "end_location_id": 100002,
            "reward": 10_000_000,
            "date_issued": timezone.now() - timedelta(hours=1),
        }
        fields.update(kw)
        return EveCorporationContract.objects.create(**fields)

    def _name(self, contract_id):
        return EveCorporationContract.objects.get(
            contract_id=contract_id
        ).issuer_name

    def test_names_from_esi_in_one_call_per_batch(self):
        self._contract(1, 77777)
        self._contract(2, 77777)
        self._contract(3, 88888)
        self.esi.resolve_universe_names.side_effect = resolver(
            {77777: "Hauling Customer", 88888: "Other Customer"}
        )

        self.assertEqual(fill_issuer_names(), 3)

        self.esi.resolve_universe_names.assert_called_once_with([77777, 88888])
        self.assertEqual(self._name(1), "Hauling Customer")
        self.assertEqual(self._name(2), "Hauling Customer")
        self.assertEqual(self._name(3), "Other Customer")

    def test_named_contracts_are_not_asked_again(self):
        self._contract(1, 77777, issuer_name="Hauling Customer")

        self.assertEqual(fill_issuer_names(), 0)
        self.esi.resolve_universe_names.assert_not_called()

    def test_site_characters_need_no_esi_call(self):
        EveCharacter.objects.create(
            character_id=81001, character_name="Site Pilot"
        )
        self._contract(1, 81001)

        fill_issuer_names()

        self.esi.resolve_universe_names.assert_not_called()
        self.assertEqual(self._name(1), "Site Pilot")

    def test_batches_of_one_thousand(self):
        ids = list(range(90_000_000, 90_001_500))
        known = {i: f"Pilot {i}" for i in ids}
        for index, issuer_id in enumerate(ids):
            self._contract(index + 1, issuer_id)
        self.esi.resolve_universe_names.side_effect = resolver(known)

        fill_issuer_names()

        sizes = sorted(
            len(call.args[0])
            for call in self.esi.resolve_universe_names.call_args_list
        )
        self.assertEqual(sizes, [500, 1000])
        self.assertEqual(self._name(1500), f"Pilot {ids[-1]}")

    def test_an_unknown_id_is_isolated_and_not_asked_again(self):
        """One id ESI doesn't know fails the whole call with a 404. The
        batch is split until it is alone; the others still get names, and
        it is stored as "" so the next sync skips it."""
        for issuer_id in (70001, 70002, 70003, 70004):
            self._contract(issuer_id, issuer_id)
        self.esi.resolve_universe_names.side_effect = resolver(
            {70001: "A", 70002: "B", 70004: "D"}
        )

        fill_issuer_names()

        self.assertEqual(self._name(70001), "A")
        self.assertEqual(self._name(70002), "B")
        self.assertEqual(self._name(70003), "")
        self.assertEqual(self._name(70004), "D")

        self.esi.resolve_universe_names.reset_mock()
        self.assertEqual(fill_issuer_names(), 0)
        self.esi.resolve_universe_names.assert_not_called()

    def test_404s_per_run_are_capped(self):
        """Many unknown ids never spend more than MAX_NOT_FOUND_PER_RUN
        errors in one run; the rest stay unnamed for the next sync."""
        ids = list(range(60_001, 60_065))
        for issuer_id in ids:
            self._contract(issuer_id, issuer_id)
        self.esi.resolve_universe_names.side_effect = resolver({})

        fill_issuer_names()

        self.assertEqual(
            self.esi.resolve_universe_names.call_count,
            issuer_names.MAX_NOT_FOUND_PER_RUN,
        )
        self.assertTrue(
            EveCorporationContract.objects.filter(
                issuer_name__isnull=True
            ).exists()
        )
        # Depth first: each run still isolates (and stops asking about) some.
        self.assertTrue(
            EveCorporationContract.objects.filter(issuer_name="").exists()
        )

    def test_an_id_esi_omits_is_stored_blank(self):
        """ESI answers but names no character for the id (another
        category): stored as "" so it is not asked again."""
        self._contract(1, 77777)
        self.esi.resolve_universe_names.return_value = names_response(
            [{"id": 77777, "name": "A Corp", "category": "corporation"}]
        )

        fill_issuer_names()

        self.assertEqual(self._name(1), "")

    def test_esi_errors_leave_names_for_the_next_sync(self):
        self._contract(1, 77777)
        self.esi.resolve_universe_names.return_value = EsiResponse(
            response_code=502
        )

        self.assertEqual(fill_issuer_names(), 0)
        self.assertIsNone(self._name(1))

    def test_no_esi_call_while_error_limited(self):
        self._contract(1, 77777)
        with patch.object(
            issuer_names.esi_gate, "pause_remaining", return_value=30
        ):
            fill_issuer_names()

        self.esi.resolve_universe_names.assert_not_called()
        self.assertIsNone(self._name(1))

    def test_other_contracts_are_left_alone(self):
        self._contract(1, 77777, type="item_exchange")
        self._contract(2, 77777, assignee_id=12345)

        self.assertEqual(fill_issuer_names(), 0)
        self.esi.resolve_universe_names.assert_not_called()

    @patch(
        "eveonline.tasks.corporations.get_esi_downtime_countdown",
        return_value=0,
    )
    @patch(
        "eveonline.tasks.corporations.refresh_corporation_contracts",
        return_value=0,
    )
    def test_the_freight_sync_names_issuers(self, *_mocks):
        """The 5-minute freight sync names new contracts, and fills the
        ones synced before names were stored (the backfill)."""
        self._contract(1, 77777)
        self.esi.resolve_universe_names.side_effect = resolver(
            {77777: "Hauling Customer"}
        )

        sync_freight_contracts()

        self.assertEqual(self._name(1), "Hauling Customer")

    @patch(
        "eveonline.tasks.corporations.get_esi_downtime_countdown",
        return_value=0,
    )
    @patch(
        "eveonline.tasks.corporations.refresh_corporation_contracts",
        return_value=0,
    )
    def test_a_naming_failure_does_not_break_the_sync(self, *_mocks):
        with patch(
            "freight.helpers.issuer_names.fill_issuer_names",
            side_effect=RuntimeError("boom"),
        ):
            self.assertEqual(sync_freight_contracts(), 0)

    def test_the_page_shows_the_stored_name_without_esi(self):
        """The contracts page reads the stored name and never calls ESI."""
        hauler = User.objects.create(username="hauler")
        make_hauler(hauler)
        self._contract(1, 77777, issuer_name="Hauling Customer")
        self._contract(2, 88888)
        client = Client()
        with patch(
            "eveonline.client.EsiClient.resolve_universe_names"
        ) as names:
            response = client.get(CONTRACTS_URL, **auth_headers(hauler))

        names.assert_not_called()
        self.assertEqual(response.status_code, 200)
        rows = {row["contract_id"]: row for row in response.json()}
        self.assertEqual(rows[1]["issuer_name"], "Hauling Customer")
        self.assertIsNone(rows[1]["issuer_character_name"])
        self.assertEqual(rows[1]["issuer_id"], 77777)
        self.assertIsNone(rows[2]["issuer_name"])

    def test_a_pilot_on_the_site_is_shown_by_their_main_only(self):
        hauler = User.objects.create(username="hauler2")
        make_hauler(hauler)
        member = User.objects.create(username="customer")
        main = EveCharacter.objects.create(
            character_id=66667, character_name="Customer Main", user=member
        )
        EveCharacter.objects.create(
            character_id=66666, character_name="Customer Alt", user=member
        )
        set_primary_character(member, main)
        self._contract(3, 66666, issuer_name="Customer Alt")
        rows = {
            row["contract_id"]: row
            for row in Client()
            .get(CONTRACTS_URL, **auth_headers(hauler))
            .json()
        }
        self.assertIsNone(rows[3]["issuer_name"])
        self.assertEqual(rows[3]["issuer_character_name"], "Customer Main")

    def test_the_history_export_is_for_freighters(self):
        outsider = User.objects.create(username="outsider-csv")
        response = Client().get(
            f"{CONTRACTS_URL}/history/csv", **auth_headers(outsider)
        )
        self.assertEqual(response.status_code, 403)
        hauler = User.objects.create(username="hauler3")
        make_hauler(hauler)
        response = Client().get(
            f"{CONTRACTS_URL}/history/csv", **auth_headers(hauler)
        )
        self.assertEqual(response.status_code, 200)


class FreightSyncScheduleTests(TestCase):
    def test_the_freight_sync_polls_every_five_minutes(self):
        """ESI caches corporation contracts for 5 minutes: the sync runs
        on that cache, and a copy queued too long drops before the next."""
        # pylint: disable-next=import-outside-toplevel
        from app.settings_celery import CELERYBEAT_SCHEDULE

        entry = CELERYBEAT_SCHEDULE["[Corporations] Sync freight contracts"]
        self.assertEqual(entry["schedule"], crontab(minute="*/5"))
        self.assertEqual(entry["options"]["expire_seconds"], 5 * 60)
        self.assertEqual(sync_freight_contracts.exclusive, 5 * 60)
