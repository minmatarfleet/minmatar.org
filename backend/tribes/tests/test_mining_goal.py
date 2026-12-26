"""The Mining group's monthly goal: the proposal and who may set it."""

from datetime import date

from django.contrib.auth.models import User

from tribes.helpers.mining_goal import effective_goal, propose, set_goal
from tribes.helpers.structure import StructureError
from tribes.models import TribeConfigChange, TribeGroupGoal
from tribes.tests.test_mining_month import MiningMonthFixtures

JANUARY = date(2027, 1, 1)
TODAY = date(2026, 12, 25)


class ProposalTest(MiningMonthFixtures):
    def setUp(self):
        super().setUp()
        _, self.main, _ = self.pilot("Vex")

    def test_proposal_is_median_plus_five_percent_rounded(self):
        self.mined(self.main, 231_200_000, date(2026, 10, 3))
        self.mined(self.main, 214_500_000, date(2026, 11, 3))
        # 112.7M in 25 days of 31 is on track for 139.7M.
        self.mined(self.main, 112_700_000, date(2026, 12, 3))
        self.assertEqual(
            (
                225_000_000,
                "October 231M, November 215M, December on track for 140M. "
                "Middle month 215M, plus 5% = 225M.",
            ),
            propose(self.group, JANUARY, TODAY),
        )

    def test_current_month_goal_uses_three_full_months(self):
        for month, quantity in ((9, 100), (10, 200), (11, 300)):
            self.mined(self.main, quantity * 1_000_000, date(2026, month, 3))
        self.mined(self.main, 900_000_000, date(2026, 12, 3))
        m3, reasoning = propose(self.group, date(2026, 12, 1), TODAY)
        self.assertEqual(210_000_000, m3)
        self.assertNotIn("December", reasoning)

    def test_no_proposal_with_one_month_of_data(self):
        self.mined(self.main, 100_000_000, date(2026, 11, 3))
        self.mined(self.main, 100_000_000, date(2026, 12, 3))
        self.assertIsNone(propose(self.group, JANUARY, TODAY))

    def test_two_full_months_are_enough(self):
        self.mined(self.main, 100_000_000, date(2026, 10, 3))
        self.mined(self.main, 200_000_000, date(2026, 11, 3))
        m3, reasoning = propose(self.group, JANUARY, TODAY)
        self.assertEqual(160_000_000, m3)
        self.assertEqual(
            "October 100M, November 200M. Average 150M, plus 5% = 160M.",
            reasoning,
        )

    def test_proposal_across_new_year(self):
        for month, year in ((11, 2026), (12, 2026), (1, 2027)):
            self.mined(self.main, 100_000_000, date(year, month, 3))
        m3, reasoning = propose(
            self.group, date(2027, 2, 1), date(2027, 1, 31)
        )
        self.assertEqual(105_000_000, m3)
        self.assertTrue(reasoning.startswith("November 100M, December 100M"))


class SetGoalTest(MiningMonthFixtures):
    def setUp(self):
        super().setUp()
        self.chief, _, _ = self.pilot("Chief")
        self.group.tribe.chief = self.chief
        self.group.tribe.save()
        self.member, _, _ = self.pilot("Member")

    def test_unanswered_proposal_applies_on_the_first(self):
        goal = TribeGroupGoal.objects.create(
            tribe_group=self.group, month=JANUARY, proposed_m3=200_000_000
        )
        self.assertIsNone(effective_goal(goal, date(2026, 12, 31)))
        self.assertEqual(200_000_000, effective_goal(goal, JANUARY))
        goal.goal_m3 = 150_000_000
        self.assertEqual(150_000_000, effective_goal(goal, TODAY))

    def test_tribe_chief_sets_and_changes_the_goal(self):
        set_goal(self.chief, self.group, JANUARY, 100, today=TODAY)
        goal = set_goal(self.chief, self.group, JANUARY, 200, today=TODAY)
        self.assertEqual((200, self.chief), (goal.goal_m3, goal.confirmed_by))
        self.assertEqual(1, TribeGroupGoal.objects.count())
        self.assertEqual(
            2, TribeConfigChange.objects.filter(action="goal").count()
        )

    def test_only_managers_set_goal(self):
        for user in (self.member, User.objects.create_user("outsider")):
            with self.assertRaises(StructureError) as refused:
                set_goal(user, self.group, JANUARY, 100, today=TODAY)
            self.assertEqual(403, refused.exception.status_code)
        self.assertFalse(TribeGroupGoal.objects.exists())

    def test_rejects_zero_negative_absurd_and_other_months(self):
        for month, m3 in (
            (JANUARY, 0),
            (JANUARY, -5),
            (JANUARY, 10**12 + 1),
            (date(2026, 11, 1), 100),
            (date(2027, 2, 1), 100),
        ):
            with self.subTest(month=month, m3=m3):
                with self.assertRaises(StructureError):
                    set_goal(self.chief, self.group, month, m3, today=TODAY)
        self.assertFalse(TribeGroupGoal.objects.exists())


class TinyMonthsTest(MiningMonthFixtures):
    def test_no_goal_of_zero(self):
        _, main, _ = self.pilot("Vex")
        self.mined(main, 100, date(2026, 10, 3))
        self.mined(main, 100, date(2026, 11, 3))
        self.assertIsNone(propose(self.group, JANUARY, TODAY))
