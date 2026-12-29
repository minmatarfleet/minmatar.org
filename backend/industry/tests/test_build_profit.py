"""What building an item earns at each location (#3783)."""

from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import (
    EveCategory,
    EveGroup,
    EveIndustryActivity,
    EveIndustryActivityDuration,
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
    EveMarketPrice,
    EveType,
)

from eveonline.models import EveLocation
from freight.models import EveFreightRoute, FreightPricingSettings
from industry.helpers.build_ideas import build_ideas, refresh_build_ideas
from industry.helpers.build_planner import plan_build
from industry.helpers.build_options import ItemChoice
from industry.helpers.build_profit import (
    baseline_location,
    build_profit,
    find_inbound_freight_route,
)
from industry.helpers.facility_profiles import (
    AMAMAKE_SYSTEM_ID,
    ATHANOR_TYPE_ID,
    HUOLA_SYSTEM_ID,
    SOTIYO_TYPE_ID,
    TATARA_TYPE_ID,
)
from industry.tests.facility_fixtures import report_structure
from market.models import EveMarketInferredSale, EveMarketItemLocationPrice
from market.models.item import EveMarketItemOrder

BASE = "/api/industry/planner"
JITA_SYSTEM_ID = 30000142
INDICES = "industry.helpers.build_planner.fetch_system_cost_indices"


class BuildProfitFixtures(TestCase):
    """A hull of Tritanium and two parts: one worth building, one not. Both
    parts use the same bracket."""

    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        patcher = patch(INDICES, return_value=(0.05, 0.05))
        self.indices = patcher.start()
        self.addCleanup(patcher.stop)

        self.groups = {}
        for group_id, name, category_id in (
            (27, "Battleship", 6),
            (18, "Mineral", 4),
            (334, "Construction Components", 17),
            (429, "Composite", 24),
        ):
            category, _ = EveCategory.objects.get_or_create(
                id=category_id,
                defaults={
                    "name": f"Category {category_id}",
                    "published": True,
                },
            )
            self.groups[name], _ = EveGroup.objects.get_or_create(
                id=group_id,
                defaults={
                    "name": name,
                    "published": True,
                    "eve_category": category,
                },
            )
        for activity_id, name in ((1, "Manufacturing"), (11, "Reactions")):
            EveIndustryActivity.objects.get_or_create(
                id=activity_id, defaults={"name": name, "description": name}
            )

        self.jita = EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4",
            short_name="Jita",
            solar_system_id=JITA_SYSTEM_ID,
            solar_system_name="Jita",
            price_baseline=True,
            freight_active=True,
        )
        self.market = EveLocation.objects.create(
            location_id=1022167642188,
            location_name="Amamake Keepstar",
            short_name="Amamake",
            solar_system_id=AMAMAKE_SYSTEM_ID,
            solar_system_name="Amamake",
            market_active=True,
            freight_active=True,
        )
        self.route = EveFreightRoute.objects.create(
            origin_location=self.jita,
            destination_location=self.market,
            isk_per_m3=500,
            collateral_modifier=0.01,
            active=True,
        )
        self.factory = report_structure(
            AMAMAKE_SYSTEM_ID,
            "Amamake",
            "Factory",
            SOTIYO_TYPE_ID,
            industry_facility_tax=0.01,
        )
        report_structure(
            AMAMAKE_SYSTEM_ID, "Amamake", "Reactions", TATARA_TYPE_ID
        )

        self.trit = self._type(34, "Tritanium", "Mineral", price=5)
        self.bracket = self._type(
            900301, "Bracket", "Construction Components", price=5_000
        )
        self.engine = self._type(
            900302, "Engine", "Construction Components", price=90_000
        )
        self.sensor = self._type(
            900303, "Sensor", "Construction Components", price=1_000
        )
        self.hull = self._type(900304, "Probe Hull", "Battleship", volume=50)
        self._recipe(self.bracket, [(self.trit, 100)])
        self._recipe(self.engine, [(self.trit, 1000), (self.bracket, 5)])
        self._recipe(self.sensor, [(self.trit, 1000), (self.bracket, 5)])
        self._recipe(
            self.hull,
            [(self.trit, 10_000), (self.engine, 10), (self.sensor, 10)],
        )

    def _type(self, type_id, name, group, price=None, volume=0.01):
        eve_type = EveType.objects.create(
            id=type_id,
            name=name,
            published=True,
            eve_group=self.groups[group],
            volume=volume,
            packaged_volume=volume,
        )
        if price is not None:
            EveMarketPrice.objects.create(
                eve_type=eve_type, adjusted_price=price, average_price=price
            )
            EveMarketItemLocationPrice.objects.create(
                location=self.jita, item=eve_type, sell_price=price
            )
        return eve_type

    def _recipe(self, product, materials, activity_id=1, makes=1):
        blueprint = EveType.objects.create(
            id=product.id + 1000,
            name=f"{product.name} Blueprint",
            published=True,
            eve_group=self.groups["Mineral"],
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=blueprint,
            activity_id=activity_id,
            product_eve_type=product,
            quantity=makes,
        )
        EveIndustryActivityDuration.objects.create(
            eve_type=blueprint, activity_id=activity_id, time=3600
        )
        for material, quantity in materials:
            EveIndustryActivityMaterial.objects.create(
                eve_type=blueprint,
                activity_id=activity_id,
                material_eve_type=material,
                quantity=quantity,
            )

    def _list_for_sale(self, eve_type, price, order_id=1):
        EveMarketItemOrder.objects.create(
            order_id=order_id,
            item=eve_type,
            location=self.market,
            price=price,
            quantity=5,
            is_buy_order=False,
            imported_by_task_uid=1,
        )

    def _sold(self, eve_type, quantity, price, days_ago=1):
        EveMarketInferredSale.objects.create(
            location=self.market,
            item=eve_type,
            quantity=quantity,
            price=price,
            inferred_at=timezone.now() - timedelta(days=days_ago),
            reason=EveMarketInferredSale.REASON_PARTIAL_FILL,
        )

    def _post(self, items, status=200, **fields):
        response = self.client.post(
            f"{BASE}/profit",
            {"items": items, **fields},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def _get(self, type_id, status=200, **item):
        """One item with the usual settings: its own fields, and the
        locations with what is built at the best one."""
        data = self._post([{"type_id": type_id, **item}], status)
        if status != 200:
            return data
        item = data["items"][0]
        for place in data["locations"]:
            if place["key"] == data["location"]:
                place["build_type_ids"] = item["here"]["build_type_ids"]
        return {**data, **item}


class PartsToBuyTestCase(BuildProfitFixtures):
    def test_builds_what_is_cheaper_to_build_and_buys_the_rest(self):
        self._list_for_sale(self.hull, 10_000_000)
        place = self._get(self.hull.id, quantity=2)["locations"][0]
        self.assertEqual(
            place["build_type_ids"], [self.bracket.id, self.engine.id]
        )

    def test_a_bought_part_stays_bought_when_its_inputs_are_built(self):
        """The bracket is built for the engine; that must not bring the
        sensor back into the plan."""
        options = {
            "quantity": 1,
            "facility": "amamake",
            "manufacturing_index": 0.05,
            "reaction_index": 0.05,
        }
        loose = plan_build(
            self.hull, exclude_type_ids=[self.sensor.id], **options
        )
        strict = plan_build(
            self.hull, buy_type_ids=[self.sensor.id], **options
        )
        self.assertIn(
            self.sensor.id, {job.product_type_id for job in loose.jobs}
        )
        built = {job.product_type_id for job in strict.jobs}
        self.assertNotIn(self.sensor.id, built)
        self.assertIn(self.bracket.id, built)
        self.assertEqual(strict.leaf_materials[self.sensor.id][1], 9)

    def test_the_plan_endpoint_buys_strictly_when_asked(self):
        def jobs(**fields):
            response = self.client.post(
                f"{BASE}/plans",
                data={
                    "product_type_id": self.hull.id,
                    "exclude_type_ids": [self.sensor.id],
                    **fields,
                },
                content_type="application/json",
            )
            self.assertEqual(response.status_code, 200, response.content)
            return {job["product_type_id"] for job in response.json()["jobs"]}

        self.assertIn(self.sensor.id, jobs())
        self.assertNotIn(self.sensor.id, jobs(exclude_strictly=True))

    def test_a_part_without_a_price_is_built(self):
        EveMarketItemLocationPrice.objects.filter(item=self.sensor).delete()
        EveMarketPrice.objects.filter(eve_type=self.sensor).delete()
        self._list_for_sale(self.hull, 10_000_000)
        place = self._get(self.hull.id)["locations"][0]
        self.assertIn(self.sensor.id, place["build_type_ids"])
        self.assertEqual(place["unpriced"], [])

    def test_a_material_without_a_price_is_named(self):
        EveMarketItemLocationPrice.objects.filter(item=self.trit).delete()
        EveMarketPrice.objects.filter(eve_type=self.trit).delete()
        place = self._get(self.hull.id)["locations"][0]
        self.assertEqual(place["unpriced"], ["Tritanium"])


class ProfitTestCase(BuildProfitFixtures):
    def test_profit_is_the_lowest_price_less_fees_and_every_cost(self):
        self._list_for_sale(self.hull, 12_000_000, order_id=1)
        self._list_for_sale(self.hull, 10_000_000, order_id=2)
        self._sold(self.hull, 14, 11_000_000)
        self._sold(self.hull, 99, 11_000_000, days_ago=29)
        data = self._get(self.hull.id, quantity=2)
        self.assertEqual(
            data["market"],
            {
                "key": "staging",
                "system_name": "Amamake",
                "unit_price_isk": 10_000_000,
                "sold": 14,
                "days_to_sell": 4,
                "fees_percent": 5,
            },
        )
        place = data["locations"][0]
        self.assertEqual(
            place["cost_isk"],
            place["materials_isk"]
            + place["jobs_and_tax_isk"]
            + place["blueprint_isk"]
            + place["freight_isk"],
        )
        self.assertGreater(place["freight_isk"], 0)
        self.assertGreater(place["jobs_and_tax_isk"], 0)
        self.assertEqual(place["profit_isk"], 19_000_000 - place["cost_isk"])
        self.assertAlmostEqual(
            place["margin_percent"],
            100 * place["profit_isk"] / 19_000_000,
            places=1,
        )
        self.assertEqual(place["structures"][0]["name"], "Amamake - Factory")
        self.assertEqual(
            place["structures"][0]["location_id"], self.factory.location_id
        )

    def test_a_loss_is_a_negative_profit(self):
        self._list_for_sale(self.hull, 1_000)
        place = self._get(self.hull.id, quantity=1)["locations"][0]
        self.assertEqual(place["profit_isk"], 950 - place["cost_isk"])
        self.assertLess(place["margin_percent"], 0)

    def test_sold_out_uses_what_it_sold_for(self):
        self._sold(self.hull, 1, 8_000_000)
        self._sold(self.hull, 3, 12_000_000)
        market = self._get(self.hull.id)["market"]
        self.assertEqual(market["unit_price_isk"], 11_000_000)
        self.assertEqual(market["system_name"], "Amamake")

    def test_listed_but_never_sold_has_no_time_to_sell(self):
        self._list_for_sale(self.hull, 10_000_000)
        market = self._get(self.hull.id)["market"]
        self.assertEqual(market["sold"], 0)
        self.assertIsNone(market["days_to_sell"])

    def test_no_price_anywhere_gives_costs_without_a_profit(self):
        data = self._get(self.hull.id)
        self.assertIsNone(data["market"]["unit_price_isk"])
        self.assertIsNone(data["locations"][0]["profit_isk"])
        self.assertGreater(data["locations"][0]["cost_isk"], 0)

    def test_a_navy_hull_without_an_lp_price_says_its_blueprint_is_missing(
        self,
    ):
        EveType.objects.filter(id=self.hull.id).update(name="Probe Navy Issue")
        place = self._get(self.hull.id)["locations"][0]
        self.assertEqual(place["unpriced"], ["Probe Navy Issue Blueprint"])
        self.assertEqual(place["blueprint_isk"], 0)

    def test_usual_batch_and_bad_requests(self):
        data = self._get(self.hull.id)
        self.assertEqual((data["quantity"], data["quantity_step"]), (10, 1))
        self.assertTrue(data["is_ship"])
        self._get(self.hull.id, status=400, quantity=0)
        self._get(self.hull.id, status=400, quantity=10_000_001)
        self._get(self.trit.id, status=404)
        self._get(1, status=404)


class LocationsTestCase(BuildProfitFixtures):
    def test_best_location_first_and_only_where_it_can_be_made(self):
        report_structure(
            HUOLA_SYSTEM_ID,
            "Huola",
            "Cheap",
            SOTIYO_TYPE_ID,
            industry_facility_tax=0,
            freight_active=True,
        )
        EveFreightRoute.objects.create(
            origin_location=self.jita,
            destination_location=EveLocation.objects.get(
                solar_system_id=HUOLA_SYSTEM_ID
            ),
            isk_per_m3=1,
            collateral_modifier=0,
            active=True,
        )
        # A refinery alone builds no hulls.
        report_structure(30002056, "Resbroko", "Refinery", ATHANOR_TYPE_ID)
        self._list_for_sale(self.hull, 10_000_000)
        places = self._get(self.hull.id)["locations"]
        self.assertEqual(
            [place["key"] for place in places], ["huola", "amamake"]
        )
        self.assertGreater(places[0]["profit_isk"], places[1]["profit_isk"])

    def test_ore_without_a_price_is_not_free(self):
        """No ore has a price here, so the minerals themselves are counted."""
        place = self._get(self.hull.id, quantity=1)["locations"][0]
        self.assertGreater(place["materials_isk"], 5 * 10_000)

    def test_a_system_without_cost_indices_is_left_out(self):
        report_structure(HUOLA_SYSTEM_ID, "Huola", "Yard", SOTIYO_TYPE_ID)

        def indices(system_id, *_args, **_kwargs):
            if system_id == HUOLA_SYSTEM_ID:
                raise ValueError("no cost index")
            return (0.05, 0.05)

        self.indices.side_effect = indices
        places = self._get(self.hull.id)["locations"]
        self.assertEqual([place["key"] for place in places], ["amamake"])

    def test_no_route_costs_what_the_freight_calculator_charges(self):
        """A whole jump freighter trip, not nothing."""
        report_structure(HUOLA_SYSTEM_ID, "Huola", "Yard", SOTIYO_TYPE_ID)
        self._list_for_sale(self.hull, 10_000_000)
        by_key = {
            place["key"]: place
            for place in self._get(self.hull.id)["locations"]
        }
        quote = self.client.get(
            "/api/freight/quote",
            {
                "origin_location_id": self.jita.location_id,
                "destination_location_id": EveLocation.objects.get(
                    solar_system_id=HUOLA_SYSTEM_ID
                ).location_id,
                "m3": 1000,
                "collateral": by_key["huola"]["materials_isk"],
            },
        )
        self.assertEqual(quote.status_code, 200, quote.content)
        self.assertEqual(
            by_key["huola"]["freight_isk"], quote.json()["reward"]
        )

    def test_a_second_look_costs_no_planning(self):
        self._get(self.hull.id, quantity=3)
        with patch("industry.helpers.build_profit.plan_build") as plan:
            self._get(self.hull.id, quantity=3)
        plan.assert_not_called()

    def test_more_locations_cost_few_queries_and_no_calls_outside(self):
        def queries():
            cache.clear()
            with CaptureQueriesContext(connection) as captured:
                build_profit(ItemChoice(self.hull.id, 3))
            return len(captured)

        with patch(
            "industry.helpers.type_breakdown.EveIndustryActivityProduct"
            ".objects._fetch_sde_data_cached"
        ) as sde, patch(
            "industry.helpers.compressed_ore.EveType.objects"
            ".get_or_create_esi"
        ) as esi:
            before = queries()
            report_structure(HUOLA_SYSTEM_ID, "Huola", "Yard", SOTIYO_TYPE_ID)
            after = queries()
        sde.assert_not_called()
        esi.assert_not_called()

        self.assertLess(before, 120)
        self.assertLess(after - before, 40)

    def test_routes_and_the_baseline_are_read_once(self):
        report_structure(HUOLA_SYSTEM_ID, "Huola", "Yard", SOTIYO_TYPE_ID)
        module = "industry.helpers.build_profit"
        with patch(
            f"{module}.baseline_location", wraps=baseline_location
        ) as baseline, patch(
            f"{module}.find_inbound_freight_route",
            wraps=find_inbound_freight_route,
        ) as inbound:
            build_profit(ItemChoice(self.hull.id, 3))
        self.assertEqual(baseline.call_count, 1)
        asked = [call.args[0] for call in inbound.call_args_list]
        self.assertTrue(asked)
        self.assertEqual(len(asked), len(set(asked)))


class ReactionTestCase(BuildProfitFixtures):
    def setUp(self):
        super().setUp()
        self.fiber = self._type(
            900310, "Probe Fiber", "Composite", price=50_000, volume=1
        )
        self._recipe(self.fiber, [(self.trit, 100)], activity_id=11, makes=200)

    def test_a_reaction_sells_in_jita_and_pays_to_get_there(self):
        self._list_for_sale(self.fiber, 999_999)
        one_way = self._get(self.fiber.id, quantity=1000)
        self.assertIsNone(one_way["market"]["system_name"])
        self.assertEqual(one_way["market"]["unit_price_isk"], 50_000)
        self.assertIsNone(one_way["market"]["sold"])
        self.assertEqual(one_way["quantity_step"], 200)
        EveFreightRoute.objects.create(
            origin_location=self.market,
            destination_location=self.jita,
            isk_per_m3=300,
            collateral_modifier=0,
            active=True,
        )
        cache.clear()
        there_and_back = self._get(self.fiber.id, quantity=1000)
        inbound = self._inbound(1000)
        self.assertEqual(
            there_and_back["locations"][0]["freight_isk"], inbound + 300_000
        )

    def _inbound(self, quantity):
        with patch(
            "industry.helpers.build_profit.freight_out_isk", return_value=0
        ):
            cache.clear()
            return build_profit(ItemChoice(self.fiber.id, quantity))[
                "locations"
            ][0]["freight_isk"]

    def test_big_loads_without_a_route_take_more_trips(self):
        capacity = FreightPricingSettings.load().capacity_m3
        one = self._out(capacity)
        two = self._out(capacity + 200)
        self.assertGreater(one, 0)
        self.assertGreater(two, one * 1.5)

    def _out(self, quantity):
        cache.clear()
        with patch(
            "industry.helpers.build_profit.freight_in_isk", return_value=0
        ):
            total = build_profit(ItemChoice(self.fiber.id, quantity))[
                "locations"
            ][0]
        return total["freight_isk"] - self._inbound(quantity)


class BuildIdeasTestCase(BuildProfitFixtures):
    def test_shows_ships_that_sell_and_earn(self):
        self._list_for_sale(self.hull, 10_000_000)
        self._sold(self.hull, 7, 10_000_000)
        # Sells, but at a loss.
        loser = self._type(900320, "Loser", "Battleship")
        self._recipe(loser, [(self.trit, 10_000)])
        self._list_for_sale(loser, 10, order_id=2)
        self._sold(loser, 100, 10)
        # Sells, but nothing makes it.
        self._sold(self._type(900321, "Relic", "Battleship"), 5, 10_000_000)
        # Not a ship.
        self._sold(self.engine, 500, 1_000_000)
        self.assertEqual(refresh_build_ideas(), 1)
        ideas = self.client.get(f"{BASE}/ideas").json()
        self.assertEqual([row["name"] for row in ideas], ["Probe Hull"])
        self.assertEqual(ideas[0]["sold"], 7)
        self.assertEqual(ideas[0]["market_name"], "Amamake")
        best = self._get(self.hull.id)
        self.assertEqual(
            ideas[0]["profit_each_isk"],
            best["locations"][0]["profit_isk"] // best["quantity"],
        )

    def test_leaves_out_a_ship_whose_cost_is_not_known(self):
        EveType.objects.filter(id=self.hull.id).update(name="Probe Navy Issue")
        self._list_for_sale(self.hull, 10_000_000)
        self._sold(self.hull, 7, 10_000_000)
        self.assertEqual(refresh_build_ideas(), 0)

    def test_a_request_queues_the_refresh_and_never_computes(self):
        with patch(
            "industry.tasks.refresh_build_ideas_task.delay"
        ) as delay, patch(
            "industry.helpers.build_ideas.compute_build_ideas"
        ) as compute:
            self.assertEqual(build_ideas(), [])
            self.assertEqual(build_ideas(), [])
        delay.assert_called_once_with()
        compute.assert_not_called()
