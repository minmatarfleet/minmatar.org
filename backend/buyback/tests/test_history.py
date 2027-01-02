"""GET /api/buyback/history: sales and purchases in one list."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.test import TestCase
from app.testing import auth_headers, make_community_member
from buyback.models import (
    BUYBACK_CONTRACT_TYPE,
    BUYBACK_CORPORATION_ID,
    BuybackLedgerEntry,
    BuybackPurchaseOrder,
    BuybackPurchaseOrderLine,
    EveBuybackSettings,
)
from buyback.tests.helpers import BASE_URL, ensure_type
from eveonline.helpers.characters import set_primary_character
from eveonline.models import (
    EveCharacter,
    EveCorporation,
    EveCorporationContract,
    EveLocation,
)

URL = f"{BASE_URL}/history"
AMO = 1040765104287


class BuybackHistoryTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.now = timezone.now()
        self.corp = EveCorporation.objects.create(
            corporation_id=BUYBACK_CORPORATION_ID,
            name="Minmatar Extraction Company",
            ticker="M-EXC",
        )
        amo = EveLocation.objects.create(
            location_id=AMO,
            location_name="Amo - Minmatar Ore Reprocessing",
            solar_system_id=30002526,
            solar_system_name="Amo",
            short_name="Amo",
        )
        settings = EveBuybackSettings.load()
        settings.location = amo
        settings.save()
        self.seller = self._pilot("seller", 1001, "Sten Orlo", alt=1002)
        self.buyer = self._pilot("buyer", 2001, "Arda Vell")
        self.team = self._pilot("team", 3001, "Mira Tash")
        self.reader = make_community_member(
            User.objects.create(username="reader")
        )
        self.water = ensure_type(
            type_id=3645,
            name="Water",
            group_id=1042,
            group_name="Basic Commodities - Tier 1",
            category_id=43,
            category_name="Planetary Commodities",
        )
        self.water.volume = 0.5
        self.water.save()

    def _pilot(self, username, character_id, name, alt=None):
        user = User.objects.create(username=username)
        main = EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=user
        )
        set_primary_character(user, main)
        if alt:
            EveCharacter.objects.create(
                character_id=alt, character_name=f"{name} Alt", user=user
            )
        return user

    def _contract(self, contract_id, *, days=1, status="finished", **extra):
        issued = self.now - timedelta(days=days)
        values = {
            "contract_id": contract_id,
            "corporation": self.corp,
            "type": BUYBACK_CONTRACT_TYPE,
            "status": status,
            "issuer_id": 1002,
            "assignee_id": BUYBACK_CORPORATION_ID,
            "acceptor_id": 3001 if status == "finished" else None,
            "start_location_id": AMO,
            "volume": 28840,
            "price": 412431200,
            "date_issued": issued,
            "date_completed": (
                issued + timedelta(hours=18) if status == "finished" else None
            ),
        }
        values.update(extra)
        return EveCorporationContract.objects.create(**values)

    def _bought(self, contract_id, **extra):
        """A contract from buyback to whoever bought the stock."""
        values = {
            "issuer_id": 3001,
            "issuer_corporation_id": BUYBACK_CORPORATION_ID,
            "assignee_id": 2001,
            "acceptor_id": None,
        }
        return self._contract(contract_id, **{**values, **extra})

    def _order(self, status="pending", user=None, **extra):
        order = BuybackPurchaseOrder.objects.create(
            status=status,
            created_by=user or self.buyer,
            character_id=2001,
            character_name="Arda Vell",
            paste="Water\t100",
            contract_total=184200000,
            sell_price_basis="jita_split",
            sell_markup=0,
            **extra,
        )
        BuybackPurchaseOrderLine.objects.create(
            order=order,
            eve_type=self.water,
            name="Water",
            quantity=100,
            unit_price=Decimal("1842000"),
            line_total=Decimal("184200000"),
        )
        return order

    def _get(self, user=None, **params):
        """The history as ``user`` sees it: by default a member who traded
        nothing."""
        return self._get_as(user or self.reader, **params)

    def _get_as(self, user, **params):
        headers = auth_headers(user) if user else {}
        response = self.client.get(URL, params, **headers)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_a_sale_shows_the_seller_by_their_main(self):
        self._contract(1, status="outstanding")
        self._contract(2)
        data = self._get()
        [waiting], [done] = data["outstanding"], data["finished"]
        for row in (waiting, done):
            self.assertEqual(row["kind"], "sell")
            self.assertEqual(
                (row["pilot_id"], row["pilot_name"]), (1001, "Sten Orlo")
            )
            self.assertEqual(row["location_name"], "Amo")
            self.assertEqual((row["volume"], row["price"]), (28840, 412431200))
        self.assertIsNone(waiting["accepted_by_id"])
        self.assertEqual(done["accepted_by_name"], "Mira Tash")

    def test_a_purchase_shows_the_buyer_and_who_handled_it(self):
        self._bought(5)
        [row] = self._get()["finished"]
        self.assertEqual((row["kind"], row["source"]), ("buy", "contract"))
        self.assertEqual(row["pilot_name"], "Arda Vell")
        self.assertEqual(row["accepted_by_name"], "Mira Tash")

    def test_a_corporation_can_buy(self):
        EveCorporation.objects.create(
            corporation_id=555, name="Buyers Inc", ticker="BUY"
        )
        self._bought(5, assignee_id=555)
        [row] = self._get()["finished"]
        self.assertEqual(row["pilot_name"], "Buyers Inc")
        self.assertTrue(row["pilot_is_corporation"])

    def test_a_buyer_not_on_the_site_keeps_the_name_the_sync_stored(self):
        self._bought(5, assignee_id=777)
        BuybackLedgerEntry.objects.create(
            reason=BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            eve_type=self.water,
            quantity=1,
            occurred_at=self.now,
            source_id="5:1",
            counterparty_id=777,
            counterparty_name="Stranger",
            counterparty_kind="character",
        )
        [row] = self._get()["finished"]
        self.assertEqual(
            (row["pilot_id"], row["pilot_name"]), (777, "Stranger")
        )
        self.assertFalse(row["pilot_is_corporation"])

    def test_a_market_sale_is_a_purchase(self):
        BuybackLedgerEntry.objects.create(
            reason=BuybackLedgerEntry.Reason.SOLD_ORDER,
            eve_type=self.water,
            quantity=300,
            occurred_at=self.now,
            isk_total=Decimal("90000"),
            source_id="tx1",
            location_id=AMO,
            counterparty_id=1002,
            counterparty_name="Sten Orlo Alt",
            counterparty_kind="character",
        )
        [row] = self._get()["finished"]
        self.assertEqual((row["kind"], row["source"]), ("buy", "market"))
        self.assertEqual(row["pilot_name"], "Sten Orlo")
        self.assertEqual((row["volume"], row["price"]), (150, 90000))

    def _trades(self):
        """Two sales by the seller and one each of a purchase and a market
        order by the buyer."""
        self._contract(1, status="outstanding")
        self._contract(2)
        self._bought(5)
        self._bought(6, status="outstanding")
        return BuybackLedgerEntry.objects.create(
            reason=BuybackLedgerEntry.Reason.SOLD_ORDER,
            eve_type=self.water,
            quantity=300,
            occurred_at=self.now,
            isk_total=Decimal("90000"),
            source_id="order:9",
            location_id=AMO,
            counterparty_id=2001,
            counterparty_name="Arda Vell",
        )

    def test_a_signed_out_visitor_sees_the_figures_and_no_trades(self):
        self._trades()
        data = self._get_as(None)
        self.assertEqual((data["outstanding"], data["finished"]), ([], []))
        self.assertEqual(data["finished_total"], 0)
        self.assertTrue(data["own_only"])
        self.assertEqual(data["stats"]["outstanding_count"], 2)
        self.assertEqual(data["stats"]["finished_count"], 3)

    def test_a_pilot_outside_the_alliance_sees_only_their_own_trades(self):
        market = self._trades()
        stranger = User.objects.create(username="stranger")
        for user, outstanding, finished in (
            (self.seller, [1], [2]),
            (self.buyer, [6], [5, market.pk]),
            (stranger, [], []),
        ):
            data = self._get_as(user)
            self.assertEqual(
                [row["id"] for row in data["outstanding"]], outstanding
            )
            self.assertCountEqual(
                [row["id"] for row in data["finished"]], finished
            )
            self.assertEqual(data["finished_total"], len(finished))
            self.assertTrue(data["own_only"])

    def test_members_and_the_buyback_team_see_every_trade(self):
        self._trades()
        EveBuybackSettings.load().coordinators.add(self.team)
        militia = make_community_member(
            User.objects.create(username="militia"), "Militia"
        )
        for user in (self.reader, self.team, militia):
            data = self._get_as(user)
            self.assertEqual(len(data["outstanding"]), 2)
            self.assertEqual(data["finished_total"], 3)
            self.assertFalse(data["own_only"])

    def test_a_pending_order_shows_only_to_its_pilot_and_the_team(self):
        order = self._order()
        EveBuybackSettings.load().coordinators.add(self.team)
        for user, sees, manages in (
            (None, False, False),
            (self.seller, False, False),
            (self.buyer, True, False),
            (self.team, True, True),
        ):
            data = self._get_as(user)
            ids = [row["id"] for row in data["outstanding"]]
            self.assertEqual(ids, [order.pk] if sees else [], user)
            self.assertEqual(data["can_manage"], manages)
            self.assertEqual(
                data["stats"]["outstanding_count"], 1 if sees else 0
            )
        [row] = self._get(self.buyer)["outstanding"]
        self.assertEqual((row["kind"], row["source"]), ("buy", "order"))
        self.assertEqual((row["volume"], row["location_name"]), (50, "Amo"))
        self.assertEqual(row["order"]["lines"][0]["name"], "Water")

    def test_an_order_whose_contract_is_up_shows_once(self):
        make_community_member(self.buyer)
        order = self._order()
        self._bought(5, status="outstanding")
        self._bought(6, status="outstanding", assignee_id=1002)
        rows = self._get(self.buyer)["outstanding"]
        self.assertEqual(
            {(row["source"], row["id"]) for row in rows},
            {("order", order.pk), ("contract", 6)},
        )

    def test_expired_contracts_are_not_outstanding(self):
        """ESI keeps an expired contract outstanding until it is cleared."""
        past = self.now - timedelta(minutes=1)
        ahead = self.now + timedelta(days=1)
        self._contract(1, status="outstanding", date_expired=past)
        self._contract(2, status="outstanding", date_expired=ahead)
        self._contract(3, status="outstanding", date_expired=None)
        self._contract(4, status="in_progress", date_expired=past)
        self._bought(5, status="outstanding", date_expired=past)
        self._bought(6, status="outstanding", date_expired=ahead)
        data = self._get()
        self.assertCountEqual(
            [row["id"] for row in data["outstanding"]], [2, 3, 4, 6]
        )
        self.assertEqual(data["stats"]["outstanding_count"], 4)

    def test_the_type_filter_keeps_the_counts(self):
        make_community_member(self.buyer)
        self._contract(1, status="outstanding")
        self._contract(2)
        self._bought(5)
        self._order()
        for kind in ("sell", "buy"):
            data = self._get(self.buyer, kind=kind)
            rows = data["outstanding"] + data["finished"]
            self.assertEqual([row["kind"] for row in rows], [kind, kind])
            self.assertEqual(data["finished_total"], 1)
            self.assertEqual(data["stats"]["outstanding_count"], 2)
            self.assertEqual(data["stats"]["finished_count"], 2)
        response = self.client.get(URL, {"kind": "gift"})
        self.assertEqual(response.status_code, 422)

    def test_finished_pages_mix_sales_and_purchases_by_date(self):
        self._contract(1, days=4)
        self._bought(2, days=3)
        self._contract(3, days=2)
        self._contract(4, days=1, status="deleted")
        first = self._get(limit=2)
        self.assertEqual([row["id"] for row in first["finished"]], [3, 2])
        self.assertEqual(first["finished_total"], 3)
        second = self._get(limit=2, offset=2)
        self.assertEqual([row["id"] for row in second["finished"]], [1])

    def test_stats_count_the_last_30_days(self):
        self._contract(1, days=2)
        self._contract(2, days=60)
        self._bought(3, days=2)
        stats = self._get()["stats"]
        self.assertEqual(stats["finished_count"], 2)
        self.assertEqual(stats["average_processing_seconds"], 18 * 3600)
        self.assertIsNotNone(stats["updated_at"])

    def test_empty(self):
        data = self._get()
        self.assertEqual((data["outstanding"], data["finished"]), ([], []))
        self.assertIsNone(data["stats"]["average_processing_seconds"])

    def test_a_link_to_a_closed_order_returns_it(self):
        done = self._order(
            status="completed",
            completed_by=self.team,
            completed_at=self.now,
        )
        data = self._get(self.buyer, order=done.pk)
        self.assertEqual(data["linked_order"]["id"], done.pk)
        self.assertEqual(data["linked_order"]["accepted_by_name"], "Mira Tash")
        for user in (None, self.seller):
            data = self._get_as(user, order=done.pk)
            self.assertIsNone(data["linked_order"])
            self.assertTrue(data["linked_order_missing"])

    def test_queries_do_not_grow_with_the_rows(self):
        make_community_member(self.buyer)

        def add(start):
            self._contract(start)
            self._contract(start + 1, status="outstanding")
            self._bought(start + 2)
            self._order()

        def queries():
            with CaptureQueriesContext(connection) as captured:
                self._get(self.buyer)
            return len(captured)

        add(10)
        self._get(self.buyer)
        few = queries()
        for start in (20, 30, 40, 50):
            add(start)
        self.assertEqual(queries(), few)
