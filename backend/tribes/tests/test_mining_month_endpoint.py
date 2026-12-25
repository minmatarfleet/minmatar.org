"""GET .../mining-month: totals for all, names for roster viewers."""

from datetime import timedelta
from unittest.mock import patch

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from app.testing import make_token
from tribes.helpers.mining_month import (
    previous_month,
    refresh_mining_month,
)
from tribes.models import TribeGroupGoal
from tribes.tests.test_mining_month import MiningMonthFixtures


class MiningMonthEndpointTest(MiningMonthFixtures):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.client = Client()
        # Who counts as alliance is the affiliation system's business.
        roster = patch(
            "tribes.helpers.permissions.user_can_view_alliance_rosters",
            return_value=True,
        )
        self.alliance_rosters = roster.start()
        self.addCleanup(roster.stop)
        self.today = timezone.now().date()
        self.month = self.today.replace(day=1)
        self.pilots = []
        for index, name in enumerate(["A", "B", "C", "D", "E", "F", "Me"]):
            user, main, _ = self.pilot(name)
            self.mined(main, 700 - index * 100, self.today)
            self.pilots.append(user)
        self.me = self.pilots[-1]
        refresh_mining_month(self.group, self.month)

    def get(self, user=None, **params):
        headers = (
            {"HTTP_AUTHORIZATION": f"Bearer {make_token(user)}"}
            if user
            else {}
        )
        return self.client.get(
            f"/api/tribes/{self.group.tribe_id}/groups/{self.group.pk}"
            "/mining-month",
            params,
            **headers,
        )

    def test_member_gets_own_place_outside_top_five(self):
        body = self.get(self.me).json()
        self.assertEqual(5, len(body["lists"]["mined"]))
        self.assertEqual(7, body["you"]["places"]["mined"])
        self.assertIsNone(body["you"]["places"]["fleets_led"])
        self.assertEqual(100, body["you"]["mined_m3"])
        self.assertFalse(body["can_manage"])

    def test_member_sees_own_row_without_roster_access(self):
        self.alliance_rosters.return_value = False
        body = self.get(self.me).json()
        self.assertIsNone(body["lists"])
        self.assertEqual(7, body["you"]["places"]["mined"])

    def test_guest_gets_total_only(self):
        response = self.get()
        self.assertEqual(200, response.status_code)
        body = response.json()
        self.assertEqual(2800, body["total_m3"])
        self.assertIsNone(body["lists"])
        self.assertIsNone(body["you"])
        self.assertIsNone(body["next_fleet"])

    def test_hidden_roster_non_member_gets_no_names(self):
        self.group.roster_hidden = True
        self.group.save()
        outsider = User.objects.create_user(username="outsider")
        body = self.get(outsider).json()
        self.assertIsNone(body["lists"])
        self.assertIsNone(body["next_fleet"])

    def test_members_only_next_fleet_stays_in_the_group(self):
        closed = self.fleet(
            self.pilots[0],
            timezone.now() + timedelta(days=1),
            status="pending",
        )
        refresh_mining_month(self.group, self.month)
        outsider = User.objects.create_user(username="outsider")
        self.assertIsNone(self.get(outsider).json()["next_fleet"])
        self.assertEqual(
            closed.pk, self.get(self.me).json()["next_fleet"]["id"]
        )

    def test_miss_queues_and_says_warming(self):
        cache.clear()
        with patch(
            "tribes.tasks.refresh_tribe_mining_month.apply_async"
        ) as queued:
            body = self.get(self.me).json()
        self.assertTrue(body["warming"])
        self.assertIsNone(body["you"])
        queued.assert_called_once()

    def test_old_month_is_404(self):
        old = previous_month(previous_month(self.month))
        self.assertEqual(404, self.get(month=f"{old:%Y-%m}").status_code)
        self.assertEqual(404, self.get(month="nonsense").status_code)
        previous = previous_month(self.month)
        self.assertEqual(200, self.get(month=f"{previous:%Y-%m}").status_code)

    def test_other_groups_are_404(self):
        self.group.code = "supply.market"
        self.group.save()
        self.assertEqual(404, self.get().status_code)

    def test_goal_comes_with_the_month(self):
        TribeGroupGoal.objects.create(
            tribe_group=self.group, month=self.month, proposed_m3=5000
        )
        self.assertEqual(
            {"m3": 5000, "status": "proposed"}, self.get().json()["goal"]
        )

    def test_buyback_figures_are_for_members_only(self):
        outsider = User.objects.create_user("outsider")
        body = self.get(outsider).json()
        self.assertIsNone(body["lists"]["buyback"])
        self.assertIsNotNone(body["lists"]["mined"])
        self.assertIsNotNone(self.get(self.me).json()["lists"]["buyback"])

    def test_query_count_does_not_grow_with_the_roster(self):
        self.get(self.me)  # warms per-process caches
        with CaptureQueriesContext(connection) as few:
            self.get(self.me)
        for index in range(5):
            self.pilot(f"Extra{index}")
        refresh_mining_month(self.group, self.month)
        with CaptureQueriesContext(connection) as many:
            self.get(self.me)
        self.assertEqual(len(few), len(many))
