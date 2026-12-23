"""Freight History a page at a time, with a search over every contract (#3799)."""

from datetime import datetime, timedelta, timezone as dt_timezone

from django.contrib.auth.models import User
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from app.test import TestCase
from app.testing import auth_headers
from eveonline.models import (
    EveCharacter,
    EveCorporation,
    EveLocation,
    EvePlayer,
)
from freight.models import (
    FREIGHT_CONTRACT_TYPE,
    FREIGHT_CORPORATION_ID,
    FreightContract,
)
from freight.tests_contract_queue import HISTORY_URL, make_hauler
from groups.helpers.feature_access import clear_feature_cache

JITA, AMAMAKE = 1035000000001, 1035000000002


class FreightHistoryPageTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.addCleanup(clear_feature_cache)
        self.corp = EveCorporation.objects.create(
            corporation_id=FREIGHT_CORPORATION_ID,
            name="Freight Corp",
            ticker="FRT",
        )
        for location_id, name in ((JITA, "Jita"), (AMAMAKE, "Amamake")):
            EveLocation.objects.create(
                location_id=location_id,
                location_name=f"{name} - Depot",
                short_name=name,
                solar_system_id=30000142,
                solar_system_name=name,
            )
        self.hauler = User.objects.create(username="hauler")
        make_hauler(self.hauler)
        self._pilot("Auga Hauler", 82001, user=self.hauler)

    def _pilot(self, name, character_id, user=None):
        user = user or User.objects.create(username=name)
        main = EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=user
        )
        EvePlayer.objects.update_or_create(
            user=user,
            defaults={"primary_character": main, "nickname": user.username},
        )
        return user

    def _contract(self, contract_id, **fields):
        issued = datetime(2026, 12, 1, 9, tzinfo=dt_timezone.utc)
        values = {
            "corporation": self.corp,
            "type": FREIGHT_CONTRACT_TYPE,
            "assignee_id": FREIGHT_CORPORATION_ID,
            "status": "finished",
            "issuer_id": 99999,
            "start_location_id": JITA,
            "end_location_id": AMAMAKE,
            "volume": 1000,
            "reward": 1,
            "date_issued": issued,
            "date_completed": issued + timedelta(hours=contract_id),
        }
        return FreightContract.objects.create(
            contract_id=contract_id, **(values | fields)
        )

    def _page(self, user=None, **params):
        response = self.client.get(
            HISTORY_URL, params, **(auth_headers(user) if user else {})
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def _ids(self, user=None, **params):
        return [
            row["contract_id"] for row in self._page(user, **params)["items"]
        ]

    def test_pages_cover_every_contract_once_newest_first(self):
        for contract_id in range(1, 8):
            self._contract(contract_id)
        page = self._page(limit=3)
        self.assertEqual(
            (page["total"], page["limit"], page["offset"]), (7, 3, 0)
        )
        self.assertEqual(
            [self._ids(limit=3, offset=offset) for offset in (0, 3, 6, 9)],
            [[7, 6, 5], [4, 3, 2], [1], []],
        )

    def test_fifty_by_default_and_never_more_than_a_hundred(self):
        for contract_id in range(1, 53):
            self._contract(contract_id)
        page = self._page()
        self.assertEqual((len(page["items"]), page["total"]), (50, 52))
        for params in ({"limit": 101}, {"limit": 0}, {"offset": -1}):
            response = self.client.get(HISTORY_URL, params)
            self.assertEqual(response.status_code, 422, params)

    def test_contracts_delivered_at_the_same_moment_keep_one_order(self):
        same = datetime(2026, 12, 2, tzinfo=dt_timezone.utc)
        for contract_id in (3, 1, 2):
            self._contract(contract_id, date_completed=same)
        self.assertEqual(
            [self._ids(limit=1, offset=offset) for offset in range(3)],
            [[3], [2], [1]],
        )

    def test_no_contracts(self):
        for params in ({}, {"q": "jita"}):
            page = self._page(**params)
            self.assertEqual((page["items"], page["total"]), ([], 0))

    def test_open_contracts_and_ones_without_a_creator_are_left_out(self):
        self._contract(1)
        self._contract(2, issuer_id=0)
        self._contract(3, status="outstanding")
        page = self._page()
        self.assertEqual(page["total"], 1)
        self.assertEqual(self._ids(q="dec"), [1])

    def test_search_looks_past_the_first_page(self):
        self._contract(1, issuer_name="Hauling Customer")
        for contract_id in range(2, 6):
            self._contract(contract_id)
        page = self._page(limit=2, q="  CUSTOMER ")
        self.assertEqual(page["total"], 1)
        self.assertEqual(page["items"][0]["issuer_name"], "Hauling Customer")

    def test_search_results_come_in_pages_too(self):
        for contract_id in range(1, 6):
            self._contract(contract_id, issuer_name="Customer")
        self.assertEqual(self._page(q="customer", limit=2)["total"], 5)
        self.assertEqual(self._ids(q="customer", limit=2, offset=2), [3, 2])

    def test_search_by_what_the_row_shows(self):
        customer = self._pilot("Main Pilot", 81001)
        EveCharacter.objects.create(
            character_id=81002, character_name="Secret Alt", user=customer
        )
        self._contract(
            1, issuer_id=81002, issuer_name="Secret Alt", acceptor_id=82001
        )
        self._contract(
            2,
            volume=235_000,
            acceptor_id=FREIGHT_CORPORATION_ID,
            date_issued=datetime(2025, 3, 14, tzinfo=dt_timezone.utc),
        )
        for query, expected in (
            ("main pilot", [1]),
            ("auga", [1]),
            ("pilot auga", [1]),
            ("pilot corp", []),
            ("freight corp", [2]),
            ("235,000", [2]),
            ("235000", [2]),
            ("mar 14, 2025", [2]),
            ("dec 1, 2026", [1]),
            # The row shows the main, so an alt's name must not find it.
            ("secret", []),
            ("%", []),
        ):
            self.assertEqual(self._ids(q=query), expected, query)

    def test_a_date_finds_that_day_only(self):
        for contract_id, day in ((1, 1), (2, 11), (3, 21)):
            self._contract(
                contract_id,
                date_issued=datetime(2026, 12, day, tzinfo=dt_timezone.utc),
            )
        self.assertEqual(self._ids(q="Dec 1, 2026"), [1])
        self.assertEqual(self._ids(q="2026 dec 21,"), [3])

    def test_only_those_who_see_the_route_can_search_by_it(self):
        self._contract(1)
        for user in (None, self.user):
            self.assertEqual(self._ids(user, q="amamake"), [])
            self.assertEqual(self._page(user, q="jita")["total"], 0)
        self.assertEqual(self._ids(self.hauler, q="jita amamake"), [1])

    def test_missing_fields_do_not_break_the_search(self):
        self._contract(
            1,
            volume=None,
            date_issued=None,
            start_location_id=None,
            end_location_id=None,
            issuer_name="Nobody",
        )
        self.assertEqual(self._ids(self.hauler, q="nobody"), [1])

    def test_queries_do_not_grow_with_the_contracts(self):
        self._pilot("Main Pilot", 81001)
        self._contract(1, issuer_id=81001, acceptor_id=82001)
        for params in ({}, {"q": "pilot"}):
            self._page(self.hauler, **params)  # warm the feature cache
            with CaptureQueriesContext(connection) as few:
                self._page(self.hauler, **params)
            start = FreightContract.objects.count() + 1
            for contract_id in range(start, start + 20):
                self._pilot(f"Pilot {contract_id}", 90000 + contract_id)
                self._contract(
                    contract_id,
                    issuer_id=90000 + contract_id,
                    acceptor_id=82001,
                )
            with CaptureQueriesContext(connection) as many:
                self._page(self.hauler, **params)
            self.assertEqual(len(many), len(few), params)
