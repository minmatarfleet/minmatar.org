"""Proposing goals, telling the chiefs, and the goal endpoints."""

import json
from datetime import date
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone

from app.testing import make_token
from notifications.models import NotificationChannel, NotificationDelivery
from tribes.helpers.mining_goal import propose_due_goals
from tribes.helpers.mining_month import next_month, previous_month
from tribes.models import TribeGroupChief, TribeGroupGoal
from tribes.tests.test_mining_month import MiningMonthFixtures

JANUARY = date(2027, 1, 1)


def told(month="2027-01"):
    return set(
        NotificationDelivery.objects.filter(
            notification_type="tribes.goal_proposed",
            channel=NotificationChannel.DISCORD,
            idempotency_key__contains=f":{month}:",
        ).values_list("user_id", flat=True)
    )


class ProposeDueGoalsTest(MiningMonthFixtures):
    def setUp(self):
        super().setUp()
        self.tribe_chief, main, _ = self.pilot("TribeChief")
        self.group.tribe.chief = self.tribe_chief
        self.group.tribe.save()
        self.group_chief, _, _ = self.pilot("GroupChief")
        TribeGroupChief.objects.create(
            tribe_group=self.group, user=self.group_chief
        )
        for month in (9, 10, 11):
            self.mined(main, 100_000_000, date(2026, month, 3))

    def january(self):
        return TribeGroupGoal.objects.filter(month=JANUARY).first()

    def test_proposes_seven_days_before(self):
        propose_due_goals(date(2026, 12, 25))
        goal = self.january()
        self.assertEqual(105_000_000, goal.proposed_m3)
        self.assertIsNone(goal.goal_m3)
        self.assertIn("plus 5%", goal.reasoning)
        self.assertEqual({self.tribe_chief.pk, self.group_chief.pk}, told())

    def test_dm_links_to_the_goal_section(self):
        propose_due_goals(date(2026, 12, 25))
        delivery = NotificationDelivery.objects.filter(
            notification_type="tribes.goal_proposed"
        ).first()
        self.assertIn("?section=goal#chiefs", str(delivery.payload))

    def test_interim_chief_is_told_when_nobody_leads(self):
        self.group.tribe.chief = None
        self.group.tribe.save()
        TribeGroupChief.objects.all().delete()
        stand_in = User.objects.create_user("executor")
        with patch(
            "tribes.helpers.chiefs.executor_user", return_value=stand_in
        ):
            propose_due_goals(date(2026, 12, 25))
        self.assertEqual({stand_in.pk}, told())

    def test_eight_days_before_does_nothing(self):
        propose_due_goals(date(2026, 12, 24))
        self.assertIsNone(self.january())
        self.assertEqual(set(), told())

    def test_second_run_sends_no_second_dm(self):
        propose_due_goals(date(2026, 12, 25))
        sent = NotificationDelivery.objects.count()
        propose_due_goals(date(2026, 12, 26))
        self.assertEqual(sent, NotificationDelivery.objects.count())
        self.assertEqual(
            1, TribeGroupGoal.objects.filter(month=JANUARY).count()
        )

    def test_late_run_still_proposes(self):
        propose_due_goals(date(2026, 12, 30))
        self.assertIsNotNone(self.january())

    def test_current_month_without_a_goal_gets_one(self):
        propose_due_goals(date(2026, 12, 10))
        goal = TribeGroupGoal.objects.get(month=date(2026, 12, 1))
        self.assertEqual(105_000_000, goal.proposed_m3)

    def test_a_chiefs_number_is_not_overwritten(self):
        TribeGroupGoal.objects.create(
            tribe_group=self.group, month=JANUARY, goal_m3=7
        )
        propose_due_goals(date(2026, 12, 25))
        goal = self.january()
        self.assertEqual((7, None), (goal.goal_m3, goal.proposed_m3))
        self.assertEqual(set(), told())

    def test_other_groups_get_no_goal(self):
        self.group.code = "supply.market"
        self.group.save()
        propose_due_goals(date(2026, 12, 25))
        self.assertFalse(TribeGroupGoal.objects.exists())


class MiningGoalEndpointTest(MiningMonthFixtures):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.chief, _, _ = self.pilot("Chief")
        self.group.tribe.chief = self.chief
        self.group.tribe.save()
        self.member, _, _ = self.pilot("Member")
        self.current = timezone.now().date().replace(day=1)
        self.url = f"/api/tribes/groups/{self.group.pk}/mining-goal"

    def auth(self, user):
        return {"HTTP_AUTHORIZATION": f"Bearer {make_token(user)}"}

    def put(self, user, month, m3):
        return self.client.put(
            self.url,
            json.dumps({"month": month, "m3": m3}),
            content_type="application/json",
            **self.auth(user),
        )

    def test_tribe_chief_reads_both_months(self):
        TribeGroupGoal.objects.create(
            tribe_group=self.group,
            month=next_month(self.current),
            proposed_m3=50,
            reasoning="Why.",
        )
        response = self.client.get(self.url, **self.auth(self.chief))
        self.assertEqual(200, response.status_code)
        current, upcoming = response.json()["goals"]
        self.assertEqual(f"{self.current:%Y-%m}", current["month"])
        self.assertIsNone(current["status"])
        self.assertEqual(
            (50, "Why.", "proposed"),
            (
                upcoming["proposed_m3"],
                upcoming["reasoning"],
                upcoming["status"],
            ),
        )

    def test_tribe_chief_changes_confirmed_goal(self):
        month = f"{self.current:%Y-%m}"
        self.put(self.chief, month, 100)
        response = self.put(self.chief, month, 200)
        self.assertEqual({"m3": 200, "status": "confirmed"}, response.json())

    def test_refused_for_member(self):
        month = f"{self.current:%Y-%m}"
        self.assertEqual(403, self.put(self.member, month, 1).status_code)
        self.assertEqual(
            403,
            self.client.get(self.url, **self.auth(self.member)).status_code,
        )

    def test_bad_input(self):
        month = f"{self.current:%Y-%m}"
        old = f"{previous_month(self.current):%Y-%m}"
        for body in ((month, 0), (old, 5), ("soon", 5)):
            with self.subTest(body=body):
                self.assertEqual(400, self.put(self.chief, *body).status_code)
        self.assertFalse(TribeGroupGoal.objects.exists())

    def test_unknown_group_is_404(self):
        self.url = "/api/tribes/groups/999999/mining-goal"
        response = self.client.get(self.url, **self.auth(self.chief))
        self.assertEqual(404, response.status_code)

    def test_anonymous_is_refused(self):
        self.assertEqual(401, self.client.get(self.url).status_code)
