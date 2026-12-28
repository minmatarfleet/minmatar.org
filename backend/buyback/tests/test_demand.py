"""Tests for buyback supply-chain demand rates."""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import Client, TestCase
from django.utils import timezone
from eveuniverse.models import (
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
)

from buyback.helpers.metrics import refresh_accepted_item_metrics
from buyback.models import BuybackAcceptedItem, EveBuybackSettings
from buyback.tests.helpers import BASE_URL, ensure_type
from eveonline.models import EveCharacter, EveLocation
from industry.models import IndustryOrder, IndustryOrderItem, IndustryProduct
from market.models import EveMarketItemHistory


def _ensure_type(**kwargs):
    return ensure_type(**kwargs)


class DemandBuybackRateTestCase(TestCase):

    @patch("eveonline.signals.update_character_public_data")
    def test_appraise_pays_demand_rate_for_import_leaf(self, unused_mock):
        p2 = _ensure_type(
            type_id=9832,
            name="Coolant",
            group_id=1034,
            group_name="Refined Commodities - Tier 2",
            category_id=43,
            category_name="Planetary Commodities",
        )
        hull = _ensure_type(
            type_id=999012,
            name="Rate Hull",
            group_id=25,
            group_name="Frigate",
            category_id=6,
            category_name="Ship",
        )
        hull_bp = _ensure_type(
            type_id=999013,
            name="Rate Hull Blueprint",
            group_id=105,
            group_name="Blueprint",
            category_id=9,
            category_name="Blueprint",
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=hull_bp,
            activity_id=1,
            product_eve_type=hull,
            quantity=1,
        )
        EveIndustryActivityMaterial.objects.create(
            eve_type=hull_bp,
            activity_id=1,
            material_eve_type=p2,
            quantity=5,
        )
        IndustryProduct.objects.create(eve_type=hull, strategy="imported")
        character = EveCharacter.objects.create(
            character_id=9102,
            character_name="Rate Tester",
        )
        order = IndustryOrder.objects.create(
            character=character,
            needed_by=timezone.now().date(),
            public_short_code="RAT",
        )
        IndustryOrderItem.objects.create(
            order=order, eve_type=hull, quantity=1
        )
        BuybackAcceptedItem.objects.create(
            eve_type=p2,
            category=BuybackAcceptedItem.Category.P2,
            demand_status=BuybackAcceptedItem.DemandStatus.HIGH,
            demand_quantity=5,
            metrics_updated_at=timezone.now(),
        )
        EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4 - Caldari Navy Assembly Plant",
            solar_system_id=30000142,
            solar_system_name="Jita",
            short_name="Jita",
            region_id=10000002,
            price_baseline=True,
        )
        EveMarketItemHistory.objects.create(
            region_id=10000002,
            item=p2,
            date=date(2026, 7, 31),
            average=Decimal("9000.00"),
            highest=Decimal("10000.00"),
            lowest=Decimal("8000.00"),
            volume=10_000,
        )
        EveBuybackSettings.load()

        response = Client().post(
            f"{BASE_URL}/appraise",
            data={"paste": "Coolant\t2"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        line = data["lines"][0]
        self.assertTrue(line["accepted"])
        self.assertEqual(line["rate"], 1.0)
        self.assertEqual(line["rate_reason"], "supply_chain_import")
        self.assertEqual(data["offer_total"], 18000.0)


class DemandProductsTestCase(TestCase):
    """An item in demand names the orders that made it so."""

    ORE_MATERIALS = {
        "Compressed Veldspar": {"Tritanium": 400},
        "Compressed Scordite": {"Tritanium": 150, "Pyerite": 90},
    }

    def setUp(self):
        self.tritanium = self._mineral(34, "Tritanium")
        self.pyerite = self._mineral(35, "Pyerite")
        self.water = _ensure_type(
            type_id=3645,
            name="Water",
            group_id=1042,
            group_name="Basic Commodities - Tier 1",
            category_id=43,
            category_name="Planetary Commodities",
        )
        self.rifter = self._built(587, "Rifter", 6, {self.tritanium: 100})
        self.typhoon = self._built(
            644, "Typhoon", 6, {self.tritanium: 50, self.pyerite: 10}
        )
        self.module = self._built(
            2048, "Damage Control II", 7, {self.pyerite: 5}
        )
        self.veldspar = self._accept(62516, "Compressed Veldspar", "ore")
        self.scordite = self._accept(62520, "Compressed Scordite", "ore")
        self.accepted_water = BuybackAcceptedItem.objects.create(
            eve_type=self.water, category="p1"
        )
        with patch("eveonline.signals.update_character_public_data"):
            self.character = EveCharacter.objects.create(
                character_id=9103, character_name="Order Tester"
            )

    def _mineral(self, type_id, name):
        return _ensure_type(
            type_id=type_id,
            name=name,
            group_id=18,
            group_name="Mineral",
            category_id=4,
            category_name="Material",
        )

    def _built(self, type_id, name, category_id, materials):
        product = _ensure_type(
            type_id=type_id,
            name=name,
            group_id=category_id * 1000,
            group_name=f"Group {category_id}",
            category_id=category_id,
            category_name=f"Category {category_id}",
        )
        blueprint = _ensure_type(
            type_id=type_id + 900000,
            name=f"{name} Blueprint",
            group_id=105,
            group_name="Blueprint",
            category_id=9,
            category_name="Blueprint",
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=blueprint,
            activity_id=1,
            product_eve_type=product,
            quantity=1,
        )
        for material, quantity in materials.items():
            EveIndustryActivityMaterial.objects.create(
                eve_type=blueprint,
                activity_id=1,
                material_eve_type=material,
                quantity=quantity,
            )
        return product

    def _accept(self, type_id, name, category):
        ore = _ensure_type(
            type_id=type_id,
            name=name,
            group_id=462,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )
        return BuybackAcceptedItem.objects.create(
            eve_type=ore, category=category
        )

    def _order(self, code, items, days_ago=1):
        order = IndustryOrder.objects.create(
            character=self.character,
            needed_by=timezone.now().date(),
            public_short_code=code,
        )
        IndustryOrder.objects.filter(pk=order.pk).update(
            created_at=timezone.now() - timedelta(days=days_ago)
        )
        for eve_type, quantity in items.items():
            IndustryOrderItem.objects.create(
                order=order, eve_type=eve_type, quantity=quantity
            )

    def _refresh(self):
        def materials(name):
            return self.ORE_MATERIALS[name]

        with (
            patch(
                "buyback.helpers.metrics.ore_materials_per_portion",
                side_effect=materials,
            ),
            patch(
                "buyback.helpers.demand.ore_materials_per_portion",
                side_effect=materials,
            ),
        ):
            refresh_accepted_item_metrics(seed=False, stockpile_quantities={})

    def _items(self):
        response = Client().get(f"{BASE_URL}/settings")
        self.assertEqual(response.status_code, 200)
        return {
            item["name"]: item for item in response.json()["accepted_items"]
        }

    def test_an_item_names_what_was_ordered_most_ordered_first(self):
        self._order("AAA", {self.rifter: 10, self.typhoon: 3})
        self._order("BBB", {self.typhoon: 20})
        self._refresh()
        veldspar = self._items()["Compressed Veldspar"]
        self.assertTrue(veldspar["in_demand"])
        self.assertEqual(
            veldspar["demand_products"],
            [
                {
                    "type_id": 644,
                    "name": "Typhoon",
                    "quantity": 23,
                    "is_ship": True,
                },
                {
                    "type_id": 587,
                    "name": "Rifter",
                    "quantity": 10,
                    "is_ship": True,
                },
            ],
        )

    def test_an_ore_counts_a_product_once_for_all_its_minerals(self):
        self._order("AAA", {self.typhoon: 4, self.module: 9})
        self._refresh()
        products = self._items()["Compressed Scordite"]["demand_products"]
        self.assertEqual(
            [(p["name"], p["quantity"], p["is_ship"]) for p in products],
            [("Damage Control II", 9, False), ("Typhoon", 4, True)],
        )

    def test_demand_and_its_products_always_agree(self):
        self._order("AAA", {self.module: 9})
        self._order("OLD", {self.rifter: 50}, days_ago=91)
        self._refresh()
        items = self._items()
        self.assertEqual(
            {name: item["in_demand"] for name, item in items.items()},
            {
                "Compressed Veldspar": False,
                "Compressed Scordite": True,
                "Water": False,
            },
        )
        for item in items.values():
            self.assertEqual(item["in_demand"], bool(item["demand_products"]))

    def test_products_go_when_the_orders_are_too_old(self):
        self._order("AAA", {self.rifter: 1})
        self._refresh()
        IndustryOrder.objects.update(
            created_at=timezone.now() - timedelta(days=100)
        )
        self._refresh()
        item = self._items()["Compressed Veldspar"]
        self.assertFalse(item["in_demand"])
        self.assertEqual(item["demand_products"], [])

    def test_an_item_ordered_by_itself_is_its_own_reason(self):
        self._order("AAA", {self.water: 500})
        self._refresh()
        self.assertEqual(
            self._items()["Water"]["demand_products"],
            [
                {
                    "type_id": 3645,
                    "name": "Water",
                    "quantity": 500,
                    "is_ship": False,
                }
            ],
        )

    def test_stations_carry_their_structure_type(self):
        settings = EveBuybackSettings.load()
        settings.location = EveLocation.objects.create(
            location_id=1,
            location_name="Amo - Reprocessing",
            short_name="Amo",
            solar_system_id=30002526,
            solar_system_name="Amo",
            type_id=35835,
        )
        settings.save()
        settings.extra_locations.add(
            EveLocation.objects.create(
                location_id=2,
                location_name="Gukarla - Freeport",
                short_name="Gukarla",
                solar_system_id=30002514,
                solar_system_name="Gukarla",
            )
        )
        data = Client().get(f"{BASE_URL}/settings").json()
        self.assertEqual(data["location"]["type_id"], 35835)
        self.assertEqual(
            [loc["type_id"] for loc in data["locations"]], [35835, None]
        )
