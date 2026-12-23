"""Choosing what to build, invent and how, for one or several items (#3783)."""

import time
from unittest.mock import patch

from django.test import override_settings

from freight.models import EveFreightRoute
from industry.endpoints.planner.post_profit import NEW_ITEMS
from industry.helpers.build_planner import plan_build
from industry.helpers.facility_profiles import HUOLA_SYSTEM_ID, SOTIYO_TYPE_ID
from industry.models import InventionDecryptor, InventionOutcome
from industry.tests.facility_fixtures import report_structure
from industry.tests.test_build_profit import BASE, BuildProfitFixtures


class BatchFixtures(BuildProfitFixtures):
    def setUp(self):
        super().setUp()
        self._list_for_sale(self.hull, 10_000_000)

    def _one(self, quantity=2, status=200, item=None, **fields):
        return self._post(
            [
                {
                    "type_id": self.hull.id,
                    "quantity": quantity,
                    **(item or {}),
                }
            ],
            status,
            **fields,
        )

    def _parts(self, **fields):
        return {part["name"]: part for part in self._one(**fields)["parts"]}

    def _second_hull(self, price=6_000_000):
        frigate = self._type(900305, "Probe Frigate", "Battleship", volume=50)
        self._recipe(frigate, [(self.trit, 5_000), (self.engine, 4)])
        self._list_for_sale(frigate, price, order_id=77)
        return frigate


class BuildOrBuyTestCase(BatchFixtures):
    def test_each_part_says_what_building_it_saves(self):
        parts = self._parts()
        self.assertTrue(parts["Engine"]["build"])
        self.assertGreater(parts["Engine"]["saving_isk"], 0)
        self.assertGreater(parts["Engine"]["margin_percent"], 0)
        self.assertFalse(parts["Sensor"]["build"])
        self.assertLess(parts["Sensor"]["saving_isk"], 0)
        # Sorted by saving, so what matters most is on top.
        self.assertEqual(list(parts)[-1], "Sensor")

    def test_buying_a_part_costs_the_saving_it_showed(self):
        before = self._one()
        engine = next(p for p in before["parts"] if p["name"] == "Engine")
        after = self._one(buy=[self.engine.id])
        lost = (
            before["locations"][0]["profit_isk"]
            - after["locations"][0]["profit_isk"]
        )
        self.assertAlmostEqual(
            lost / engine["saving_isk"], 1, delta=0.05, msg=(lost, engine)
        )
        names = {part["name"]: part["build"] for part in after["parts"]}
        # Only the engine used brackets, so they are gone with it.
        self.assertEqual(names, {"Engine": False, "Sensor": False})

    def test_a_part_that_loses_money_is_built_when_asked(self):
        part = self._parts(build=[self.sensor.id])["Sensor"]
        self.assertTrue(part["build"])
        self.assertLess(part["saving_isk"], 0)

    def test_buy_wins_when_a_part_is_in_both(self):
        both = [self.engine.id]
        self.assertFalse(self._parts(build=both, buy=both)["Engine"]["build"])


class SettingsTestCase(BatchFixtures):
    def _best(self, item=None, **settings):
        return self._one(item=item, settings=settings)["locations"][0]

    def test_no_freight(self):
        paid, free = self._best(), self._best(freight=False)
        self.assertGreater(paid["freight_isk"], 0)
        self.assertEqual(free["freight_isk"], 0)
        self.assertGreater(free["profit_isk"], paid["profit_isk"])

    def test_paying_less_than_jita_sell(self):
        usual = self._best(freight=False)
        under = self._best(freight=False, jita_percent=-10)
        self.assertEqual(
            under["materials_isk"], round(usual["materials_isk"] * 0.9)
        )

    def test_selling_in_jita(self):
        data = self._one(settings={"sell_in": "jita"})
        self.assertIsNone(data["items"][0]["market"]["system_name"])

    def test_my_blueprint_changes_the_item_and_not_its_parts(self):
        def trit(me):
            plan = self._best(item={"me": me, "te": 0}, freight=False)
            return plan["materials_isk"]

        # 10,000 Tritanium a hull, two hulls, less the structure's own bonus.
        self.assertGreater(trit(0), trit(10))
        item = self._one(item={"me": 7, "te": 14})["items"][0]["here"]
        self.assertEqual((item["blueprint_me"], item["blueprint_te"]), (7, 14))

    def test_a_longest_job_splits_the_work(self):
        def plan(**limit):
            return plan_build(
                self.hull,
                quantity=10,
                manufacturing_index=0.05,
                reaction_index=0.05,
                **limit,
            )

        def longest(job):
            return job.duration_seconds / job.runs * job.runs_per_job

        whole = {job.product_type_id: job for job in plan().jobs}
        split = {
            job.product_type_id: job
            for job in plan(max_job_seconds=2 * 3600).jobs
        }
        self.assertGreater(longest(whole[self.engine.id]), 2 * 3600)
        for job in split.values():
            self.assertLessEqual(longest(job), 2 * 3600)
        self.assertGreater(split[self.hull.id].job_count, 1)
        # Every job rounds its materials up, so more jobs use more.
        self.assertGreaterEqual(
            split[self.hull.id].materials[1].quantity,
            whole[self.hull.id].materials[1].quantity,
        )

    def test_one_run_longer_than_the_limit_is_not_split(self):
        plan = plan_build(
            self.hull,
            quantity=3,
            manufacturing_index=0.05,
            reaction_index=0.05,
            max_job_seconds=1,
        )
        root = next(
            job for job in plan.jobs if job.product_type_id == self.hull.id
        )
        self.assertEqual((root.job_count, root.runs_per_job), (3, 1))

    def test_settings_out_of_range_are_refused(self):
        for settings in (
            {"jita_percent": 101},
            {"max_job_hours": 0},
            {"refining_tax_percent": 51},
            {"sell_in": "dodixie"},
        ):
            with self.subTest(settings):
                self._one(settings=settings, status=422)


class PlanEndpointSettingsTestCase(BatchFixtures):
    """The step-by-step planner takes the same settings."""

    def _plan(self, **fields):
        response = self.client.post(
            f"{BASE}/plans",
            {"product_type_id": self.hull.id, "quantity": 10, **fields},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_longest_job_and_refining_tax(self):
        jobs = self._plan(max_job_hours=2)["jobs"]
        self.assertTrue(any(job["job_count"] > 1 for job in jobs))
        ore = self._plan(compressed=True, refining_tax_percent=7.5)
        self.assertEqual(ore["compressed_ore"]["reprocessing_tax"], 0.075)


class SeveralItemsTestCase(BatchFixtures):
    def _both(self, **fields):
        self.frigate = getattr(self, "frigate", None) or self._second_hull()
        return self._post(
            [
                {"type_id": self.hull.id, "quantity": 2},
                {"type_id": self.frigate.id, "quantity": 3},
            ],
            **fields,
        )

    def test_items_add_up(self):
        data = self._both()
        place = data["locations"][0]
        here = [item["here"] for item in data["items"]]
        self.assertEqual(
            place["profit_isk"], sum(row["profit_isk"] for row in here)
        )
        self.assertEqual(
            place["cost_isk"],
            place["materials_isk"]
            + place["jobs_and_tax_isk"]
            + place["blueprint_isk"]
            + place["freight_isk"],
        )

    def test_parts_of_several_items_are_one_row(self):
        parts = self._both()["parts"]
        engines = [part for part in parts if part["name"] == "Engine"]
        self.assertEqual(len(engines), 1)
        alone = self._parts()["Engine"]["quantity"]
        self.assertGreater(engines[0]["quantity"], alone)

    def test_several_items_share_a_trip(self):
        """Huola has no freight route, so a trip costs the same half full."""
        report_structure(HUOLA_SYSTEM_ID, "Huola", "Yard", SOTIYO_TYPE_ID)

        def huola(data):
            return next(
                row for row in data["locations"] if row["key"] == "huola"
            )

        together = huola(self._both(location="huola"))
        apart = (
            huola(self._one())["freight_isk"]
            + huola(self._post([{"type_id": self.frigate.id, "quantity": 3}]))[
                "freight_isk"
            ]
        )
        self.assertLess(together["freight_isk"], apart * 0.6)
        data = self._both(location="huola")
        self.assertEqual(data["location"], "huola")
        self.assertEqual(
            sum(item["here"]["cost_isk"] for item in data["items"]),
            huola(data)["cost_isk"],
        )

    def test_an_item_without_a_price_leaves_the_total_open(self):
        self.frigate = self._second_hull()
        self.frigate.evemarketitemorder_set.all().delete()
        place = self._both()["locations"][0]
        self.assertIsNone(place["profit_isk"])
        self.assertGreater(place["cost_isk"], 0)

    def test_a_location_must_make_every_item(self):
        fiber = self._type(900310, "Probe Fiber", "Composite", price=50_000)
        self._recipe(fiber, [(self.trit, 100)], activity_id=11, makes=200)
        report_structure(HUOLA_SYSTEM_ID, "Huola", "Yard", SOTIYO_TYPE_ID)
        data = self._post([{"type_id": self.hull.id}, {"type_id": fiber.id}])
        self.assertEqual(
            [place["key"] for place in data["locations"]], ["amamake"]
        )

    def test_nowhere_makes_them_all(self):
        self.factory.delete()
        data = self._one()
        self.assertEqual((data["locations"], data["location"]), ([], None))
        self.assertIsNone(data["items"][0]["here"])

    def test_changing_one_item_plans_that_item_only(self):
        self._both()
        with patch(
            "industry.helpers.build_profit.plan_build", wraps=plan_build
        ) as plan:
            self._post(
                [
                    {"type_id": self.hull.id, "quantity": 2},
                    {"type_id": self.frigate.id, "quantity": 4},
                ]
            )
        self.assertEqual(
            {call.args[0].id for call in plan.call_args_list},
            {self.frigate.id},
        )

    def test_bad_lists(self):
        item = {"type_id": self.hull.id}
        self._post([item, item], 400)
        self._post([{"type_id": i + 1} for i in range(11)], 400)
        self._post([], 422)
        self._post([item, {"type_id": self.trit.id}], 404)

    def test_a_month_of_sales(self):
        self._sold(self.hull, 14, 10_000_000)
        self.assertIsNone(self._one(15)["items"][0]["month_quantity"])
        self.assertEqual(self._one(16)["items"][0]["month_quantity"], 15)

    def test_nothing_sold_has_no_month(self):
        self.assertIsNone(self._one(500)["items"][0]["month_quantity"])


class WorkLimitTestCase(BatchFixtures):
    def test_a_part_of_one_item_leaves_the_others_cached(self):
        frigate = self._second_hull()
        self._post([{"type_id": self.hull.id}, {"type_id": frigate.id}])
        with patch(
            "industry.helpers.build_profit._compute",
            side_effect=AssertionError,
        ):
            self._post([{"type_id": frigate.id}], buy=[self.sensor.id, 34567])

    def test_near_equal_percentages_share_an_answer(self):
        self._one(settings={"jita_percent": 1.01})
        with patch(
            "industry.helpers.build_profit._compute",
            side_effect=AssertionError,
        ):
            self._one(settings={"jita_percent": 1.02})

    def test_only_items_not_worked_out_yet_count_to_the_limit(self):
        with override_settings(API_THROTTLE_DISABLED=False), patch.object(
            NEW_ITEMS, "num_requests", 2
        ):
            self._one(quantity=1)
            self._one(quantity=1)
            self._one(quantity=2)
            self._one(quantity=1)
            self._one(quantity=3, status=429)

    def test_a_million_short_jobs_are_worked_out_at_once(self):
        started = time.monotonic()
        self._one(quantity=10_000_000, settings={"max_job_hours": 1})
        self.assertLess(time.monotonic() - started, 5)


class InventionTestCase(BatchFixtures):
    def setUp(self):
        super().setUp()
        patcher = patch(
            "industry.helpers.invention_planner.fetch_system_science_indices",
            return_value=(0.05, 0.05),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.core = self._type(900320, "Datacore", "Mineral", price=20_000)
        InventionOutcome.objects.create(
            source_type_id=900399,
            source_name="Probe Blueprint",
            source_kind=InventionOutcome.SOURCE_T1_BLUEPRINT,
            blueprint_type_id=self.hull.id + 1000,
            product_type_id=self.hull.id,
            probability=0.3,
            runs=1,
            time_seconds=100,
            materials=[[self.core.id, 5]],
        )
        for number, (name, chance, price) in enumerate(
            (("Parity", 1.5, 10_000), ("Dear", 1.1, 5_000_000), ("Rare", 2, 0))
        ):
            decryptor = self._type(
                900330 + number, name, "Mineral", price=price or None
            )
            InventionDecryptor.objects.create(
                type_id=decryptor.id,
                name=name,
                probability_multiplier=chance,
                runs_modifier=1,
                me_modifier=1,
                te_modifier=-2,
            )

    def test_decryptors_by_profit_without_the_ones_with_no_price(self):
        data = self._one(with_inventions=True)
        (invention,) = data["inventions"]
        rows = invention["decryptors"]
        self.assertEqual(
            [row["decryptor_type_id"] for row in rows], [900330, None, 900331]
        )
        profits = [row["profit_isk"] for row in rows]
        self.assertEqual(profits, sorted(profits, reverse=True))
        self.assertGreater(rows[0]["chance"], rows[1]["chance"])
        self.assertEqual(rows[0]["runs_per_copy"], 2)

    def test_the_planner_picks_the_best_one(self):
        item = self._one()["items"][0]
        self.assertTrue(item["is_invented"])
        self.assertEqual(
            item["here"]["invention"]["decryptor_type_id"], 900330
        )

    def test_a_picked_decryptor_earns_what_its_row_said(self):
        rows = self._one(with_inventions=True)["inventions"][0]["decryptors"]
        for row in rows:
            decryptor = str(row["decryptor_type_id"] or "none")
            with self.subTest(decryptor):
                here = self._one(item={"decryptor": decryptor})["items"][0]
                self.assertEqual(here["here"]["profit_isk"], row["profit_isk"])

    def test_my_own_copies_cost_no_invention(self):
        invented = self._one()["items"][0]["here"]
        mine = self._one(item={"me": 2, "te": 4})["items"][0]["here"]
        self.assertIsNone(mine["invention"])
        self.assertEqual((mine["blueprint_me"], mine["blueprint_te"]), (2, 4))
        self.assertLess(mine["cost_isk"], invented["cost_isk"])

    def test_a_picked_decryptor_without_a_price_is_named(self):
        data = self._one(item={"decryptor": "900332"})
        self.assertIn("Rare", data["locations"][0]["unpriced"])
        self.assertNotIn("Rare", self._one()["locations"][0]["unpriced"])

    def test_the_copy_says_what_it_is_invented_from(self):
        invention = self._one()["items"][0]["here"]["invention"]
        self.assertEqual(invention["source_type_id"], 900399)

    def test_not_compared_unless_asked(self):
        with patch(
            "industry.helpers.build_batch.compare_inventions"
        ) as compare:
            self.assertEqual(self._one()["inventions"], [])
        compare.assert_not_called()

    def test_a_decryptor_that_does_not_exist(self):
        self._one(item={"decryptor": "12"}, status=400)
        self._one(item={"decryptor": "best"}, status=422)


class BuildListTestCase(BatchFixtures):
    def _read(self, paste):
        response = self.client.post(
            f"{BASE}/build-list",
            {"paste": paste},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_reads_what_can_be_built(self):
        data = self._read("Probe Hull\t1,000\nengine x2\nTritanium 5\nNope 3")
        self.assertEqual(
            [(item["name"], item["quantity"]) for item in data["items"]],
            [("Probe Hull", 1000), ("Engine", 2)],
        )
        self.assertEqual(data["left_out"], ["Tritanium", "Nope"])

    def test_two_spellings_of_one_item_are_one(self):
        data = self._read("Probe Hull 2\nprobe hull 3")
        self.assertEqual(
            [item["quantity"] for item in data["items"]], [5], data
        )

    def test_past_the_tenth_is_left_out(self):
        names = []
        for number in range(11):
            part = self._type(
                910000 + number * 3, f"Part {chr(65 + number)}", "Mineral"
            )
            self._recipe(part, [(self.trit, 1)])
            names.append(part.name)
        data = self._read("\n".join(f"{name} 1" for name in names))
        self.assertEqual(len(data["items"]), 10)
        self.assertEqual(data["left_out"], ["Part K"])

    def test_nothing_readable(self):
        self.assertEqual(self._read("  "), {"items": [], "left_out": []})


class NoRouteTestCase(BatchFixtures):
    def test_a_route_with_a_minimum_is_paid_once(self):
        EveFreightRoute.objects.update(min_fee_millions=20)
        frigate = self._second_hull()
        data = self._post(
            [
                {"type_id": self.hull.id, "quantity": 1},
                {"type_id": frigate.id, "quantity": 1},
            ]
        )
        freight = data["locations"][0]["freight_isk"]
        self.assertGreaterEqual(freight, 20_000_000)
        self.assertLess(freight, 21_000_000)
