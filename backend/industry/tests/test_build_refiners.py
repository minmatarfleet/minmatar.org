"""Who refines the ore of a build, and a batch size that wastes less
(#3783)."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import override_settings

from app.testing import make_community_member, make_token
from discord.models import DiscordUser
from eveonline.models import EveCharacter, EveCharacterSkill
from groups.helpers.feature_access import clear_feature_cache
from industry.helpers.build_options import Refiner
from industry.helpers.build_profit import _near_runs
from industry.helpers.refiners import own_refiners, skill_factor
from industry.helpers.reprocessing_skills import (
    SKILL_REPROCESSING,
    SKILL_REPROCESSING_EFFICIENCY,
    SKILL_SIMPLE_ORE_PROCESSING,
    SKILL_UBIQUITOUS_MOON_ORE_PROCESSING,
)
from industry.models import RefiningHelper
from industry.tests.test_build_batch import BatchFixtures
from industry.tests.test_build_profit import BASE
from notifications.models import NotificationDelivery, NotificationPreference

RX_804 = 27174


class RefinerFixtures(BatchFixtures):
    """The hull's Tritanium comes as ore, and two pilots."""

    def setUp(self):
        super().setUp()
        # Members read the features, which must not outlive the test.
        self.addCleanup(clear_feature_cache)
        self._type(62516, "Compressed Veldspar", "Mineral", price=15)
        self.pilot = self._pilot("Arda", 1)
        self.member = self._pilot("Mirsa", 2)

    def _pilot(self, name, number, member=True):
        user = User.objects.create_user(f"{name.lower()}-account")
        DiscordUser.objects.create(
            id=9000 + number, discord_tag=name, user=user
        )
        if member:
            make_community_member(user)
        return user

    def _character(
        self, user, name, number, levels=(5, 5, 5, 5), helps=False, **fields
    ):
        character = EveCharacter.objects.create(
            character_id=number, character_name=name, user=user, **fields
        )
        skills = (
            SKILL_REPROCESSING,
            SKILL_REPROCESSING_EFFICIENCY,
            SKILL_SIMPLE_ORE_PROCESSING,
            SKILL_UBIQUITOUS_MOON_ORE_PROCESSING,
        )
        for skill_id, level in zip(skills, levels or ()):
            EveCharacterSkill.objects.create(
                character=character,
                skill_id=skill_id,
                skill_level=level,
                skill_points=1,
            )
        if helps:
            RefiningHelper.objects.create(character=character, user=user)
        return character

    def _auth(self, user):
        return {"HTTP_AUTHORIZATION": f"Bearer {make_token(user)}"}

    def _send(
        self, path, user=None, status=200, method="post", body=None, **fields
    ):
        if body is None:
            body = {
                "items": [{"type_id": self.hull.id, "quantity": 2}],
                **fields,
            }
        response = getattr(self.client, method)(
            f"{BASE}/{path}",
            body,
            content_type="application/json",
            **(self._auth(user) if user else {}),
        )
        self.assertEqual(response.status_code, status, response.content)
        return response.json() if status != 204 else None

    def _best(self, user=None, **fields):
        return self._send("profit", user, **fields)["locations"][0]


class WhoRefinesTestCase(RefinerFixtures):
    def test_signed_out_counts_with_the_best_skills(self):
        data = self._send("profit", with_refiners=True)
        self.assertGreater(
            data["locations"][0]["ore"]["Compressed Veldspar"], 0
        )
        self.assertIsNone(data["refiner"])
        self.assertEqual(
            data["refiners"],
            {"characters": [], "helpers": [], "can_ask": False},
        )

    def test_low_skills_need_more_ore_and_earn_less(self):
        best = self._best()
        self._character(self.pilot, "Arda", 101, levels=(3, 1, 0, 0))
        data = self._send("profit", self.pilot)
        here = data["locations"][0]
        self.assertEqual(data["refiner"]["character_name"], "Arda")
        self.assertLess(here["refine_rate"], best["refine_rate"])
        self.assertGreater(
            here["ore"]["Compressed Veldspar"],
            best["ore"]["Compressed Veldspar"],
        )
        self.assertLess(here["profit_isk"], best["profit_isk"])

    def test_the_best_character_is_picked_until_the_pilot_picks_another(self):
        self._character(self.pilot, "Brenna", 102, levels=(3, 0, 0, 0))
        self._character(self.pilot, "Arda", 101, levels=(4, 4, 4, 4))
        data = self._send("profit", self.pilot, with_refiners=True)
        self.assertEqual(data["refiner"]["character_id"], 101)
        rows = data["refiners"]["characters"]
        self.assertEqual([row["character_id"] for row in rows], [101, 102])

        other = self._send("profit", self.pilot, refiner=102)
        self.assertEqual(other["refiner"]["character_id"], 102)
        # The profit its row promised.
        self.assertEqual(
            other["locations"][0]["profit_isk"], rows[1]["profit_isk"]
        )
        self.assertEqual(
            other["locations"][0]["refine_rate"], rows[1]["refine_rate"]
        )

    def test_only_an_implant_the_character_has_counts(self):
        plain = self._character(self.pilot, "Arda", 101)
        [row] = own_refiners(self.pilot)
        self.assertEqual(row.refiner, Refiner())
        plain.active_implants = [{"type_id": RX_804}]
        plain.save()
        [row] = own_refiners(self.pilot)
        self.assertEqual(row.implant, 0.04)
        self.assertGreater(skill_factor(row.refiner), skill_factor(Refiner()))

    def test_a_character_without_skills_is_left_out(self):
        self._character(self.pilot, "New", 103, levels=None)
        data = self._send("profit", self.pilot, with_refiners=True)
        self.assertEqual(data["refiners"]["characters"], [])
        self.assertIsNone(data["refiner"])

    def test_somebody_elses_character_is_not_used(self):
        self._character(self.member, "Secret", 104, levels=(1, 0, 0, 0))
        data = self._send("profit", self.pilot, refiner=104)
        self.assertIsNone(data["refiner"])

    def test_buying_minerals_needs_no_refiner(self):
        self._character(self.pilot, "Arda", 101)
        data = self._send(
            "profit",
            self.pilot,
            settings={"buy_ore": False},
            with_refiners=True,
        )
        self.assertIsNone(data["refiners"])
        self.assertIsNone(data["locations"][0]["refine_rate"])

    def test_several_items_are_refined_together(self):
        frigate = self._second_hull()
        self._character(self.pilot, "Arda", 101, levels=(3, 1, 0, 0))
        items = [
            {"type_id": self.hull.id, "quantity": 2},
            {"type_id": frigate.id, "quantity": 2},
        ]
        data = self._send(
            "profit", self.pilot, items=items, with_refiners=True
        )
        [row] = data["refiners"]["characters"]
        self.assertEqual(row["profit_isk"], data["locations"][0]["profit_isk"])


class HelpersTestCase(RefinerFixtures):
    def _helpers(self, user, **fields):
        data = self._send("profit", user, with_refiners=True, **fields)
        return [row["character_name"] for row in data["refiners"]["helpers"]]

    def test_members_see_who_offered_and_nobody_else(self):
        self._character(self.member, "Mirsa", 201, helps=True)
        self._character(self.member, "Private", 202)
        self.assertEqual(self._helpers(self.pilot), ["Mirsa"])
        # Not themselves, not a guest, not signed out.
        self.assertEqual(self._helpers(self.member), [])
        guest = self._pilot("Guest", 3, member=False)
        self.assertEqual(self._helpers(guest), [])
        self.assertEqual(self._helpers(None), [])
        self.assertIsNone(self._send("profit", guest, refiner=201)["refiner"])

    def test_a_helper_who_left_or_sold_the_character_is_gone(self):
        guest = self._pilot("Guest", 3, member=False)
        self._character(guest, "Left", 203, helps=True)
        sold = self._character(self.member, "Sold", 204, helps=True)
        sold.user = self._pilot("Buyer", 4)
        sold.save()
        self.assertEqual(self._helpers(self.pilot), [])

    def test_a_picked_helper_counts(self):
        self._character(self.pilot, "Arda", 101, levels=(3, 1, 0, 0))
        self._character(self.member, "Mirsa", 201, helps=True)
        data = self._send(
            "profit", self.pilot, refiner=201, with_refiners=True
        )
        self.assertFalse(data["refiner"]["is_own"])
        [helper] = data["refiners"]["helpers"]
        # What asking them says: the ore at their yield.
        self.assertEqual(helper["ore"], data["locations"][0]["ore"])
        alone = self._best(self.pilot)
        self.assertLess(
            helper["ore"]["Compressed Veldspar"],
            alone["ore"]["Compressed Veldspar"],
        )

    def test_a_helpers_implant_stays_private(self):
        self._character(
            self.member,
            "Mirsa",
            201,
            helps=True,
            active_implants=[{"type_id": RX_804}],
        )
        data = self._send(
            "profit", self.pilot, refiner=201, with_refiners=True
        )
        self.assertEqual(data["refiner"]["implant_bonus"], 0)
        self.assertNotIn("implant_bonus", data["refiners"]["helpers"][0])
        self.assertEqual(
            data["refiners"]["helpers"][0]["profit_isk"],
            data["locations"][0]["profit_isk"],
        )

    def test_the_ten_best_are_shown(self):
        for number in range(12):
            self._character(
                self.member,
                f"Helper {number:02}",
                300 + number,
                levels=(5, 5, 5, min(number, 5)),
                helps=True,
            )
        names = self._helpers(self.pilot)
        self.assertEqual(len(names), 10)
        self.assertNotIn("Helper 00", names)


class OfferTestCase(RefinerFixtures):
    def _offer(self, user, character_id, helps, status=200):
        return self._send(
            f"refiners/{character_id}",
            user,
            status,
            method="put",
            body={"helps_others": helps},
        )

    def test_a_pilot_switches_their_character_on_and_off(self):
        self._character(self.pilot, "Arda", 101)
        self._offer(self.pilot, 101, True)
        self._offer(self.pilot, 101, True)
        [row] = own_refiners(self.pilot)
        self.assertTrue(row.helps_others)
        self._offer(self.pilot, 101, False)
        self.assertFalse(RefiningHelper.objects.exists())

    def test_only_a_member_and_only_their_own(self):
        self._character(self.member, "Mirsa", 201)
        self._offer(self.pilot, 201, True, status=404)
        self._offer(None, 201, True, status=401)
        guest = self._pilot("Guest", 3, member=False)
        self._character(guest, "Left", 203, helps=True)
        self._offer(guest, 203, True, status=403)
        # Leaving the list always works.
        self._offer(guest, 203, False)
        self.assertFalse(RefiningHelper.objects.exists())


class AskTestCase(RefinerFixtures):
    def setUp(self):
        super().setUp()
        self._character(self.member, "Mirsa", 201, helps=True)

    def _ask(self, user, message="Ore for 2 hulls?", status=204, who=201):
        return self._send(
            f"refiners/{who}/ask", user, status, body={"message": message}
        )

    def test_the_helper_gets_the_words_and_who_to_answer(self):
        self._ask(self.pilot, "Refine [this](https://evil.example)?\n**Now**")
        delivery = NotificationDelivery.objects.get()
        self.assertEqual(delivery.user, self.member)
        self.assertEqual(delivery.channel, "discord")
        text = delivery.payload["discord_message"]
        self.assertIn("> Refine \\[this\\]\\(https://evil.example\\)?", text)
        self.assertIn("> \\*\\*Now\\*\\*", text)
        self.assertIn("<@9001>", text)

    def test_a_double_click_sends_once(self):
        self._ask(self.pilot)
        self._ask(self.pilot)
        self.assertEqual(NotificationDelivery.objects.count(), 1)
        self._ask(self.pilot, "And 3 more?")
        self.assertEqual(NotificationDelivery.objects.count(), 2)

    def test_a_helper_who_turned_the_messages_off(self):
        NotificationPreference.objects.create(
            user=self.member,
            notification_type="industry.refining.asked",
            channel="discord",
            enabled=False,
        )
        answer = self._ask(self.pilot, status=400)
        self.assertIn("Mirsa", answer["detail"])

    def test_who_cannot_ask_or_be_asked(self):
        self._ask(self.pilot, "  ", status=400)
        self._ask(self.pilot, "x" * 1001, status=422)
        self._ask(None, status=401)
        self._ask(self._pilot("Guest", 3, member=False), status=403)
        self._ask(self.member, status=404)
        RefiningHelper.objects.all().delete()
        self._ask(self.pilot, status=404)
        self.assertFalse(NotificationDelivery.objects.exists())

    def test_asking_is_limited(self):
        with override_settings(API_THROTTLE_DISABLED=False):
            for number in range(10):
                self._ask(self.pilot, f"Ask {number}")
            self._ask(self.pilot, "One too many", status=429)


class HelpWorthAskingTestCase(RefinerFixtures):
    def _help(self, user, **fields):
        return self._send("improvements", user, **fields)["help_isk"]

    def test_what_better_skills_add(self):
        self._character(self.pilot, "Arda", 101, levels=(0, 0, 0, 0))
        self.assertIsNone(self._help(self.pilot))
        self._character(self.member, "Mirsa", 201, helps=True)
        # A price at which the ore decides most of the profit.
        self.hull.evemarketitemorder_set.update(price=1_250_000)
        cache.clear()
        more = self._help(self.pilot)
        gained = (
            self._best(self.pilot, refiner=201)["profit_isk"]
            - self._best(self.pilot)["profit_isk"]
        )
        self.assertEqual(more, gained)
        self.assertGreater(more, 0)
        # Nobody better than the one already helping.
        self.assertIsNone(self._help(self.pilot, refiner=201))
        self.assertIsNone(self._help(None))

    def test_a_few_isk_are_not_worth_asking_for(self):
        self._character(self.pilot, "Arda", 101, levels=(5, 5, 5, 4))
        self._character(self.member, "Mirsa", 201, helps=True)
        self.assertIsNone(self._help(self.pilot))


class BatchSizeTestCase(RefinerFixtures):
    """A run of brackets makes 60, so most batches leave some over."""

    def setUp(self):
        super().setUp()
        self.gear = self._type(
            900320, "Gear", "Construction Components", price=200_000
        )
        self._recipe(self.gear, [(self.trit, 1_000_000)], makes=60)
        self.ship = self._type(900321, "Gear Ship", "Battleship", volume=50)
        self._recipe(self.ship, [(self.trit, 1_000), (self.gear, 12)])
        self._list_for_sale(self.ship, 5_000_000, order_id=88)

    def _sizes(self, quantity, sold=100, **fields):
        if sold:
            self._sold(self.ship, sold, 1_000_000)
        return self._send(
            "improvements",
            items=[{"type_id": self.ship.id, "quantity": quantity}],
            **fields,
        )

    def test_suggests_the_size_that_leaves_nothing_over(self):
        data = self._sizes(20)
        sizes = {row["quantity"]: row for row in data["sizes"]}
        self.assertEqual(list(sizes), sorted(sizes))
        self.assertIn(16, sizes)
        self.assertIn(32, sizes)
        best = sizes[data["suggested"]]
        self.assertGreater(data["suggested"], 20)
        self.assertLessEqual(data["suggested"], 25)
        self.assertLess(best["wasted_isk"], sizes[20]["wasted_isk"])
        self.assertGreater(best["each_isk"], sizes[20]["each_isk"])

    def test_a_size_earns_what_the_planner_says_for_it(self):
        data = self._sizes(20)
        row = next(
            row
            for row in data["sizes"]
            if row["quantity"] == data["suggested"]
        )
        place = self._best(
            items=[{"type_id": self.ship.id, "quantity": data["suggested"]}]
        )
        self.assertEqual(row["profit_isk"], place["profit_isk"])

    def test_never_more_than_a_month_of_sales(self):
        self.assertIsNone(self._sizes(20, sold=18)["suggested"])

    def test_nothing_sold_suggests_nothing(self):
        self.assertIsNone(self._sizes(20, sold=0)["suggested"])

    def test_one_or_two_have_no_size_in_reach(self):
        self.assertEqual(self._sizes(2)["sizes"], [])

    def test_several_items_have_no_one_size(self):
        self._sold(self.ship, 100, 1_000_000)
        items = [
            {"type_id": self.ship.id, "quantity": 20},
            {"type_id": self.hull.id, "quantity": 2},
        ]
        data = self._send("improvements", items=items)
        self.assertIsNone(data["suggested"])

    def test_a_quarter_more_counts_from_the_amount_asked_for(self):
        """A run makes 100, and the runs for 301 make 400: 500 would be two
        thirds more."""
        pack = self._type(900322, "Gear Pack", "Battleship", volume=1)
        self._recipe(pack, [(self.gear, 53)], makes=100)
        self._list_for_sale(pack, 200_000, order_id=89)
        self._sold(pack, 10_000, 200_000)

        def suggested(quantity):
            items = [{"type_id": pack.id, "quantity": quantity}]
            return self._send("improvements", items=items)["suggested"]

        self.assertEqual(suggested(400), 500)
        self.assertIsNone(suggested(301))

    def test_nothing_makes_it(self):
        self._send(
            "improvements", status=404, items=[{"type_id": self.trit.id}]
        )
        self._send(
            "improvements",
            status=400,
            items=[{"type_id": self.ship.id, "quantity": 0}],
        )

    def test_large_batches_try_a_few_sizes_only(self):
        self.assertEqual(len(_near_runs(10_000, 12_500)), 8)
        self.assertEqual(_near_runs(10_000, 12_500)[-1], 12_500)
        self.assertEqual(_near_runs(20, 23), [21, 22, 23])

    def test_a_second_look_costs_no_planning(self):
        first = self._sizes(20)
        with patch(
            "industry.helpers.build_profit.location_profit",
            side_effect=AssertionError,
        ):
            self.assertEqual(self._sizes(20, sold=0), first)
