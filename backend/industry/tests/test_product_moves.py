"""How much ISK each product moves: every way, and nothing counted twice."""

from datetime import date, timedelta

from django.test import SimpleTestCase

from buyback.models import BuybackLedgerEntry, EveBuybackSettings
from eveonline.models import (
    EveCharacterIndustryJob,
    EveCorporation,
    EveCorporationContract,
)
from eveuniverse.models import EveIndustryActivityMaterial, EveTypeMaterial
from fittings.models import EveFitting
from industry.helpers.order_handovers import invoice_ids
from industry.helpers.product_kinds import product_tab_and_kind
from industry.models import (
    IndustryOrderItem,
    IndustryOrderItemAssignment,
    IndustryProduct,
)
from industry.test_utils import create_industry_order
from industry.tests.supply_chain_fixture import SupplyChainFixture

BASE62 = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def invoice_code(order_id, item_id, assignment_id):
    packed = order_id << 48 | item_id << 24 | assignment_id
    code = ""
    while packed:
        packed, digit = divmod(packed, 62)
        code = BASE62[digit] + code
    return code


class ProductKindTestCase(SupplyChainFixture):
    def test_tab_and_kind_come_from_the_eve_group(self):
        cases = (
            (324, "Assault Frigate", 6, ("ships", "frigate")),
            (541, "Interdictor", 6, ("ships", "destroyer")),
            (540, "Command Ship", 6, ("ships", "battlecruiser")),
            (485, "Dreadnought", 6, ("ships", "capital")),
            (31, "Shuttle", 6, ("ships", "other")),
            (873, "Capital Parts", 17, ("components", "capital_part")),
            (429, "Composite", 4, ("components", "reaction")),
            (1136, "Fuel Block", 4, ("components", "fuel_block")),
            (773, "Rig Armor", 7, ("components", "rig")),
            (300, "Implant", 20, ("components", "other")),
            (423, "Ice Product", 4, ("materials", "ice")),
            (1042, "Basic Commodities", 43, ("materials", "planetary")),
            (462, "Veldspar", 25, ("materials", "other")),
        )
        for i, (group_id, name, category_id, expected) in enumerate(cases):
            with self.subTest(group=name):
                eve_type = self.make_type(
                    991000 + i, name, group_id, name, category_id
                )
                self.assertEqual(product_tab_and_kind(eve_type), expected)


class MarketAndAverageTestCase(SupplyChainFixture):
    def test_a_month_is_a_third_of_the_last_90_days(self):
        self.sale(self.ship, units=6, price=50, days_ago=2)
        self.sale(self.ship, units=3, price=100, days_ago=89)
        self.sale(self.ship, units=100, price=100, days_ago=92)

        moved = self.insights(self.ship)["moved"]

        self.assertEqual(moved["units"], 3)
        self.assertEqual(moved["isk"], 200)
        self.assertEqual(
            [way["way"] for way in moved["ways"]],
            ["market", "contracts", "orders"],
        )

    def test_weeks_hold_the_isk_of_each_way(self):
        self.sale(self.ship, units=2, price=50, days_ago=0)
        self.contract({self.ship: 1}, price=70, days_ago=0)
        weekly = self.insights(self.ship)["weekly"]
        self.assertEqual(len(weekly), 13)
        self.assertEqual(weekly[-1]["isk"], [100, 70, 0])
        self.assertEqual(weekly[0]["isk"], [0, 0, 0])


class ContractSalesTestCase(SupplyChainFixture):
    def test_a_ship_counts_at_the_full_price_fit_included(self):
        self.price(self.ship, 10)
        self.price(self.component, 90)
        self.contract({self.ship: 1, self.component: 3}, price=400)
        self.assertEqual(self.way(self.ship, "contracts"), (1, 400))
        # What is in the ship went with the ship.
        self.assertEqual(self.way(self.component, "contracts"), (0, 0))

    def test_several_hulls_split_the_price_by_what_they_are_worth(self):
        self.price(self.ship, 300)
        self.price(self.other_ship, 100)
        self.contract({self.ship: 1, self.other_ship: 1}, price=800)
        self.assertEqual(self.way(self.ship, "contracts"), (1, 600))

    def test_hulls_without_a_price_split_it_evenly(self):
        self.price(self.ship, 300)
        self.contract({self.ship: 1, self.other_ship: 3}, price=800)
        self.assertEqual(self.way(self.ship, "contracts"), (1, 200))

    def test_loose_components_share_the_price_with_what_is_beside_them(self):
        self.price(self.component, 30)
        self.price(self.mineral, 10)
        self.contract({self.component: 1, self.mineral: 1}, price=400)
        self.assertEqual(self.way(self.component, "contracts"), (1, 300))

    def test_a_contract_sold_before_we_read_it_counts_as_its_fits_hull(self):
        fitting = EveFitting.objects.create(
            name="[TEST] Ship", ship_id=self.ship.id
        )
        self.contract({}, price=400, fitting=fitting)
        # Read: what was in it says more than its title.
        self.contract({self.ship: 2}, price=600, fitting=fitting)
        self.contract({}, price=900, fitting=fitting, items_fetched=True)
        self.contract({}, price=900)
        self.assertEqual(self.way(self.ship, "contracts"), (3, 1000))

    def test_free_and_unfinished_contracts_are_not_sales(self):
        self.contract({self.ship: 1}, price=0)
        self.contract({self.ship: 1}, status="expired")
        self.assertEqual(self.way(self.ship, "contracts"), (0, 0))


class OrderTestCase(SupplyChainFixture):
    def setUp(self):
        super().setUp()
        self.buyer = self.pilot(2100, "Buyer", corporation_id=3100)
        self.order = create_industry_order(
            needed_by=date.today() + timedelta(days=7),
            character=self.buyer,
            contract_to="Buyer Corp",
        )
        type(self.order).objects.filter(pk=self.order.pk).update(
            created_at=self.ago(30)
        )
        EveCorporation.objects.create(corporation_id=3200, name="Buyer Corp")
        self.item = IndustryOrderItem.objects.create(
            order=self.order,
            eve_type=self.ship,
            quantity=10,
            target_unit_price=120,
        )
        self.assignment = self.deliver(2)

    def deliver(self, units, **kwargs):
        return IndustryOrderItemAssignment.objects.create(
            **{
                "order_item": self.item,
                "character": self.main,
                "quantity": units,
                "delivered_quantity": units,
                "delivered_at": self.ago(5),
                **kwargs,
            }
        )

    def handover(self, units=2, **kwargs):
        return self.contract(
            {self.ship: units},
            price=240,
            **{
                "days_ago": 4,
                "issued_at": self.ago(6),
                "issuer_external_id": self.main.character_id,
                "assignee_id": 3200,
                **kwargs,
            },
        )

    def assert_contracts(self, units):
        self.assertEqual(self.way(self.ship, "contracts")[0], units)

    def test_the_agreed_price_counts(self):
        self.assertEqual(self.way(self.ship, "orders"), (2, 240))
        self.deliver(1, target_unit_price=500)
        self.assertEqual(self.way(self.ship, "orders"), (3, 740))

    def test_an_order_without_a_price_counts_at_the_market_price(self):
        IndustryOrderItem.objects.update(target_unit_price=None)
        self.price(self.ship, 75)
        self.assertEqual(self.way(self.ship, "orders"), (2, 150))

    def test_what_is_not_delivered_does_not_count(self):
        self.deliver(4, delivered_quantity=0, delivered_at=None)
        self.assertEqual(self.way(self.ship, "orders")[0], 2)

    def test_the_contract_that_hands_it_over_is_not_counted_again(self):
        for recipient in (
            {"assignee_id": 3200},  # who the order is contracted to
            {"assignee_id": 3100},  # the buyer's corporation
            {"assignee_id": None, "acceptor_id": 2100},  # the buyer
        ):
            with self.subTest(recipient):
                contract = self.handover(**recipient)
                self.assert_contracts(0)
                contract.delete()

    def test_an_alt_can_send_the_contract(self):
        self.handover(issuer_external_id=self.alt.character_id)
        self.assert_contracts(0)

    def test_the_invoice_link_is_enough(self):
        code = invoice_code(self.order.pk, self.item.pk, self.assignment.pk)
        self.handover(
            title=f"https://my.minmatar.org/invoice/{code}",
            issuer_external_id=5,
            assignee_id=6,
        )
        self.assert_contracts(0)

    def test_an_invoice_for_another_ship_is_not_a_handover(self):
        code = invoice_code(self.order.pk, self.item.pk, self.assignment.pk)
        self.item.eve_type = self.other_ship
        self.item.save()
        self.handover(title=f"/invoice/{code}", assignee_id=6)
        self.assert_contracts(2)

    def test_a_builders_other_sales_still_count(self):
        cases = {
            "to someone else": {"assignee_id": 9999},
            "by someone else": {"issuer_external_id": 9999},
            "more than was delivered": {"units": 3},
            "before the order": {"days_ago": 40, "issued_at": self.ago(41)},
            "long after the delivery": {
                "issued_at": self.now,
                "days_ago": 0,
                "delivered": 20,
            },
        }
        for name, case in cases.items():
            with self.subTest(name):
                case = dict(case)
                self.assignment.delivered_at = self.ago(
                    case.pop("delivered", 5)
                )
                self.assignment.save()
                units = case.get("units", 2)
                contract = self.handover(**case)
                self.assert_contracts(units)
                contract.delete()

    def test_one_delivery_covers_one_contract(self):
        self.handover()
        self.handover(days_ago=3)
        self.assert_contracts(2)


class InvoiceCodeTestCase(SimpleTestCase):
    def test_reads_the_ids_the_order_page_packs(self):
        code = invoice_code(12, 345, 6789)
        self.assertEqual(
            invoice_ids(f"Rifter https://my.minmatar.org/invoice/{code} ty"),
            (12, 345, 6789),
        )

    def test_other_titles_have_no_ids(self):
        for title in ("", None, "10x Hurricane", "/invoice/"):
            with self.subTest(title=title):
                self.assertIsNone(invoice_ids(title))


class BuildUseTestCase(SupplyChainFixture):
    def setUp(self):
        super().setUp()
        for material, units in ((self.component, 5), (self.mineral, 100)):
            EveIndustryActivityMaterial.objects.create(
                eve_type=self.blueprint,
                activity_id=1,
                material_eve_type=material,
                quantity=units,
            )
        self.price(self.component, 10)
        self.job(EveCharacterIndustryJob, 3, runs=6)

    def test_builds_count_what_they_used_at_the_market_price(self):
        self.assertEqual(self.way(self.component, "builds"), (30, 300))

    def test_used_in_links_the_product_it_made(self):
        for eve_type, units in ((self.component, 10), (self.mineral, 200)):
            self.assertEqual(
                self.insights(eve_type)["used_in"],
                [
                    {
                        "type_id": self.ship.id,
                        "name": "Test Hull",
                        "units": units,
                        "product_id": self.product.pk,
                    }
                ],
            )

    def test_materials_move_by_market_and_buyback_only(self):
        self.assertEqual(
            [
                (way["way"], way["units"])
                for way in self.insights(self.mineral)["moved"]["ways"]
            ],
            [("market", 0), ("buyback", 0)],
        )


class BuybackTestCase(SupplyChainFixture):
    def setUp(self):
        super().setUp()
        self.price(self.mineral, 4)
        self.ore = self.ore_type(990100, "Veldspar", 415, volume=0.1)

    def ore_type(self, type_id, name, tritanium, volume):
        ore = self.make_type(
            type_id, name, 462, "Veldspar", 25, volume=volume, portion_size=100
        )
        EveTypeMaterial.objects.create(
            eve_type=ore, material_eve_type=self.mineral, quantity=tritanium
        )
        return ore

    def ledger(self, eve_type, units, reason="in_contract"):
        BuybackLedgerEntry.objects.create(
            reason=reason,
            eve_type=eve_type,
            quantity=units,
            occurred_at=self.ago(3),
            source_id=str(next(self.ids)),
        )

    def test_ore_counts_as_its_minerals(self):
        settings = EveBuybackSettings.load()
        settings.ore_refine = 0.8
        settings.save()
        self.ledger(self.mineral, 50)
        self.ledger(self.ore, 1000)
        units, isk = self.way(self.mineral, "buyback")
        self.assertAlmostEqual(units, 50 + 1000 * 4.15 * 0.8, places=1)
        self.assertAlmostEqual(isk, units * 4, places=1)

    def test_what_buyback_sold_on_is_not_counted(self):
        self.ledger(self.mineral, 50, reason="sold_order")
        self.assertEqual(self.way(self.mineral, "buyback"), (0, 0))

    def test_a_contract_nobody_accepted_is_not_counted(self):
        for contract_id, status in (
            (501, "finished"),
            (502, "outstanding"),
            (503, "deleted"),
        ):
            EveCorporationContract.objects.create(
                contract_id=contract_id,
                corporation=self.corporation,
                type="item_exchange",
                status=status,
                issuer_id=2001,
            )
            BuybackLedgerEntry.objects.create(
                reason="in_contract",
                eve_type=self.mineral,
                quantity=50,
                occurred_at=self.ago(3),
                source_id=f"{contract_id}:1",
            )
        self.assertEqual(self.way(self.mineral, "buyback")[0], 50)

    def test_sources_are_base_ores_per_1000_m3(self):
        self.ore_type(990101, "Compressed Veldspar", 415, volume=0.001)
        self.ore_type(990102, "Veldspar II-Grade", 436, volume=0.1)
        self.assertEqual(
            self.insights(self.mineral)["mined_from"],
            [{"type_id": self.ore.id, "name": "Veldspar", "units": 41500}],
        )

    def test_nothing_tracked_is_nothing_moved(self):
        IndustryProduct.objects.exclude(eve_type=self.ship).delete()
        self.ledger(self.mineral, 50)
        self.assertEqual(self.insights(self.ship)["moved"]["isk"], 0)
