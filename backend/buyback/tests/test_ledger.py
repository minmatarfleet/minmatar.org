"""Tests for buyback stock ledger helpers and endpoints."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase
from django.utils import timezone
from eveuniverse.models import EveTypeMaterial

from app.testing import auth_headers, make_community_member
from buyback.helpers.contracts_ledger import (
    classify_contract_direction,
    sync_contract_ledger_entries,
    upsert_ledger_from_contract_items,
)
from buyback.helpers.hangar import quantities_from_assets
from buyback.helpers.metrics import assign_demand_statuses
from buyback.helpers.remaining import remaining_sale_quantities
from buyback.helpers.sell_orders import sync_sold_order_ledger_entries
from buyback.helpers.stock_stats import compute_turnover_value
from buyback.helpers.unknown import emit_unknown_from_snapshots
from buyback.helpers.valuation import batch_estimate_guide_isk
from buyback.models import (
    BUYBACK_CONTRACT_TYPE,
    BUYBACK_CORPORATION_ID,
    BuybackAcceptedItem,
    BuybackHangarSnapshot,
    BuybackLedgerEntry,
    BuybackPurchaseOrder,
    EveBuybackSettings,
    SellPriceBasis,
)
from buyback.tests.helpers import BASE_URL, ensure_type
from eveonline.helpers.characters import set_primary_character
from eveonline.models import (
    EveCharacter,
    EveCorporation,
    EveCorporationContract,
    EveLocation,
)
from industry.helpers.compressed_ore import (
    ore_materials_per_portion,
    read_ore_portions,
)
from industry.helpers.stored_data import stored_data


class HangarQuantitiesTestCase(TestCase):
    def test_sums_deliveries_and_director_hangar(self):
        settings = EveBuybackSettings.load()
        settings.stockpile_structure_id = 100
        settings.stockpile_office_id = 200
        settings.stockpile_hangar_flag = "CorpSAG1"
        settings.stockpile_include_deliveries = True
        settings.save()

        assets = [
            {
                "type_id": 1,
                "quantity": 10,
                "location_id": 100,
                "location_flag": "CorpDeliveries",
            },
            {
                "type_id": 1,
                "quantity": 5,
                "location_id": 200,
                "location_flag": "CorpSAG1",
            },
            {
                "type_id": 2,
                "quantity": 99,
                "location_id": 200,
                "location_flag": "CorpSAG2",
            },
        ]
        totals = quantities_from_assets(assets, settings=settings)
        self.assertEqual(totals, {1: 15})


class ContractDirectionTestCase(TestCase):
    def setUp(self):
        self.corp = EveCorporation.objects.create(
            corporation_id=BUYBACK_CORPORATION_ID,
            name="M-EXC",
            ticker="M-EXC",
        )

    def _make_contract(self, **overrides):
        defaults = {
            "corporation": self.corp,
            "type": BUYBACK_CONTRACT_TYPE,
            "status": "finished",
            "issuer_id": 1,
            "assignee_id": BUYBACK_CORPORATION_ID,
            "date_issued": timezone.now(),
            "volume": 1,
            "price": 0,
        }
        defaults.update(overrides)
        return EveCorporationContract.objects.create(**defaults)

    def test_in_and_out_classification(self):
        inbound = self._make_contract(contract_id=1)
        outbound = self._make_contract(
            contract_id=2,
            assignee_id=98733885,
            issuer_corporation_id=BUYBACK_CORPORATION_ID,
        )
        self.assertEqual(
            classify_contract_direction(inbound),
            BuybackLedgerEntry.Reason.IN_CONTRACT,
        )
        self.assertEqual(
            classify_contract_direction(outbound),
            BuybackLedgerEntry.Reason.SOLD_CONTRACT,
        )


class ContractLedgerUpsertTestCase(TestCase):
    def setUp(self):
        self.corp = EveCorporation.objects.create(
            corporation_id=BUYBACK_CORPORATION_ID,
            name="M-EXC",
            ticker="M-EXC",
        )
        self.eve_type = ensure_type(
            type_id=62518,
            name="Compressed Veldspar",
            group_id=462,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )
        self.contract = EveCorporationContract.objects.create(
            contract_id=234840893,
            corporation=self.corp,
            type=BUYBACK_CONTRACT_TYPE,
            status="finished",
            assignee_id=BUYBACK_CORPORATION_ID,
            issuer_id=1,
            issuer_corporation_id=999,
            date_issued=timezone.now(),
            date_completed=timezone.now(),
            price=100,
            volume=1,
            start_location_id=1040765104287,
        )

    def test_upsert_in_contract_items(self):
        created = upsert_ledger_from_contract_items(
            contract=self.contract,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            items=[
                {
                    "type_id": self.eve_type.id,
                    "quantity": 1000,
                    "record_id": 99,
                    "is_included": True,
                }
            ],
        )
        self.assertEqual(created, 1)
        entry = BuybackLedgerEntry.objects.get()
        self.assertEqual(entry.reason, BuybackLedgerEntry.Reason.IN_CONTRACT)
        self.assertEqual(entry.quantity, 1000)
        self.assertEqual(entry.source_id, "234840893:99")
        self.assertEqual(entry.counterparty_id, 1)
        self.assertTrue(entry.counterparty_name)

    @patch("buyback.helpers.contracts_ledger.fetch_contract_items")
    def test_sync_includes_outbound_stored_under_assignee_corp(
        self, mock_items
    ):
        buyer = EveCorporation.objects.create(
            corporation_id=98832280,
            name="Buyer Corp",
            ticker="BUY",
        )
        EveCorporationContract.objects.create(
            contract_id=42,
            corporation=buyer,
            type=BUYBACK_CONTRACT_TYPE,
            status="finished",
            issuer_id=7,
            issuer_corporation_id=BUYBACK_CORPORATION_ID,
            assignee_id=buyer.corporation_id,
            date_issued=timezone.now(),
            date_completed=timezone.now(),
            price=100,
            volume=1,
        )
        mock_items.return_value = [
            {
                "type_id": self.eve_type.id,
                "quantity": 10,
                "record_id": 1,
                "is_included": True,
            }
        ]
        result = sync_contract_ledger_entries(contract_ids=[42])
        self.assertEqual(result["scanned"], 1)
        self.assertEqual(result["created"], 1)
        entry = BuybackLedgerEntry.objects.get()
        self.assertEqual(entry.reason, BuybackLedgerEntry.Reason.SOLD_CONTRACT)
        self.assertEqual(entry.quantity, 10)
        self.assertEqual(entry.counterparty_id, buyer.corporation_id)
        self.assertEqual(entry.counterparty_kind, "corporation")


class UnknownResidualTestCase(TestCase):
    def setUp(self):
        self.eve_type = ensure_type(
            type_id=62518,
            name="Compressed Veldspar",
            group_id=462,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )

    def test_unexplained_drop_becomes_unknown(self):
        t0 = timezone.now() - timedelta(hours=1)
        t1 = timezone.now()
        previous = BuybackHangarSnapshot.objects.create(
            taken_at=t0,
            quantities={str(self.eve_type.id): 1000},
        )
        current = BuybackHangarSnapshot.objects.create(
            taken_at=t1,
            quantities={str(self.eve_type.id): 400},
        )
        BuybackLedgerEntry.objects.create(
            reason=BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            eve_type=self.eve_type,
            quantity=200,
            occurred_at=t0 + timedelta(minutes=10),
            source_id="sold:1",
        )
        BuybackLedgerEntry.objects.create(
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            eve_type=self.eve_type,
            quantity=50,
            occurred_at=t0 + timedelta(minutes=5),
            source_id="in:1",
        )
        result = emit_unknown_from_snapshots(previous, current)
        self.assertEqual(result["created"], 1)
        unknown = BuybackLedgerEntry.objects.get(
            reason=BuybackLedgerEntry.Reason.UNKNOWN
        )
        self.assertEqual(unknown.quantity, 450)


class UnacceptedContractsTestCase(TestCase):
    """Items are recorded when a contract goes up. What was never accepted
    never came in or was sold; what is still up is out of the hangar."""

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.now = timezone.now()
        self.corp = EveCorporation.objects.create(
            corporation_id=BUYBACK_CORPORATION_ID, name="M-EXC"
        )
        self.water = ensure_type(
            type_id=3645,
            name="Water",
            group_id=1042,
            group_name="Basic Commodities - Tier 1",
            category_id=43,
            category_name="Planetary Commodities",
        )

    def _recorded(self, contract_id, status, quantity, *, sold=False):
        EveCorporationContract.objects.create(
            contract_id=contract_id,
            corporation=self.corp,
            type=BUYBACK_CONTRACT_TYPE,
            status=status,
            issuer_id=3001 if sold else 1002,
            issuer_corporation_id=BUYBACK_CORPORATION_ID if sold else 1,
            assignee_id=2001 if sold else BUYBACK_CORPORATION_ID,
            date_issued=self.now,
        )
        return BuybackLedgerEntry.objects.create(
            reason="sold_contract" if sold else "in_contract",
            eve_type=self.water,
            quantity=quantity,
            occurred_at=self.now,
            isk_total=Decimal(quantity),
            source_id=f"{contract_id}:77{contract_id}",
        )

    def _one_of_each(self):
        """Quantities whose sum tells which contracts were counted."""
        for sold in (False, True):
            base = 20 if sold else 10
            factor = 1 if sold else 100
            for offset, (status, quantity) in enumerate(
                (
                    ("finished", 1),
                    ("outstanding", 2),
                    ("deleted", 4),
                    ("rejected", 8),
                )
            ):
                self._recorded(
                    base + offset, status, quantity * factor, sold=sold
                )

    def test_accepted_keeps_rows_that_are_not_from_a_contract(self):
        self._one_of_each()
        # The same number as a deleted contract, but a market order.
        order = BuybackLedgerEntry.objects.create(
            reason="sold_order",
            eve_type=self.water,
            quantity=5,
            occurred_at=self.now,
            source_id="12:1",
        )
        gone = BuybackLedgerEntry.objects.create(
            reason="in_contract",
            eve_type=self.water,
            quantity=5,
            occurred_at=self.now,
            source_id="99:1",
        )
        counted = BuybackLedgerEntry.objects.accepted()
        self.assertCountEqual(
            counted.values_list("source_id", flat=True),
            ["10:7710", "20:7720", order.source_id, gone.source_id],
        )

    def test_stock_without_a_scan(self):
        self._one_of_each()
        # In: the accepted 100. Out: the accepted 1 and the 2 still up.
        self.assertEqual(remaining_sale_quantities(), {self.water.id: 97})

    def test_stock_sold_since_the_scan(self):
        BuybackHangarSnapshot.objects.create(
            taken_at=self.now - timedelta(minutes=5),
            quantities={str(self.water.id): 50},
        )
        self._one_of_each()
        self.assertEqual(remaining_sale_quantities(), {self.water.id: 47})

    def test_turnover_counts_accepted_sales_only(self):
        self._one_of_each()
        self.assertEqual(compute_turnover_value(), 1)

    def test_unknown_outs_ignore_unaccepted_contracts(self):
        previous, current = (
            BuybackHangarSnapshot.objects.create(
                taken_at=moment, quantities={str(self.water.id): quantity}
            )
            for moment, quantity in (
                (self.now - timedelta(minutes=5), 1000),
                (self.now + timedelta(minutes=5), 1000),
            )
        )
        self._one_of_each()
        emit_unknown_from_snapshots(previous, current)
        unknown = BuybackLedgerEntry.objects.get(reason="unknown")
        # 100 came in and 3 left, yet the hangar didn't grow.
        self.assertEqual(unknown.quantity, 97)

    def test_ledger_endpoint_lists_accepted_contracts_only(self):
        self._one_of_each()
        data = self.client.get(f"{BASE_URL}/ledger").json()
        self.assertEqual(
            sorted(row["source_id"] for row in data["entries"]),
            ["10:7710", "20:7720"],
        )
        self.assertEqual(data["count"], 2)


class SellOrderLedgerTestCase(TestCase):
    def setUp(self):
        self.eve_type = ensure_type(
            type_id=34,
            name="Tritanium",
            group_id=18,
            group_name="Mineral",
            category_id=4,
            category_name="Material",
        )

    @patch("buyback.helpers.sell_orders.fetch_wallet_transactions")
    def test_sync_sold_order_from_wallet_tx(self, mock_fetch):
        mock_fetch.return_value = [
            {
                "transaction_id": 555,
                "type_id": self.eve_type.id,
                "quantity": 100,
                "is_buy": False,
                "unit_price": "10.5",
                "date": timezone.now().isoformat(),
                "location_id": 1040765104287,
            },
            {
                "transaction_id": 556,
                "type_id": self.eve_type.id,
                "quantity": 50,
                "is_buy": True,
                "unit_price": "9",
                "date": timezone.now().isoformat(),
            },
        ]
        result = sync_sold_order_ledger_entries()
        self.assertEqual(result["created"], 1)
        entry = BuybackLedgerEntry.objects.get(
            reason=BuybackLedgerEntry.Reason.SOLD_ORDER
        )
        self.assertEqual(entry.quantity, 100)
        self.assertEqual(entry.source_id, "555")


class DemandStatusAssignmentTestCase(TestCase):
    def test_median_split(self):
        statuses = assign_demand_statuses({1: 0, 2: 10, 3: 20, 4: 100})
        self.assertEqual(statuses[1], BuybackAcceptedItem.DemandStatus.SURPLUS)
        self.assertEqual(statuses[2], BuybackAcceptedItem.DemandStatus.LOW)
        self.assertEqual(statuses[3], BuybackAcceptedItem.DemandStatus.LOW)
        self.assertEqual(statuses[4], BuybackAcceptedItem.DemandStatus.HIGH)


class StockAndLedgerEndpointTestCase(TestCase):
    def setUp(self):
        location = EveLocation.objects.create(
            location_id=1040765104287,
            location_name="Amo - Minmatar Ore Reprocessing",
            short_name="Amo",
            solar_system_id=30002053,
            solar_system_name="Amo",
        )
        settings = EveBuybackSettings.load()
        settings.location = location
        settings.active = True
        settings.save()
        self.eve_type = ensure_type(
            type_id=62518,
            name="Compressed Veldspar",
            group_id=462,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )
        BuybackAcceptedItem.objects.create(
            eve_type=self.eve_type,
            category=BuybackAcceptedItem.Category.ORE,
            active=True,
            demand_status=BuybackAcceptedItem.DemandStatus.HIGH,
            demand_quantity=50,
            stockpile_quantity=123,
            metrics_updated_at=timezone.now(),
        )
        BuybackHangarSnapshot.objects.create(
            taken_at=timezone.now(),
            quantities={str(self.eve_type.id): 123},
        )
        BuybackLedgerEntry.objects.create(
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            eve_type=self.eve_type,
            quantity=50,
            occurred_at=timezone.now(),
            source_id="c:1",
        )
        self.client = Client()
        cache.clear()
        self.addCleanup(cache.clear)

    def test_stock_endpoint(self):
        response = self.client.get(f"{BASE_URL}/stock")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["quantity"], 123)
        self.assertIn("isk_value", data["items"][0])

    def test_stock_endpoint_subtracts_pending_purchases(self):
        user = User.objects.create(username="buyer")
        order = BuybackPurchaseOrder.objects.create(
            created_by=user,
            paste="Compressed Veldspar\t23",
            contract_total=1,
            sell_price_basis=SellPriceBasis.JITA_SPLIT,
            sell_markup=0,
        )
        order.lines.create(
            eve_type=self.eve_type,
            name=self.eve_type.name,
            quantity=23,
            unit_price=Decimal("1.00"),
            line_total=Decimal("23.00"),
        )
        response = self.client.get(f"{BASE_URL}/stock")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"][0]["quantity"], 100)

    def test_ledger_endpoint(self):
        response = self.client.get(f"{BASE_URL}/ledger")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["entries"][0]["reason"], "in_contract")

    def test_ledger_names_a_site_pilot_by_their_main(self):
        user = User.objects.create(username="trader")
        with patch("eveonline.signals.update_character_public_data"):
            main = EveCharacter.objects.create(
                character_id=880001, character_name="Trader Main", user=user
            )
            alt = EveCharacter.objects.create(
                character_id=880002, character_name="Trader Alt", user=user
            )
        set_primary_character(user, main)
        BuybackLedgerEntry.objects.create(
            reason=BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            eve_type=self.eve_type,
            quantity=5,
            occurred_at=timezone.now() + timedelta(minutes=1),
            source_id="c:alt",
            counterparty_id=alt.character_id,
            counterparty_name=alt.character_name,
            counterparty_kind="character",
        )
        member = make_community_member(User.objects.create(username="member"))
        entry = self._newest_entry(member)
        self.assertEqual(entry["counterparty_id"], main.character_id)
        self.assertEqual(entry["counterparty_name"], "Trader Main")

        # Who traded is for members: not a visitor, nor a bare login.
        for viewer in (None, User.objects.create(username="stranger")):
            entry = self._newest_entry(viewer)
            self.assertEqual(entry["quantity"], 5)
            self.assertIsNone(entry["counterparty_id"])
            self.assertIsNone(entry["counterparty_name"])
            self.assertIsNone(entry["counterparty_kind"])

    def _newest_entry(self, viewer):
        headers = auth_headers(viewer) if viewer else {}
        response = self.client.get(f"{BASE_URL}/ledger", **headers)
        self.assertEqual(response.status_code, 200)
        return response.json()["entries"][0]

    @patch("buyback.helpers.stock_stats.fetch_corporation_wallet_balance")
    @patch("buyback.helpers.stock_stats.batch_estimate_guide_isk")
    def test_stock_stats_endpoint(self, mock_estimate, mock_wallet):
        mock_estimate.side_effect = lambda rows: [1_000_000.0 for _ in rows]
        mock_wallet.return_value = 2_500_000_000
        BuybackLedgerEntry.objects.create(
            reason=BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            eve_type=self.eve_type,
            quantity=10,
            occurred_at=timezone.now(),
            isk_total=Decimal("5000000"),
            source_id="out:1",
        )
        response = self.client.get(f"{BASE_URL}/stock/stats")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["stockpile_value"], 1_000_000)
        self.assertEqual(data["remaining_isk"], 2_500_000_000)
        self.assertEqual(data["turnover_value"], 5_000_000)
        self.assertEqual(data["window_days"], 30)

    @patch("buyback.helpers.stock_stats.fetch_corporation_wallet_balance")
    @patch("buyback.helpers.stock_stats.batch_estimate_guide_isk")
    def test_stock_stats_keeps_wallet_and_turnover_but_not_stock(
        self, mock_estimate, mock_wallet
    ):
        """The slow figures are kept; the stock's value follows the stock."""
        mock_estimate.side_effect = lambda rows: [
            float(qty * 1000) for _, _, qty in rows
        ]
        mock_wallet.return_value = 2_500_000_000
        self.client.get(f"{BASE_URL}/stock/stats")

        BuybackHangarSnapshot.objects.create(
            taken_at=timezone.now(), quantities={str(self.eve_type.id): 10}
        )
        data = self.client.get(f"{BASE_URL}/stock/stats").json()

        mock_wallet.assert_called_once()
        self.assertEqual(data["remaining_isk"], 2_500_000_000)
        self.assertEqual(data["stockpile_value"], 10_000)

    @patch("buyback.helpers.stock_stats.fetch_corporation_wallet_balance")
    @patch(
        "buyback.helpers.stock_stats.batch_estimate_guide_isk",
        return_value=[],
    )
    def test_a_failed_wallet_read_is_not_kept(
        self, mock_estimate, mock_wallet
    ):
        del mock_estimate
        mock_wallet.side_effect = [None, 7]
        first = self.client.get(f"{BASE_URL}/stock/stats").json()
        second = self.client.get(f"{BASE_URL}/stock/stats").json()
        self.assertIsNone(first["remaining_isk"])
        self.assertEqual(second["remaining_isk"], 7)

    @patch(
        "industry.helpers.compressed_ore._read_ore_portion",
        return_value={"Tritanium": 400.0},
    )
    @patch(
        "industry.helpers.compressed_ore.EveType.objects.get_or_create_esi",
        create=True,
    )
    def test_guide_value_reads_each_ore_once_from_our_tables(
        self, mock_esi, mock_read
    ):
        batch_estimate_guide_isk(
            [(self.eve_type.id, self.eve_type.name, qty) for qty in (1, 2, 3)]
        )
        # Read ahead with the other ores, never one at a time.
        self.assertEqual(mock_read.call_count, 0)
        mock_esi.assert_not_called()

    @staticmethod
    def _type(type_id: int, name: str):
        return ensure_type(
            type_id=type_id,
            name=name,
            group_id=990010,
            group_name="Test ores",
            category_id=990010,
            category_name="Test ore",
        )

    def test_ores_read_together_match_ores_read_alone(self):
        tritanium = self._type(34, "Tritanium")
        other = self._type(990010, "Not a mineral")
        veldspar = self._type(1230, "Veldspar")
        scordite = self._type(62536, "Compressed Scordite")
        empty = self._type(1224, "Pyroxeres")
        for ore, material, quantity in (
            (veldspar, tritanium, 400),
            (veldspar, other, 3),
            (scordite, tritanium, 150),
            (empty, other, 9),
        ):
            EveTypeMaterial.objects.create(
                eve_type=ore, material_eve_type=material, quantity=quantity
            )
        names = [
            "Veldspar",
            "Compressed Veldspar",
            "Scordite",
            "Pyroxeres",
            "Kernite",
        ]
        alone = {}
        for name in names:
            with stored_data():
                alone[name] = ore_materials_per_portion(name)
        with stored_data():
            read_ore_portions(names)
            with patch(
                "industry.helpers.compressed_ore._read_ore_portion",
                return_value={},
            ) as lazy:
                together = {n: ore_materials_per_portion(n) for n in names}
        self.assertEqual(together, alone)
        self.assertEqual(alone["Veldspar"], {"Tritanium": 400.0})
        # Only the ore we have no row for is left to the one-by-one read.
        self.assertEqual([c.args[0] for c in lazy.call_args_list], ["Kernite"])

    def test_ores_are_read_in_two_queries(self):
        self._type(1230, "Veldspar")
        self._type(1228, "Scordite")
        with stored_data(), self.assertNumQueries(2):
            read_ore_portions(["Veldspar", "Scordite"])

    @patch("buyback.helpers.stock_stats.fetch_corporation_wallet_balance")
    @patch("buyback.endpoints.get_stock.batch_estimate_guide_isk")
    @patch("buyback.helpers.stock_stats.batch_estimate_guide_isk")
    def test_stock_stats_value_matches_listed_stock(
        self, mock_stats_estimate, mock_stock_estimate, mock_wallet
    ):
        """Headline value uses the listed pool, not the whole hangar."""

        def per_unit(rows):
            return [float(qty * 1000) for _, _, qty in rows]

        mock_stats_estimate.side_effect = per_unit
        mock_stock_estimate.side_effect = per_unit
        mock_wallet.return_value = None
        user = User.objects.create(username="buyer")
        order = BuybackPurchaseOrder.objects.create(
            created_by=user,
            paste="Compressed Veldspar\t23",
            contract_total=1,
            sell_price_basis=SellPriceBasis.JITA_SPLIT,
            sell_markup=0,
        )
        order.lines.create(
            eve_type=self.eve_type,
            name=self.eve_type.name,
            quantity=23,
            unit_price=Decimal("1.00"),
            line_total=Decimal("23.00"),
        )

        stats = self.client.get(f"{BASE_URL}/stock/stats").json()
        stock = self.client.get(f"{BASE_URL}/stock").json()

        listed = sum(item["isk_value"] for item in stock["items"])
        self.assertEqual(stats["stockpile_value"], 100_000)
        self.assertEqual(stats["stockpile_value"], listed)
        self.assertEqual(stats["reserved_value"], 23_000)

    def test_settings_includes_stockpile_and_demand_status(self):
        response = self.client.get(f"{BASE_URL}/settings")
        self.assertEqual(response.status_code, 200)
        item = response.json()["accepted_items"][0]
        self.assertEqual(item["demand_status"], "high")
        self.assertEqual(item["stockpile_quantity"], 123)
        self.assertTrue(item["in_demand"])


class StoredDemandAppraisalTestCase(TestCase):
    @patch("buyback.helpers.appraise.get_baseline_buy_prices")
    @patch("buyback.helpers.appraise.get_baseline_buy_prices_by_name")
    @patch("buyback.helpers.pricing.ore_materials_per_portion")
    def test_appraisal_uses_stored_demand(
        self, mock_portion, mock_by_name, mock_by_id
    ):
        mock_by_id.return_value = {}
        mock_by_name.return_value = {"Tritanium": Decimal("5")}
        mock_portion.return_value = {"Tritanium": 415}
        location = EveLocation.objects.create(
            location_id=1,
            location_name="Amo",
            short_name="Amo",
            solar_system_id=30002053,
            solar_system_name="Amo",
        )
        settings = EveBuybackSettings.load()
        settings.location = location
        settings.active = True
        settings.save()
        ore = ensure_type(
            type_id=62518,
            name="Compressed Veldspar",
            group_id=462,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )
        BuybackAcceptedItem.objects.create(
            eve_type=ore,
            category=BuybackAcceptedItem.Category.ORE,
            active=True,
            demand_status=BuybackAcceptedItem.DemandStatus.SURPLUS,
            demand_quantity=0,
        )
        response = Client().post(
            f"{BASE_URL}/appraise",
            data={"paste": "Compressed Veldspar\t100"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        line = response.json()["lines"][0]
        self.assertTrue(line["accepted"])
        self.assertEqual(line["rate_reason"], "accepted_surplus")
