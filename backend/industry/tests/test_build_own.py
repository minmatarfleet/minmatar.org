"""Building with the pilot's own stock, blueprints and skills (#3783)."""

from unittest.mock import patch

from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from eveonline.helpers.characters.update import update_character_assets
from eveonline.models import (
    EveCharacterAsset,
    EveCharacterBlueprint,
    EveCharacterSkill,
)
from industry.helpers.build_options import BuildOptions, ItemChoice
from industry.helpers.build_profit import location_profit, plan_item
from industry.helpers.facility_profiles import HUOLA_SYSTEM_ID, SOTIYO_TYPE_ID
from industry.helpers.own_stock import own_stock, store_character_stock
from industry.helpers.reported_facilities import get_facility
from industry.helpers.stored_data import stored_data
from industry.models import CharacterStock, InventionOutcome, PastedStock
from industry.tests.facility_fixtures import report_structure
from industry.tests.test_saved_plans import PlanFixtures
from market.models import FittingBuyOrder, FittingBuyOrderItem

BIG = 10**9


class OwnFixtures(PlanFixtures):
    def setUp(self):
        super().setUp()
        self.builder = self._character(self.pilot, "Arda Main", 100)

    def _has(self, eve_type, quantity, location_id=None, character=None):
        CharacterStock.objects.create(
            character=character or self.builder,
            location_id=location_id or self.market.location_id,
            type_id=eve_type.id,
            quantity=quantity,
        )

    def _owns(self, product, me, te, runs=-1, copies=1, character=None):
        for _ in range(copies):
            EveCharacterBlueprint.objects.create(
                item_id=EveCharacterBlueprint.objects.count() + 1,
                character=character or self.builder,
                type_id=product.id + 1000,
                location_id=1,
                location_flag="Hangar",
                material_efficiency=me,
                time_efficiency=te,
                quantity=-1 if runs == -1 else -2,
                runs=runs,
            )

    def _profit(self, user=None, items=None, **settings):
        body = {"settings": settings}
        if items:
            body["items"] = items
        return self._send("profit", user or self.pilot, **body)

    def _here(self, *args, **kwargs):
        data = self._profit(*args, **kwargs)
        return next(
            row for row in data["locations"] if row["key"] == data["location"]
        )


class StockProfitTestCase(OwnFixtures):
    def test_what_you_have_costs_nothing(self):
        before = self._here(buy_ore=False)
        self._has(self.trit, 1_000)
        after = self._here(buy_ore=False)
        self.assertEqual(after["stock_isk"], 5_000)
        self.assertEqual(
            before["materials_isk"] - after["materials_isk"], 5_000
        )
        self.assertGreater(after["profit_isk"], before["profit_isk"])
        self.assertLess(after["freight_isk"], before["freight_isk"])
        self.assertEqual(before["stock_isk"], 0)

    def test_switched_off_or_signed_out_it_does_not_count(self):
        self._has(self.trit, 1_000)
        self.assertEqual(self._here(use_stock=False)["stock_isk"], 0)
        self.assertEqual(self._best()["stock_isk"], 0)
        self.assertEqual(self._here(self.member)["stock_isk"], 0)

    def test_only_what_is_at_the_location_counts(self):
        report_structure(HUOLA_SYSTEM_ID, "Huola", "Other", SOTIYO_TYPE_ID)
        cache.clear()
        self._has(self.trit, 1_000)
        rows = {
            row["key"]: row["stock_isk"]
            for row in self._profit(buy_ore=False)["locations"]
        }
        self.assertEqual(rows, {"amamake": 5_000, "huola": 0})

    def test_every_character_and_container_adds_up(self):
        alt = self._character(self.pilot, "Arda Alt", 101)
        self._has(self.trit, 1_000)
        self._has(self.trit, 500, character=alt)
        self._has(self.trit, 200, location_id=self.factory.location_id)
        self.assertEqual(self._here(buy_ore=False)["stock_isk"], 8_500)

    def test_more_than_needed_is_used_once(self):
        self._has(self.trit, BIG)
        row = self._here(buy_ore=False, freight=False)
        self.assertLess(row["stock_isk"], 5 * BIG)
        # Only the sensors are left to buy.
        self.assertLess(row["materials_isk"], 25_000)

    def test_a_finished_part_is_not_built_again(self):
        parts = {p["name"]: p for p in self._profit()["parts"]}
        needed = parts["Engine"]["quantity"]
        self._has(self.engine, needed - 1)
        some = {p["name"]: p for p in self._profit()["parts"]}
        self.assertEqual(some["Engine"]["quantity"], 1)
        CharacterStock.objects.update(quantity=needed)
        data = self._profit()
        names = {p["name"] for p in data["parts"]}
        # The brackets were for the engines.
        self.assertEqual(names, {"Sensor"})
        self.assertEqual(data["items"][0]["here"]["build_type_ids"], [])

    def test_the_item_itself_is_not_taken_from_stock(self):
        before = self._here()
        self._has(self.hull, 50)
        self.assertEqual(self._here(), before)

    def test_two_items_do_not_use_the_same_stock(self):
        frigate = self._second_hull()
        items = [
            {"type_id": self.hull.id, "quantity": 2},
            {"type_id": frigate.id, "quantity": 2},
        ]
        self._has(self.trit, 1_000)
        row = self._here(items=items, buy_ore=False)
        self.assertEqual(row["stock_isk"], 5_000)
        CharacterStock.objects.update(quantity=BIG)
        cache.clear()
        both = self._here(items=items, buy_ore=False)["stock_isk"]
        alone = [
            self._here(items=[item], buy_ore=False)["stock_isk"]
            for item in items
        ]
        self.assertEqual(both, sum(alone))

    def test_compressed_ore_in_stock_is_refined_first(self):
        before = self._here()
        ore = before["ore"]["Compressed Veldspar"]
        veldspar = type(self.trit).objects.get(name="Compressed Veldspar")
        self._has(veldspar, 100)
        after = self._here()
        # All of it is refined, a hundred of it isn't bought.
        self.assertEqual(after["ore"], before["ore"])
        self.assertEqual(after["stock_isk"], 1_500)
        self.assertEqual(
            before["materials_isk"] - after["materials_isk"], 1_500
        )
        self.assertEqual(after["jobs_and_tax_isk"], before["jobs_and_tax_isk"])
        # With all the ore in stock refining it is still taxed.
        CharacterStock.objects.update(quantity=ore)
        self.assertEqual(
            self._here()["jobs_and_tax_isk"], before["jobs_and_tax_isk"]
        )

    def test_uncompressed_ore_counts_for_its_minerals(self):
        dense = self._type(17471, "Veldspar III-Grade", "Mineral", price=10)
        before = self._here()
        self._has(dense, 1_050)
        after = self._here()
        # Only whole portions of a hundred refine.
        self.assertEqual(after["ore"]["Veldspar III-Grade"], 1_000)
        self.assertLess(
            after["ore"]["Compressed Veldspar"],
            before["ore"]["Compressed Veldspar"],
        )
        self.assertLess(after["materials_isk"], before["materials_isk"])

    def test_compressed_ore_nobody_would_buy_counts_too(self):
        scordite = self._type(
            62520, "Compressed Scordite", "Mineral", price=20
        )
        before = self._here()
        self.assertNotIn("Compressed Scordite", before["ore"])
        self._has(scordite, 1_000)
        after = self._here()
        self.assertEqual(after["ore"]["Compressed Scordite"], 1_000)
        self.assertEqual(after["stock_isk"], 20_000)
        self.assertLess(after["materials_isk"], before["materials_isk"])

    def test_each_refiner_is_compared_with_the_stock_they_leave(self):
        """A worse one takes more ore for the first item."""
        self._character(self.pilot, "Arda Alt", 101, levels=(0, 0, 0, 0))
        frigate = self._second_hull()
        items = [
            {"type_id": self.hull.id, "quantity": 20},
            {"type_id": frigate.id, "quantity": 20},
        ]
        veldspar = type(self.trit).objects.get(name="Compressed Veldspar")
        ore = self._here(items=items)["ore"]["Compressed Veldspar"]
        self._has(veldspar, ore)
        data = self._send(
            "profit", self.pilot, items=items, with_refiners=True
        )
        rows = {
            row["character_id"]: row["profit_isk"]
            for row in data["refiners"]["characters"]
        }
        for character_id, profit in rows.items():
            picked = self._send(
                "profit", self.pilot, items=items, refiner=character_id
            )
            self.assertEqual(picked["locations"][0]["profit_isk"], profit)
        self.assertGreater(rows[100], rows[101])

    def test_stock_that_does_not_matter_shares_the_answer(self):
        """Most of the cost of the page is new plans."""
        self._has(self._type(900350, "Junk", "Mineral", price=1), 10)
        # Without ore nobody's skills matter.
        self._send("profit", settings={"buy_ore": False})
        with patch(
            "industry.helpers.build_profit._compute",
            side_effect=AssertionError("worked out again"),
        ):
            self._profit(buy_ore=False)

    def test_the_decryptors_and_datacores_you_have(self):
        core = self._type(900320, "Datacore", "Mineral", price=20_000)
        InventionOutcome.objects.create(
            source_type_id=900399,
            source_name="Probe Blueprint",
            source_kind=InventionOutcome.SOURCE_T1_BLUEPRINT,
            blueprint_type_id=self.hull.id + 1000,
            product_type_id=self.hull.id,
            probability=0.3,
            runs=1,
            time_seconds=100,
            materials=[[core.id, 5]],
        )
        with patch(
            "industry.helpers.invention_planner.fetch_system_science_indices",
            return_value=(0.05, 0.05),
        ):
            before = self._here(buy_ore=False)
            self._has(core, 3)
            after = self._here(buy_ore=False)
            self.assertEqual(after["stock_isk"], 60_000)
            self.assertAlmostEqual(
                before["materials_isk"] - after["materials_isk"],
                60_000,
                delta=1,
            )
            plan = self._plan(self._saved())
        bought = {row["name"]: row for row in plan["current"]["lines"]}
        had = {row["name"]: row for row in plan["current"]["stock"]}
        self.assertEqual(had["Datacore"]["quantity"], 3)
        self.assertEqual((bought["Datacore"]["quantity"] + 3) % 5, 0)


class OwnBlueprintTestCase(OwnFixtures):
    def _item(self, **item):
        data = self._profit(
            items=[{"type_id": self.hull.id, "quantity": 2, **item}]
        )
        here = data["items"][0]["here"]
        return (
            here["blueprint_me"],
            here["blueprint_te"],
            here["own_blueprint"],
        )

    def test_your_own_original_replaces_the_researched_one(self):
        self.assertEqual(self._item(), (10, 20, False))
        self._owns(self.hull, 4, 8)
        self.assertEqual(self._item(), (4, 8, True))
        self._owns(self.hull, 9, 2)
        self.assertEqual(self._item(), (9, 2, True))

    def test_what_the_pilot_says_wins(self):
        self._owns(self.hull, 4, 8)
        self.assertEqual(self._item(me=7, te=6), (7, 6, False))
        self.assertEqual(self._item(use_own=False), (10, 20, False))

    def test_copies_count_when_there_are_enough(self):
        self._owns(self.hull, 3, 4, runs=1)
        self.assertEqual(self._item(), (10, 20, False))
        self._owns(self.hull, 3, 4, runs=1)
        self.assertEqual(self._item(), (3, 4, True))

    def test_one_copy_is_one_job(self):
        self._owns(self.hull, 3, 4, runs=1, copies=2)
        plan_id, plan = self._at("build")
        while plan["current"]["shares"][0]["jobs"][0]["name"] != "Probe Hull":
            plan = self._patch(plan_id, stage=plan["stage"] + 1)
        [job] = plan["current"]["shares"][0]["jobs"]
        self.assertEqual((job["jobs"], job["runs"]), (2, 1))

    def test_a_larger_batch_needs_enough_copies_too(self):
        self._sold(self.hull, 100, 1_000_000)
        self._owns(self.hull, 3, 4, runs=1, copies=10)
        batch = {"type_id": self.hull.id, "quantity": 9}
        with patch(
            "industry.helpers.build_profit.location_profit",
            wraps=location_profit,
        ) as planned:
            self._send("improvements", self.pilot, items=[batch])
        sizes = {call.args[1].quantity for call in planned.call_args_list}
        self.assertIn(10, sizes)
        self.assertLessEqual(max(sizes), 10)

    def test_an_original_like_the_assumed_one_shares_the_answer(self):
        self._send("profit", settings={"buy_ore": False})
        self._owns(self.engine, 10, 20)
        with patch(
            "industry.helpers.build_profit._compute",
            side_effect=AssertionError,
        ):
            self._here(buy_ore=False)

    def test_someone_elses_blueprint_does_not_count(self):
        other = self._character(self.member, "Mirsa Main", 200)
        self._owns(self.hull, 4, 8, character=other)
        self.assertEqual(self._item(), (10, 20, False))

    def test_an_original_of_a_part_counts_but_its_copies_do_not(self):
        before = self._here(buy_ore=False)
        self._owns(self.engine, 0, 0, runs=100)
        self.assertEqual(
            self._here(buy_ore=False)["materials_isk"], before["materials_isk"]
        )
        self._owns(self.engine, 0, 0)
        self.assertGreater(
            self._here(buy_ore=False)["materials_isk"], before["materials_isk"]
        )

    def test_copies_of_a_faction_hull_still_count_their_lp(self):
        with patch(
            "industry.helpers.build_profit.is_faction_navy_hull",
            return_value=True,
        ), patch(
            "industry.helpers.build_work.is_faction_navy_hull",
            return_value=True,
        ), patch(
            "industry.helpers.build_profit.navy_bpc_isk_for_product",
            return_value=(1_000_000, None),
        ):
            self.assertEqual(self._here()["blueprint_isk"], 1_000_000)
            self.assertTrue(self._plan(self._saved())["current"]["copies"])
            self._owns(self.hull, 0, 0, runs=2)
            here = self._here()
            self.assertEqual(here["blueprint_isk"], 1_000_000)
            # Nothing to get from the LP store, though.
            self.assertEqual(
                self._plan(self._saved())["current"]["copies"], []
            )

    def test_a_saved_plan_looks_the_blueprint_up_again(self):
        self._owns(self.hull, 4, 8)
        plan = self._plan(self._saved())
        [item] = plan["choice"]["items"]
        self.assertEqual((item["me"], item["use_own"]), (None, True))


class OwnInventionTestCase(OwnFixtures):
    SKILLS = (11433, 11441, 21790)

    def setUp(self):
        super().setUp()
        patcher = patch(
            "industry.helpers.invention_planner.fetch_system_science_indices",
            return_value=(0.05, 0.05),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        InventionOutcome.objects.create(
            source_type_id=900399,
            source_name="Probe Blueprint",
            source_kind=InventionOutcome.SOURCE_T1_BLUEPRINT,
            blueprint_type_id=self.hull.id + 1000,
            product_type_id=self.hull.id,
            probability=0.3,
            runs=1,
            time_seconds=100,
            materials=[],
            science_skill_ids=list(self.SKILLS[:2]),
            encryption_skill_id=self.SKILLS[2],
        )

    def _learn(self, character, *levels):
        for skill_id, level in zip(self.SKILLS, levels):
            EveCharacterSkill.objects.create(
                character=character,
                skill_id=skill_id,
                skill_level=level,
                skill_points=1,
            )

    def _invention(self, **fields):
        data = self._send("profit", self.pilot, **fields)
        return data["items"][0]["here"], data["inventions"]

    def test_the_chance_is_that_of_your_best_inventor(self):
        best = 0.3 * (1 + 10 / 30 + 4 / 40)
        self.assertAlmostEqual(
            self._invention()[0]["invention"]["chance"], best
        )
        # Can't invent it: one of the skills is missing.
        self._learn(self.builder, 5, 5)
        self.assertAlmostEqual(
            self._invention()[0]["invention"]["chance"], best
        )
        alt = self._character(self.pilot, "Arda Alt", 101)
        self._learn(alt, 3, 3, 3)
        self.assertAlmostEqual(
            self._invention()[0]["invention"]["chance"],
            0.3 * (1 + 6 / 30 + 3 / 40),
        )

    def test_enough_copies_need_no_invention(self):
        self._learn(self.builder, 3, 3, 3)
        self._owns(self.hull, 2, 4, runs=1, copies=2)
        here, inventions = self._invention(with_inventions=True)
        self.assertIsNone(here["invention"])
        self.assertTrue(here["own_blueprint"])
        self.assertEqual(inventions[0]["own_copies"], {"me": 2, "te": 4})
        # Inventing more is still compared, with their own skills.
        self.assertAlmostEqual(
            inventions[0]["decryptors"][0]["chance"],
            0.3 * (1 + 6 / 30 + 3 / 40),
        )
        # Told to invent, the planner still says what they have.
        here, inventions = self._invention(
            with_inventions=True,
            items=[{"type_id": self.hull.id, "quantity": 2, "use_own": False}],
        )
        self.assertIsNotNone(here["invention"])
        self.assertEqual(inventions[0]["own_copies"], {"me": 2, "te": 4})


class StockPlanTestCase(OwnFixtures):
    def test_a_plan_buys_only_what_is_missing(self):
        before = self._plan(self._saved(settings={"buy_ore": False}))
        self._has(self.trit, 1_000)
        plan = self._plan(self._saved(settings={"buy_ore": False}))
        trit = {
            name: next(
                row["quantity"]
                for row in shown["current"]["lines"]
                if row["name"] == "Tritanium"
            )
            for name, shown in (("before", before), ("after", plan))
        }
        self.assertEqual(trit["before"] - trit["after"], 1_000)
        self.assertEqual(
            plan["current"]["stock"],
            [{"type_id": 34, "name": "Tritanium", "quantity": 1_000}],
        )

    def test_your_own_ore_is_in_the_refine_step(self):
        ore = self._here()["ore"]["Compressed Veldspar"]
        veldspar = type(self.trit).objects.get(name="Compressed Veldspar")
        self._has(veldspar, 100)
        _, plan = self._at("refine")
        self.assertEqual(plan["current"]["ore"][0]["quantity"], ore)
        self.assertEqual(plan["current"]["short"], [])

    def test_with_everything_in_stock_nothing_is_shipped(self):
        for part in (self.trit, self.engine, self.sensor):
            self._has(part, BIG)
        plan = self._plan(self._saved())
        self.assertEqual(self._kinds(plan), ["buy", "build", "sell"])
        self.assertEqual(plan["current"]["lines"], [])
        self.assertEqual(
            [row["name"] for row in plan["current"]["stock"]],
            ["Engine", "Sensor", "Tritanium"],
        )

    def test_two_items_share_the_stock_in_a_plan(self):
        frigate = self._second_hull()
        self._has(self.trit, 1_000)
        plan = self._plan(
            self._saved(
                items=[
                    {"type_id": self.hull.id, "quantity": 2},
                    {"type_id": frigate.id, "quantity": 2},
                ],
                settings={"buy_ore": False},
            )
        )
        [had] = plan["current"]["stock"]
        self.assertEqual(had["quantity"], 1_000)

    def test_stock_leaves_the_plan_of_the_jobs_as_it_was(self):
        with stored_data():
            facility = get_facility("amamake")
            choice = ItemChoice(self.hull.id, 2)
            plain = plan_item(choice, BuildOptions(), facility)
            stocked = plan_item(
                choice,
                BuildOptions(
                    stock=(("amamake", ((34, "Tritanium", 1_000),)),)
                ),
                facility,
            )
        self.assertEqual(
            [(job.product_name, job.runs) for job in plain.plan.jobs],
            [(job.product_name, job.runs) for job in stocked.plan.jobs],
        )


class PastedStockTestCase(OwnFixtures):
    def _paste(self, paste, user=None, status=200):
        return self._send(
            "stock",
            user or self.pilot,
            status,
            method="put",
            body={"paste": paste},
        )

    def _shown(self, user=None):
        return self._send("stock", user or self.pilot, method="get", body={})

    def test_a_pasted_list_counts_instead_of_the_assets(self):
        self._has(self.trit, 1_000)
        saved = self._paste("Tritanium\t2,000\nNo Such Thing\t5\n")
        self.assertEqual(
            saved["lines"],
            [{"type_id": 34, "name": "Tritanium", "quantity": 2_000}],
        )
        self.assertEqual(saved["left_out"], ["No Such Thing"])
        self.assertEqual(self._here(buy_ore=False)["stock_isk"], 10_000)
        self.assertEqual(self._shown()["lines"], saved["lines"])
        # An empty one goes back to the assets.
        self._paste(" \n")
        self.assertEqual(self._here(buy_ore=False)["stock_isk"], 5_000)

    def test_a_list_nobody_can_read_changes_nothing(self):
        self._paste("Tritanium 2000")
        self.assertEqual(self._paste("Nonsense 5")["lines"], [])
        self.assertEqual(PastedStock.objects.get().lines[0]["quantity"], 2_000)

    def test_a_long_list_is_read_at_once(self):
        def queries(names):
            with CaptureQueriesContext(connection) as seen:
                saved = self._paste(
                    "".join(f"No Such Thing {n}x\t5\n" for n in range(names))
                    + "tritanium\t5\n"
                )
            self.assertEqual(len(saved["left_out"]), names)
            self.assertEqual(saved["lines"][0]["name"], "Tritanium")
            return len(seen)

        queries(1)
        self.assertEqual(queries(2), queries(500))
        self._paste("Tritanium 1\n" * 1_001, status=400)

    def test_only_the_pilot_sees_it(self):
        self._paste("Tritanium 2000")
        self.assertEqual(self._shown(self.member)["lines"], [])
        response = self.client.get("/api/industry/planner/stock")
        self.assertEqual(response.status_code, 401)


class StoreStockTestCase(OwnFixtures):
    def _asset(self, item_id, eve_type, quantity=1, at=None, **fields):
        return {
            "item_id": item_id,
            "type_id": getattr(eve_type, "id", eve_type),
            "quantity": quantity,
            "location_id": at or self.market.location_id,
            "location_flag": "Hangar",
            "location_type": "item",
            "is_singleton": False,
            **fields,
        }

    def _stored(self):
        return {
            (row.location_id, row.type_id): row.quantity
            for row in CharacterStock.objects.all()
        }

    def test_loose_materials_where_we_build(self):
        box = self._asset(1, 17366, is_singleton=True)
        ship = self._asset(2, self.hull, is_singleton=True)
        here = self.market.location_id
        store_character_stock(
            self.builder,
            [
                box,
                ship,
                self._asset(3, self.trit, 100),
                self._asset(4, self.trit, 50),
                self._asset(5, self.trit, 7, at=1, location_flag="Unlocked"),
                self._asset(6, self.engine, 3),
                # In a ship, in asset safety, somewhere we don't build.
                self._asset(7, self.trit, 1000, at=2, location_flag="Cargo"),
                self._asset(8, self.trit, 1000, location_flag="AssetSafety"),
                self._asset(9, self.trit, 1000, at=self.jita.location_id),
                # Nothing is built from it.
                self._asset(10, self.hull, 1),
            ],
        )
        self.assertEqual(
            self._stored(),
            {(here, self.trit.id): 157, (here, self.engine.id): 3},
        )

    def test_what_an_open_fitting_order_needs_is_kept_too(self):
        # Nothing is built from the hull, but someone is buying it.
        order = FittingBuyOrder.objects.create(
            owner=self.builder.user, stock_paste=""
        )
        item = FittingBuyOrderItem.objects.create(
            order=order, eve_type=self.hull, needed_qty=5, buy_qty=5
        )
        assets = [self._asset(1, self.hull, 2)]
        store_character_stock(self.builder, assets)
        here = self.market.location_id
        self.assertEqual({(here, self.hull.id): 2}, self._stored())

        for change in (
            lambda: FittingBuyOrderItem.objects.filter(pk=item.pk).update(
                buy_qty=0
            ),
            lambda: FittingBuyOrder.objects.filter(pk=order.pk).update(
                status="pending_fitting"
            ),
        ):
            FittingBuyOrder.objects.update(status="draft")
            FittingBuyOrderItem.objects.update(buy_qty=5)
            change()
            store_character_stock(self.builder, assets)
            self.assertEqual({}, self._stored())

    def test_a_box_in_a_ship_does_not_count(self):
        store_character_stock(
            self.builder,
            [
                self._asset(1, self.hull, is_singleton=True),
                self._asset(
                    2, 17366, at=1, location_flag="Cargo", is_singleton=True
                ),
                self._asset(3, self.trit, 5, at=2, location_flag="Unlocked"),
            ],
        )
        self.assertEqual(self._stored(), {})

    def test_reading_the_assets_again_replaces_it(self):
        store_character_stock(self.builder, [self._asset(1, self.trit, 100)])
        store_character_stock(self.builder, [self._asset(1, self.trit, 40)])
        self.assertEqual(list(self._stored().values()), [40])
        with CaptureQueriesContext(connection) as queries:
            store_character_stock(
                self.builder, [self._asset(1, self.trit, 40)]
            )
        writes = [
            row["sql"]
            for row in queries
            if row["sql"].startswith(("INSERT", "DELETE"))
        ]
        self.assertEqual(writes, [])
        store_character_stock(self.builder, [])
        self.assertEqual(self._stored(), {})

    def test_the_asset_sync_stores_it(self):
        with patch(
            "eveonline.helpers.characters.update.EsiClient"
        ) as client, patch(
            "eveonline.helpers.characters.update.create_character_assets",
            return_value=(0, 0, 0),
        ):
            response = client.return_value.get_character_assets.return_value
            response.success.return_value = True
            response.results.return_value = [self._asset(1, self.trit, 100)]
            update_character_assets(self.builder.character_id)
        self.assertEqual(list(self._stored().values()), [100])
        self.assertEqual(
            own_stock(self.pilot),
            (("amamake", ((34, "Tritanium", 100),)),),
        )
        self.assertFalse(EveCharacterAsset.objects.exists())
