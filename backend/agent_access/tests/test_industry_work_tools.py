"""Taking work on industry orders, and the pilot's own build plans, through
an assistant (#3850, step 5)."""

import uuid

from django.contrib.auth.models import User

from agent_access.tests.test_change_tools import ChangeCase
from discord.models import DiscordUser
from eveonline.models import EveCharacter, EveCharacterSkill
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from industry.helpers.build_work import JOB_STAGES
from industry.models import (
    IndustryOrderItemAssignment,
    IndustryOrderLpOffer,
    RefiningHelper,
    SavedBuildPlan,
)
from industry.models.build_stock import PastedStock
from industry.tests.test_build_batch import BatchFixtures
from industry.tests.test_order_supply import OrderNeedsCase
from onboarding.models import (
    OnboardingProgram,
    OnboardingProgramType,
    UserOnboardingAcknowledgment,
)

TOOL = "take_industry_work"
PLAN = "save_build_plan"


class OrderWorkTest(ChangeCase, OrderNeedsCase):
    """`self.order` is someone else's: 40 navy battleships."""

    def setUp(self):
        OrderNeedsCase.setUp(self)
        # Its own signed-in pilot, whose name hides `token()`.
        del self.token
        ChangeCase.setUp(self)
        # Members are community members once the features know the Alliance.
        SyncCommand().handle()
        clear_feature_cache()
        program, _ = OnboardingProgram.objects.get_or_create(
            program_type=OnboardingProgramType.ORDERS,
            defaults={"version": uuid.uuid4()},
        )
        self.read_it = UserOnboardingAcknowledgment.objects.create(
            user=self.pilot,
            program=program,
            acknowledged_version=program.version,
        )

    def work(self, action, **more):
        return {
            "action": action,
            "order_id": self.order.pk,
            "character": "First Pilot",
            **more,
        }

    def job(self, quantity, **more):
        return self.work(
            "take_job",
            item="Apocalypse Navy Issue",
            quantity=quantity,
            **more,
        )

    def test_a_job_is_taken_and_added_to(self):
        data = self.change(TOOL, **self.job(5))
        self.assertEqual(
            (data["before"], data["now"]), ("nothing taken", "5 taken")
        )
        data = self.change(TOOL, **self.job(3, has_blueprints=True))
        self.assertEqual(data["now"], "8 taken, with blueprints")
        row = IndustryOrderItemAssignment.objects.get()
        self.assertEqual((row.character, row.quantity), (self.main, 8))
        self.assertIsNone(row.delivered_at)

    def test_the_preview_says_a_job_cannot_be_handed_back(self):
        preview = self.preview(TOOL, **self.job(5))
        self.assertIn("can't hand a job back", preview["no_way_back"])
        self.assertEqual(preview["left_after"], 35)
        self.assertFalse(IndustryOrderItemAssignment.objects.exists())

    def test_more_than_is_left_is_refused(self):
        self.change(TOOL, **self.job(39))
        text = self.refused("a value that fits", TOOL, **self.job(2))
        self.assertIn("1 Apocalypse Navy Issue are left", text)

    def test_only_an_item_on_the_order(self):
        self.refused(
            "one clear target", TOOL, **{**self.job(1), "item": "Rifter"}
        )

    def test_someone_elses_character_takes_nothing(self):
        for character in ("Rurik", "930200"):
            _, result = self.result(
                TOOL, **{**self.job(1), "character": character}
            )
            self.assertTrue(result["isError"], result)
        self.assertFalse(IndustryOrderItemAssignment.objects.exists())

    def test_the_site_asks_to_read_the_onboarding_first(self):
        self.read_it.delete()
        for args in (
            self.job(1),
            self.work("supply", supplies="minerals", items="Tritanium"),
            self.work("offer_lp", lp="1000179", quantity=5),
        ):
            with self.subTest(args["action"]):
                self.refused("the site said no", TOOL, **args)

    def test_supplying_replaces_the_list_and_can_stop(self):
        args = self.work("supply", supplies="minerals", items="Tritanium")
        data = self.change(TOOL, **args)
        self.assertEqual(
            (data["before"], data["now"]), ("nothing", "Tritanium")
        )
        self.refused("nothing to change", TOOL, **args)
        stop = self.work("stop_supplying", supplies="minerals")
        self.assertEqual(self.change(TOOL, **stop)["now"], "nothing")
        self.refused("nothing to change", TOOL, **stop)

    def test_blueprints_and_planetary_goods_are_supplied_too(self):
        for kind, item in (
            ("blueprints", "Apocalypse Navy Issue"),
            ("planetary_goods", "Nanites"),
        ):
            with self.subTest(kind):
                args = self.work("supply", supplies=kind, items=item)
                self.assertEqual(self.change(TOOL, **args)["now"], item)

    def test_a_mineral_the_order_does_not_need(self):
        self.refused(
            "one clear target",
            TOOL,
            **self.work("supply", supplies="minerals", items="Pyerite"),
        )

    def test_lp_is_offered_changed_and_taken_back(self):
        offer = self.work("offer_lp", lp="1000179", quantity=50_000)
        self.assertEqual(
            self.change(TOOL, **offer)["now"], "50,000 LP offered"
        )
        self.change(TOOL, **{**offer, "quantity": 60_000})
        row = IndustryOrderLpOffer.objects.get()
        self.assertEqual((row.quantity, row.character), (60_000, self.main))
        back = self.work("take_back_lp", lp="1000179")
        self.assertEqual(self.change(TOOL, **back)["now"], "no LP offered")
        self.assertFalse(IndustryOrderLpOffer.objects.exists())

    def test_an_action_says_what_it_needs(self):
        for args in (
            self.work("take_job", item="Apocalypse Navy Issue"),
            self.work("take_job", quantity=1),
            self.work("supply", items="Tritanium"),
            self.work("supply", supplies="minerals"),
            self.work("offer_lp", lp="1000179"),
        ):
            with self.subTest(args):
                self.refused("a value that fits", TOOL, **args)


class BuildPlanTest(ChangeCase, BatchFixtures):
    def setUp(self):
        BatchFixtures.setUp(self)
        ChangeCase.setUp(self)
        # Members are community members once the features know the Alliance.
        SyncCommand().handle()
        clear_feature_cache()
        self.hulls = f"{self.hull.name} 2"

    def saved(self):
        self.change(PLAN, action="save_plan", paste=self.hulls)
        return SavedBuildPlan.objects.latest("pk")

    def on(self, plan, action, **more):
        return {"action": action, "plan_id": plan.pk, **more}

    def test_a_plan_is_saved_for_the_pilot(self):
        plan = self.saved()
        self.assertEqual(plan.user, self.pilot)
        listed = self.data(self.key, "get_product", section="my_plans")
        self.assertEqual([row["id"] for row in listed], [plan.pk])
        one = self.data(
            self.key, "get_product", section="my_plan", plan_id=plan.pk
        )
        self.assertEqual(one["items"][0]["quantity"], 2)

    def test_two_plans_of_the_same_items_are_two(self):
        self.saved()
        self.saved()
        self.assertEqual(SavedBuildPlan.objects.count(), 2)

    def test_a_paste_with_nothing_to_build(self):
        self.refused(
            "a value that fits", PLAN, action="save_plan", paste="Nonsense 4"
        )

    def test_a_new_list_keeps_what_was_chosen_for_an_item(self):
        frigate = self._second_hull()
        plan = self.saved()
        plan.items[0]["me"] = 7
        plan.save()
        data = self.change(
            PLAN,
            **self.on(
                plan,
                "change_items",
                paste=f"{self.hull.name} 3\n{frigate.name} 1",
            ),
        )
        self.assertIn(f"3 × {self.hull.name}", data["now"])
        plan.refresh_from_db()
        rows = {row["type_id"]: row for row in plan.items}
        self.assertEqual(rows[self.hull.id]["quantity"], 3)
        self.assertEqual(rows[self.hull.id]["me"], 7)
        self.assertEqual(rows[frigate.id]["quantity"], 1)

    def test_steps_jobs_and_the_message(self):
        plan = self.saved()
        data = self.change(PLAN, **self.on(plan, "go_to_step", step=2))
        self.assertTrue(data["now"].startswith("step 2, "), data)
        self.refused(
            "a value that fits", PLAN, **self.on(plan, "go_to_step", step=99)
        )
        before = plan.ping_on_discord
        self.change(
            PLAN,
            **self.on(
                plan, "message_when_ready", switch="off" if before else "on"
            ),
        )
        plan.refresh_from_db()
        self.assertEqual(plan.ping_on_discord, not before)
        self.assertIsNone(plan.finished_at)

    def test_a_refiner_is_the_pilots_own_or_offers_to(self):
        plan = self.saved()
        other = EveCharacter.objects.create(
            character_id=9002,
            character_name="Busy",
            user=self.member("busy"),
        )
        args = self.on(plan, "pick_refiner", refiner=other.character_id)
        self.refused("the site said no", PLAN, **args)
        plan.refresh_from_db()
        self.assertIsNone(plan.refiner)
        DiscordUser.objects.create(id=77, discord_tag="Busy", user=other.user)
        RefiningHelper.objects.create(character=other, user=other.user)
        for skill_id in (3385, 3389):
            EveCharacterSkill.objects.create(
                character=other,
                skill_id=skill_id,
                skill_level=5,
                skill_points=1,
            )
        self.assertEqual(self.change(PLAN, **args)["now"], "Busy")

    def test_jobs_are_marked_running_and_not(self):
        plan = self.saved()
        kinds = [
            stage["kind"]
            for stage in self.data(
                self.key, "get_product", section="my_plan", plan_id=plan.pk
            )["stages"]
        ]
        step = next(
            number
            for number, kind in enumerate(kinds, 1)
            if kind in JOB_STAGES
        )
        if step > 1:
            self.change(PLAN, **self.on(plan, "go_to_step", step=step))
        self.assertEqual(
            self.change(PLAN, **self.on(plan, "jobs_started"))["now"],
            "running",
        )
        self.assertEqual(
            self.change(PLAN, **self.on(plan, "jobs_not_started"))["now"],
            "not started",
        )

    def test_another_pilots_plan_is_not_there(self):
        plan = self.saved()
        other = self.member("other")
        SavedBuildPlan.objects.filter(pk=plan.pk).update(user=other)
        for args in (
            self.on(plan, "go_to_step", step=2),
            self.on(plan, "change_items", paste=self.hulls),
            self.on(plan, "jobs_started"),
        ):
            with self.subTest(args["action"]):
                self.refused("the site said no", PLAN, **args)
        self.error(self.key, "get_product", section="my_plan", plan_id=plan.pk)

    def test_the_stock_is_pasted_and_cleared(self):
        data = self.change(
            PLAN, action="paste_stock", paste=f"{self.trit.name}\t500"
        )
        self.assertIn("a pasted list of 1 items", data["now"])
        self.assertEqual(PastedStock.objects.get().user, self.pilot)
        stock = self.data(self.key, "get_product", section="my_stock")
        self.assertEqual(stock["lines"][0]["quantity"], 500)
        # Another amount is another list.
        self.change(PLAN, action="paste_stock", paste=f"{self.trit.name}\t501")
        data = self.change(PLAN, action="use_characters_stock")
        self.assertEqual(data["now"], "what your characters have")

    def test_refining_for_others_is_for_ones_own_character(self):
        args = {"action": "refine_for_others", "character": "First Pilot"}
        self.assertEqual(
            self.change(PLAN, **args, switch="on")["now"], "listed"
        )
        self.assertEqual(RefiningHelper.objects.get().character, self.main)
        self.assertEqual(
            self.change(PLAN, **args, switch="off")["now"], "not listed"
        )
        stranger = User.objects.create_user("stranger")
        self.main.user = stranger
        self.main.save()
        _, result = self.result(PLAN, **args, switch="on")
        self.assertTrue(result["isError"], result)
        self.assertFalse(RefiningHelper.objects.exists())

    def test_an_action_says_what_it_needs(self):
        plan = self.saved()
        for args in (
            {"action": "save_plan"},
            {"action": "jobs_started"},
            {"action": "paste_stock"},
            self.on(plan, "go_to_step"),
            self.on(plan, "pick_refiner"),
            self.on(plan, "message_when_ready"),
        ):
            with self.subTest(args["action"]):
                self.refused("a value that fits", PLAN, **args)
