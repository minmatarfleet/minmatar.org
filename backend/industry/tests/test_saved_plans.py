"""Saved build plans and their stages (#3783)."""

from datetime import timedelta
from unittest.mock import patch

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from eveonline.models import (
    EveCharacterIndustryJob,
    EveCharacterSkill,
    EveCorporation,
    EveCorporationIndustryJob,
)
from industry.helpers import job_slots
from industry.helpers.build_options import BuildOptions, ItemChoice
from industry.helpers.build_profit import plan_item
from industry.helpers.job_slots import Worker, share_jobs, stage_seconds
from industry.helpers.reported_facilities import get_facility
from industry.helpers.saved_plans import MAX_PLANS, _same_place
from industry.helpers.stored_data import stored_data
from industry.models import InventionOutcome, SavedBuildPlan
from industry.tasks import follow_build_plans_task
from industry.tests.test_build_refiners import RefinerFixtures
from market.models import EveMarketItemLocationPrice
from notifications.models import NotificationDelivery

TOLD = "industry.plan.ready"


class PlanFixtures(RefinerFixtures):
    def _save(self, user=None, status=201, **fields):
        return self._send("saved-plans", user or self.pilot, status, **fields)

    def _saved(self, user=None, **fields) -> int:
        return self._save(user, **fields)["id"]

    def _plan(self, plan_id, user=None, stage=None, status=200):
        query = "" if stage is None else f"?stage={stage}"
        return self._send(
            f"saved-plans/{plan_id}{query}",
            user or self.pilot,
            status,
            method="get",
            body={},
        )

    def _patch(self, plan_id, user=None, status=200, **body):
        return self._send(
            f"saved-plans/{plan_id}",
            user or self.pilot,
            status,
            method="patch",
            body=body,
        )

    def _kinds(self, plan):
        return [stage["kind"] for stage in plan["stages"]]

    def _at(self, kind, **fields):
        """A plan at its first stage of a kind."""
        plan_id = self._saved(**fields)
        stage = self._kinds(self._plan(plan_id)).index(kind)
        return plan_id, self._patch(plan_id, stage=stage)

    def _builder(self, name, number, production=4, user=None):
        character = self._character(
            user or self.pilot, name, number, levels=(3, 1, 0, 0)
        )
        for skill_id, level in (
            (job_slots.INDUSTRY, 5),
            (job_slots.MASS_PRODUCTION, production),
        ):
            EveCharacterSkill.objects.create(
                character=character,
                skill_id=skill_id,
                skill_level=level,
                skill_points=1,
            )
        return character

    def _esi_job(self, character, product, number=1, **fields):
        now = timezone.now()
        values = {
            "job_id": number,
            "character": character,
            "installer_id": character.character_id,
            "activity_id": 1,
            "blueprint_id": 1,
            "blueprint_type_id": product.id + 1000,
            "blueprint_location_id": 1,
            "facility_id": 1,
            "location_id": 1,
            "output_location_id": 1,
            "status": "active",
            "start_date": now,
            "end_date": now + timedelta(hours=5),
            "duration": 5 * 3600,
            "runs": 1000,
            **fields,
        }
        if "corporation" in fields:
            del values["character"]
            return EveCorporationIndustryJob.objects.create(**values)
        return EveCharacterIndustryJob.objects.create(**values)


class StagesTestCase(PlanFixtures):
    def test_the_stages_say_what_to_do_in_order(self):
        plan_id = self._saved()
        plan = self._plan(plan_id)
        self.assertEqual(
            self._kinds(plan),
            ["buy", "ship", "refine", "build", "build", "build", "sell"],
        )
        self.assertEqual(plan["stage"], 0)
        # Brackets first: the engine is made of them, and the hull of engines.
        jobs = [
            [job["name"] for job in share["jobs"]]
            for number in (3, 4, 5)
            for share in self._plan(plan_id, stage=number)["current"]["shares"]
        ]
        self.assertEqual(jobs, [["Bracket"], ["Engine"], ["Probe Hull"]])

    def test_buying_covers_every_material_and_shipping_all_of_it(self):
        plan_id = self._saved()
        bought = {
            line["name"]: line["quantity"]
            for line in self._plan(plan_id)["current"]["lines"]
        }
        self.assertEqual(set(bought), {"Compressed Veldspar", "Sensor"})
        # Two hulls of ten sensors, less the blueprint's 10%.
        self.assertEqual(bought["Sensor"], 18)
        ship = self._plan(plan_id, stage=1)["current"]
        self.assertEqual(ship["destination"], "Amamake")
        self.assertEqual(
            ship["collateral_isk"],
            bought["Compressed Veldspar"] * 15 + 18 * 1_000,
        )
        self.assertGreater(ship["reward_isk"], 0)
        self.assertGreater(ship["volume_m3"], 0)

    def test_the_header_matches_the_page_it_was_saved_from(self):
        here = self._best(self.pilot)
        plan = self._plan(self._saved())
        for name in ("profit_isk", "cost_isk", "system_name"):
            self.assertEqual(plan[name], here[name])

    def test_hauling_it_yourself_has_no_shipping(self):
        plan = self._plan(self._saved(settings={"freight": False}))
        self.assertNotIn("ship", self._kinds(plan))

    def test_selling_in_jita_ships_it_back(self):
        plan_id = self._saved(settings={"sell_in": "jita"})
        plan = self._plan(plan_id)
        self.assertEqual(self._kinds(plan)[-2:], ["return", "sell"])
        back = self._plan(plan_id, stage=len(plan["stages"]) - 2)["current"]
        self.assertEqual(back["destination"], "Jita")
        self.assertEqual(back["volume_m3"], 100)

    def test_minerals_without_ore_need_no_refining(self):
        plan = self._plan(self._saved(settings={"buy_ore": False}))
        self.assertNotIn("refine", self._kinds(plan))
        self.assertIn(
            "Tritanium", [line["name"] for line in plan["current"]["lines"]]
        )

    def test_two_items_share_the_list_and_the_rounds(self):
        frigate = self._second_hull()
        plan_id = self._saved(
            items=[
                {"type_id": self.hull.id, "quantity": 2},
                {"type_id": frigate.id, "quantity": 3},
            ]
        )
        plan = self._plan(plan_id)
        self.assertEqual(
            [item["name"] for item in plan["items"]],
            ["Probe Hull", "Probe Frigate"],
        )
        self.assertEqual(self._kinds(plan).count("build"), 3)
        names = [line["name"] for line in plan["current"]["lines"]]
        self.assertEqual(len(names), len(set(names)))
        selling = self._plan(plan_id, stage=len(plan["stages"]) - 1)
        self.assertEqual(
            [
                (row["name"], row["quantity"], row["after_fees_isk"])
                for row in selling["current"]["selling"]
            ],
            [
                ("Probe Hull", 2, 19_000_000),
                ("Probe Frigate", 3, 17_100_000),
            ],
        )

    def test_reactions_come_before_builds(self):
        fiber = self._type(900400, "Fiber", "Composite", price=1_000_000)
        base = self._type(900401, "Base", "Composite", price=500_000)
        self._recipe(base, [(self.trit, 10)], activity_id=11, makes=10)
        self._recipe(fiber, [(base, 10)], activity_id=11, makes=10)
        ship = self._type(900402, "Probe Cruiser", "Battleship", volume=50)
        self._recipe(ship, [(fiber, 25)])
        self._list_for_sale(ship, 50_000_000, order_id=78)
        plan_id = self._saved(items=[{"type_id": ship.id, "quantity": 1}])
        plan = self._plan(plan_id)
        self.assertEqual(
            [kind for kind in self._kinds(plan) if kind in ("react", "build")],
            ["react", "react", "build"],
        )
        first = self._kinds(plan).index("react")
        [share] = self._plan(plan_id, stage=first)["current"]["shares"]
        self.assertEqual(share["jobs"][0]["name"], "Base")

    def test_a_longest_job_makes_more_jobs_of_the_same_runs(self):
        plan_id = self._saved(settings={"max_job_hours": 1})
        number = self._kinds(self._plan(plan_id)).index("build")
        stage = self._plan(plan_id, stage=number)["current"]
        facility = get_facility("amamake")
        with stored_data():
            planned = plan_item(
                ItemChoice(self.hull.id, 2),
                BuildOptions(max_job_hours=1),
                facility,
            ).plan
        bracket = next(
            job
            for job in planned.jobs
            if job.product_type_id == self.bracket.id
        )
        made = sum(
            job["jobs"] * job["runs"]
            for share in stage["shares"]
            for job in share["jobs"]
        )
        self.assertGreater(bracket.job_count, 1)
        self.assertEqual(made, bracket.runs)
        self.assertEqual(
            self._plan(plan_id)["stages"][number]["count"], bracket.job_count
        )

    def test_nothing_makes_it(self):
        self._save(status=404, items=[{"type_id": self.trit.id}])


class InventingTestCase(PlanFixtures):
    def test_copying_and_inventing(self):
        science = patch(
            "industry.helpers.invention_planner.fetch_system_science_indices",
            return_value=(0.05, 0.05),
        )
        science.start()
        self.addCleanup(science.stop)
        datacore = self._type(900501, "Datacore", "Mineral", price=100)
        InventionOutcome.objects.create(
            source_type_id=900502,
            source_name="Old Hull Blueprint",
            source_kind=InventionOutcome.SOURCE_T1_BLUEPRINT,
            blueprint_type_id=self.hull.id + 1000,
            product_type_id=self.hull.id,
            probability=0.5,
            runs=1,
            time_seconds=3600,
            copy_time_seconds=600,
            materials=[[datacore.id, 2]],
        )
        plan_id = self._saved()
        plan = self._plan(plan_id)
        number = self._kinds(plan).index("invent")
        self.assertLess(number, self._kinds(plan).index("build"))
        stage = self._plan(plan_id, stage=number)["current"]
        [share] = stage["shares"]
        copying, inventing = share["jobs"]
        self.assertEqual(copying["name"], "Old Hull Blueprint")
        self.assertEqual(copying["runs"], inventing["jobs"])
        self.assertEqual(inventing["name"], "Probe Hull Blueprint")
        # Enough datacores for every attempt.
        lines = {
            line["name"]: line["quantity"] for line in plan["current"]["lines"]
        }
        self.assertEqual(lines["Datacore"], 2 * inventing["jobs"])
        self.assertEqual(plan["stages"][number]["count"], 2)


class OwnPlansTestCase(PlanFixtures):
    def test_only_the_pilot_sees_and_changes_a_plan(self):
        plan_id = self._saved()
        self._plan(plan_id, self.member, status=404)
        self._patch(plan_id, self.member, status=404, stage=1)
        self._send(f"saved-plans/{plan_id}", self.member, 404, method="delete")
        self._send(f"saved-plans/{plan_id}", self.member, 404, method="put")
        listed = self._send("saved-plans", self.member, method="get", body={})
        self.assertEqual(listed, [])
        self._send("saved-plans", None, 401)

    def test_the_list_shows_where_each_plan_is(self):
        first, second = self._saved(), self._saved()
        self._patch(first, stage=1)
        listed = self._send("saved-plans", self.pilot, method="get", body={})
        self.assertEqual(
            [(plan["id"], plan["stage"]) for plan in listed],
            [(second, 0), (first, 1)],
        )
        self.assertEqual(listed[0]["stages"][0], {"kind": "buy", "count": 2})

    def test_the_list_reads_every_plan_at_once(self):
        def queries():
            with CaptureQueriesContext(connection) as captured:
                self._send("saved-plans", self.pilot, method="get", body={})
            return len(captured)

        self._saved()
        one = queries()
        self._saved()
        self._saved()
        self.assertEqual(queries(), one)

    def test_finishing_and_deleting_take_it_off_the_list(self):
        done, gone = self._saved(), self._saved()
        self._patch(done, finished=True)
        self._send(f"saved-plans/{gone}", self.pilot, 204, method="delete")
        self.assertEqual(
            self._send("saved-plans", self.pilot, method="get", body={}), []
        )
        self._plan(done, status=404)
        self.assertEqual(SavedBuildPlan.objects.count(), 1)

    def test_a_pilot_can_have_so_many(self):
        plan = SavedBuildPlan.objects.get(pk=self._saved())
        for _ in range(MAX_PLANS - 1):
            plan.pk = None
            plan.save()
        detail = self._save(status=400)["detail"]
        self.assertIn(str(MAX_PLANS), detail)
        self._save(self.member)

    def test_prices_that_move_leave_the_list_as_it_was(self):
        plan_id = self._saved()
        before = self._plan(plan_id)["current"]["lines"]
        EveMarketItemLocationPrice.objects.filter(item=self.engine).update(
            sell_price=1
        )
        self.assertEqual(self._plan(plan_id)["current"]["lines"], before)


class MovingOnTestCase(PlanFixtures):
    def test_steps_forward_and_back(self):
        plan_id = self._saved()
        plan = self._patch(plan_id, stage=1)
        self.assertEqual(plan["current"]["kind"], "ship")
        # A second click asks for the same step.
        self.assertEqual(self._patch(plan_id, stage=1)["stage"], 1)
        self.assertEqual(self._patch(plan_id, stage=0)["stage"], 0)
        self._patch(plan_id, status=400, stage=99)
        self._plan(plan_id, status=404, stage=99)

    def test_looking_at_another_step_moves_nothing(self):
        plan_id = self._saved()
        self.assertEqual(self._plan(plan_id, stage=2)["stage"], 0)
        self.assertEqual(self._plan(plan_id)["stage"], 0)

    def test_a_changed_plan_stays_where_it_was(self):
        plan_id, plan = self._at("build")
        self._patch(plan_id, jobs_started=True)
        self._send(
            f"saved-plans/{plan_id}",
            self.pilot,
            method="put",
            items=[{"type_id": self.hull.id, "quantity": 4}],
        )
        after = self._plan(plan_id)
        self.assertEqual(after["items"][0]["quantity"], 4)
        self.assertEqual(after["stage"], plan["stage"])
        # Twice the jobs' runs, so they have to be started again.
        self.assertIsNone(after["ready_at"])

        # Without ore there is no refining: on to what comes after it.
        self._patch(plan_id, stage=self._kinds(after).index("refine"))
        self._send(
            f"saved-plans/{plan_id}",
            self.pilot,
            method="put",
            settings={"buy_ore": False},
        )
        self.assertEqual(self._plan(plan_id)["current"]["kind"], "build")

    def test_a_changed_plan_never_skips_a_round(self):
        def rounds(*blueprints):
            return [{"kind": "buy"}] + [
                {"kind": "build", "jobs": [{"blueprint_type_id": blueprint}]}
                for blueprint in blueprints
            ]

        bracket, engine, hull = 1, 2, 3
        everything = rounds(bracket, engine, hull)
        for stage, new, wanted in (
            # The brackets are bought now: the engines still have to be built.
            (2, rounds(engine, hull), 1),
            (2, rounds(bracket, hull), 2),
            (3, rounds(engine, hull), 2),
            (3, everything, 3),
            (1, rounds(hull), 1),
            # Everything left was built already.
            (3, rounds(bracket), 1),
        ):
            with self.subTest(stage=stage, new=new):
                self.assertEqual(_same_place(everything, stage, new), wanted)

    def test_selling_shows_the_profit_at_todays_price(self):
        plan_id, plan = self._at("sell")
        self._list_for_sale(self.hull, 9_000_000, order_id=79)
        after = self._plan(plan_id)
        self.assertEqual(
            after["current"]["selling"][0]["unit_price_isk"], 9_000_000
        )
        self.assertEqual(
            plan["profit_isk"] - after["profit_isk"], 2 * 1_000_000 * 95 // 100
        )

    def test_the_choice_opens_the_plan_in_the_planner_again(self):
        plan = self._plan(self._saved(buy=[self.engine.id]))
        self.assertEqual(plan["choice"]["buy"], [self.engine.id])
        self.assertEqual(plan["choice"]["location"], "amamake")
        self.assertEqual(
            plan["choice"]["items"][0],
            {
                "type_id": self.hull.id,
                "quantity": 2,
                "decryptor": "auto",
                "me": None,
                "te": None,
                "use_own": True,
            },
        )


class RefineStageTestCase(PlanFixtures):
    def test_a_helper_sends_back_the_minerals_the_jobs_need(self):
        self._character(self.member, "Mirsa", 201, helps=True)
        _, plan = self._at("refine", refiner=201)
        stage = plan["current"]
        self.assertTrue(stage["is_helper"])
        self.assertEqual(stage["refiner"]["character_name"], "Mirsa")
        [trit] = stage["minerals"]
        self.assertEqual(trit["name"], "Tritanium")
        # 2 hulls, and what the engines and brackets take.
        self.assertGreater(trit["quantity"], 20_000)
        self.assertEqual(stage["short"], [])

    def test_a_worse_refiner_says_what_is_missing(self):
        self._character(self.pilot, "Arda", 101)
        self._character(self.pilot, "Sif", 102, levels=(0, 0, 0, 0))
        plan_id, plan = self._at("refine")
        ore = plan["current"]["ore"]
        self.assertEqual(plan["current"]["refiner"]["character_id"], 101)
        self.assertFalse(plan["current"]["is_helper"])
        self.assertEqual(plan["current"]["short"], [])

        changed = self._patch(plan_id, refiner=102)["current"]
        self.assertEqual(changed["refiner"]["character_id"], 102)
        self.assertEqual(changed["ore"], ore)
        self.assertEqual(changed["short"][0]["name"], "Tritanium")
        self.assertGreater(changed["short"][0]["quantity"], 0)

    def test_someone_who_does_not_help_cannot_be_picked(self):
        self._character(self.member, "Mirsa", 201)
        plan_id, _ = self._at("refine")
        self._patch(plan_id, status=400, refiner=201)


class JobsTestCase(PlanFixtures):
    def _tell(self):
        told = follow_build_plans_task()
        return (
            told,
            NotificationDelivery.objects.filter(
                notification_type=TOLD
            ).count(),
        )

    def test_jobs_fill_the_character_with_the_most_slots_first(self):
        jobs = [
            {"activity_id": 11, "jobs": 5, "seconds": 100, "runs": 1},
            {"activity_id": 11, "jobs": 9, "seconds": 300, "runs": 3},
        ]
        arda, sif = Worker(1, "Arda", 10), Worker(2, "Sif", 3)
        shares = share_jobs(jobs, [arda, sif])
        self.assertEqual(
            [(share.worker.name, share.job_count) for share in shares],
            # One more than there are slots goes round again.
            [("Arda", 11), ("Sif", 3)],
        )
        jobs[1]["jobs"] = 6
        shares = share_jobs(jobs, [arda, sif])
        self.assertEqual(
            [(share.worker.name, share.job_count) for share in shares],
            [("Arda", 10), ("Sif", 1)],
        )
        self.assertEqual({share.seconds for share in shares}, {300})

    def test_a_job_starts_only_when_a_slot_is_free(self):
        def seconds(able, *rows):
            jobs = [
                {"activity_id": 1, "jobs": count, "seconds": long, "runs": 1}
                for count, long in rows
            ]
            return stage_seconds(jobs, able)

        arda = Worker(1, "Arda", 10)
        self.assertEqual(seconds([arda], (10, 100)), 100)
        self.assertEqual(seconds([arda], (11, 100)), 200)
        self.assertEqual(seconds([arda], (31, 100)), 400)
        # The longest first; short ones queue in the slot that is left.
        self.assertEqual(seconds([arda], (2, 100), (9, 300)), 300)
        self.assertEqual(seconds([arda], (5, 100), (9, 300)), 400)
        self.assertEqual(seconds([Worker(1, "Arda", 1)], (2, 5), (3, 7)), 31)

    def test_only_characters_that_can_build_get_jobs(self):
        self._builder("Arda", 101)
        self._character(self.pilot, "Sif", 102)
        _, plan = self._at("build")
        [share] = plan["current"]["shares"]
        self.assertEqual(share["character_name"], "Arda")

    def test_a_pilot_who_starts_the_jobs_sees_when_they_are_ready(self):
        plan_id, plan = self._at("build")
        self.assertIsNone(plan["ready_at"])
        self.assertIsNone(plan["current"]["running"])
        left = plan["seconds_left"]
        self.assertGreater(left, 0)
        started = self._patch(plan_id, jobs_started=True)
        self.assertIsNotNone(started["ready_at"])
        [run] = started["current"]["running"]["runs"]
        self.assertEqual(run["character_name"], "")
        self.assertFalse(started["current"]["running"]["seen"])
        self.assertAlmostEqual(started["seconds_left"], left, delta=5)
        [listed] = self._send("saved-plans", self.pilot, method="get", body={})
        self.assertIsNotNone(listed["ready_at"])
        # Not started after all.
        self.assertIsNone(self._patch(plan_id, jobs_started=False)["ready_at"])
        self._patch(plan_id, stage=0)
        self._patch(plan_id, status=400, jobs_started=True)

    def test_jobs_esi_shows_count_once_all_of_them_run(self):
        arda = self._builder("Arda", 101)
        plan_id, plan = self._at("build")
        [share] = plan["current"]["shares"]
        runs = share["jobs"][0]["runs"]
        job = self._esi_job(arda, self.bracket, runs=runs - 1)
        self.assertIsNone(self._plan(plan_id)["ready_at"])
        job.runs = runs
        job.save()
        running = self._plan(plan_id)["current"]["running"]
        self.assertTrue(running["seen"])
        self.assertEqual(running["runs"][0]["character_name"], "Arda")
        self.assertEqual(running["runs"][0]["jobs"], 1)

        # The list reads what the task noted.
        self.assertEqual(self._tell(), (0, 0))
        [listed] = self._send("saved-plans", self.pilot, method="get", body={})
        self.assertIsNotNone(listed["ready_at"])

    def test_corporation_jobs_count_and_old_or_other_jobs_do_not(self):
        arda = self._builder("Arda", 101)
        plan_id, _ = self._at("build")
        past = timezone.now() - timedelta(days=3)
        self._esi_job(arda, self.bracket, 1, start_date=past)
        self._esi_job(arda, self.bracket, 2, status="cancelled")
        self._esi_job(arda, self.bracket, 3, activity_id=5)
        self._esi_job(
            self._builder("Mirsa", 201, user=self.member), self.bracket, 4
        )
        self.assertIsNone(self._plan(plan_id)["ready_at"])
        corporation = EveCorporation.objects.create(
            corporation_id=98000001, name="Probe Works"
        )
        self._esi_job(arda, self.bracket, 5, corporation=corporation)
        self.assertIsNotNone(self._plan(plan_id)["ready_at"])

    def test_tells_the_pilot_once_when_the_jobs_are_ready(self):
        plan_id, plan = self._at("build")
        self._patch(plan_id, jobs_started=True)
        self.assertEqual(self._tell(), (0, 0))
        later = timezone.now() + timedelta(days=30)
        with patch("django.utils.timezone.now", return_value=later):
            self.assertEqual(self._tell(), (1, 1))
            self.assertEqual(self._tell(), (0, 1))
        delivery = NotificationDelivery.objects.get(notification_type=TOLD)
        self.assertEqual(delivery.user, self.pilot)
        # The next jobs are news again.
        self._patch(plan_id, stage=plan["stage"] + 1)
        self.assertFalse(SavedBuildPlan.objects.get().pinged)

    def test_jobs_count_for_one_plan_the_one_that_waits_longest(self):
        arda = self._builder("Arda", 101)
        first, _ = self._at("build")
        second, _ = self._at("build")
        ended = timezone.now() - timedelta(minutes=1)
        self._esi_job(arda, self.bracket, end_date=ended)
        self.assertEqual(self._tell(), (1, 1))
        self.assertIsNotNone(self._plan(first)["ready_at"])
        self.assertIsNone(self._plan(second)["ready_at"])
        # Also once the first plan moved on.
        self._patch(first, stage=0)
        self.assertEqual(self._tell(), (0, 1))
        self.assertIsNone(self._plan(second)["ready_at"])
        # Jobs of its own count.
        self._esi_job(arda, self.bracket, 2, end_date=ended)
        self.assertEqual(self._tell(), (1, 2))

    def test_a_page_opened_before_the_task_ran_counts_its_jobs(self):
        arda = self._builder("Arda", 101)
        first, plan = self._at("build")
        second, _ = self._at("build")
        self._esi_job(arda, self.bracket)
        self._patch(first, stage=plan["stage"] + 1)
        self.assertIsNone(self._plan(second)["ready_at"])

    def test_later_jobs_of_the_same_blueprint_are_for_something_else(self):
        arda = self._builder("Arda", 101)
        plan_id, _ = self._at("build")
        first = self._esi_job(arda, self.bracket)
        self._esi_job(
            arda,
            self.bracket,
            2,
            start_date=first.start_date + timedelta(hours=1),
            end_date=first.end_date + timedelta(days=9),
        )
        [run] = self._plan(plan_id)["current"]["running"]["runs"]
        self.assertEqual(run["jobs"], 1)

    def test_the_same_jobs_are_no_news_after_a_step_forward_and_back(self):
        arda = self._builder("Arda", 101)
        plan_id, plan = self._at("build")
        ended = timezone.now() - timedelta(minutes=1)
        self._esi_job(arda, self.bracket, end_date=ended)
        self.assertEqual(self._tell(), (1, 1))
        self._patch(plan_id, stage=plan["stage"] + 1)
        self._patch(plan_id, stage=plan["stage"])
        self._tell()
        self.assertEqual(self._tell()[1], 1)

    def test_no_message_about_jobs_that_were_collected(self):
        arda = self._builder("Arda", 101)
        self._at("build")
        ended = timezone.now() - timedelta(minutes=1)
        self._esi_job(arda, self.bracket, end_date=ended, status="delivered")
        self.assertEqual(self._tell(), (0, 0))
        self.assertTrue(SavedBuildPlan.objects.get().pinged)

    def test_one_plan_that_fails_leaves_the_others_followed(self):
        broken, _ = self._at("build")
        plan_id, _ = self._at("build")
        for each in (broken, plan_id):
            self._patch(each, jobs_started=True)
        SavedBuildPlan.objects.filter(pk=broken).update(work={})
        later = timezone.now() + timedelta(days=30)
        with patch("django.utils.timezone.now", return_value=later):
            with self.assertLogs("industry.helpers.saved_plans", "ERROR"):
                self.assertEqual(self._tell(), (1, 1))

    def test_a_plan_left_for_months_is_not_followed(self):
        plan_id, _ = self._at("build")
        self._patch(plan_id, jobs_started=True)
        later = timezone.now() + timedelta(days=100)
        with patch("django.utils.timezone.now", return_value=later):
            self.assertEqual(self._tell(), (0, 0))

    def test_no_message_when_switched_off(self):
        plan_id, _ = self._at("build")
        self._patch(plan_id, jobs_started=True)
        self.assertFalse(
            self._patch(plan_id, ping_on_discord=False)["ping_on_discord"]
        )
        later = timezone.now() + timedelta(days=30)
        with patch("django.utils.timezone.now", return_value=later):
            self.assertEqual(self._tell(), (0, 0))
