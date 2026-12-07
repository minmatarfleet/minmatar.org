"""A finished campaign reads as it ended, not as the calendar's current week.

Issue #3408: a campaign that ended weeks ago showed "Week 8 of 8" with this
week's dates, and every objective at a 0% week move.
"""

from datetime import datetime, timedelta
from datetime import timezone as datetime_timezone

from django.core.cache import cache
from django.test import Client, TestCase
from django.utils import timezone

from campaigns.helpers import (
    campaign_day,
    campaign_last_week,
    campaign_week,
    campaign_week_start,
    week_bounds,
)
from campaigns.models import (
    CampaignParticipantDay,
    CampaignStatus,
    CampaignSystemSnapshot,
)
from campaigns.services import plan, stats
from campaigns.tests.helpers import (
    KAMELA,
    auth_headers,
    enlist,
    grant,
    make_campaign,
)

BASE = "/api/campaigns"
AMARR = 500003


class FinishedCampaignWeekTests(TestCase):
    def setUp(self):
        cache.clear()
        self.now = timezone.now()
        # Ran six weeks and ended a fortnight ago.
        self.campaign = make_campaign(
            status=CampaignStatus.COMPLETED,
            start_at=self.now - timedelta(days=56),
            end_at=self.now - timedelta(days=14),
        )
        self.kamela = self.campaign.systems.get(solar_system_id=KAMELA)
        self.user, _ = enlist(self.campaign, "pilot", 3001)
        grant(self.user, "view_campaign")
        self.last_week = campaign_last_week(self.campaign)

    def _snapshot(self, when, victory_points):
        CampaignSystemSnapshot.objects.create(
            campaign_system=self.kamela,
            captured_at=when,
            victory_points=victory_points,
            victory_points_threshold=3000,
            contested_percent=victory_points / 3000 * 100,
            occupier_faction_id=AMARR,
            owner_faction_id=AMARR,
        )

    def test_the_week_is_the_campaigns_last_week(self):
        self.assertLess(self.last_week, campaign_week_start())
        self.assertEqual(campaign_week(self.campaign), self.last_week)

        position = plan.week_position(self.campaign)

        self.assertEqual(position["week_start"], self.last_week)
        self.assertEqual(position["week_index"], position["week_count"])
        # The day it ended on, not a day of the calendar's week.
        ended_on = campaign_day(self.campaign.end_at)
        self.assertEqual(
            position["day_index"], (ended_on - self.last_week).days + 1
        )
        self.assertTrue(position["ended"])

    def test_a_running_campaign_is_not_ended(self):
        running = make_campaign(slug="running", short_code="RUN")
        position = plan.week_position(running)
        self.assertFalse(position["ended"])
        self.assertEqual(position["week_start"], campaign_week_start())

    def test_an_end_on_the_thursday_rollover_adds_no_empty_week(self):
        thursday = datetime(2026, 11, 26, 11, 0, tzinfo=datetime_timezone.utc)
        campaign = make_campaign(
            slug="rollover",
            short_code="ROL",
            status=CampaignStatus.COMPLETED,
            start_at=thursday - timedelta(days=14),
            end_at=thursday,
        )
        self.assertEqual(
            campaign_last_week(campaign), (thursday - timedelta(days=7)).date()
        )
        self.assertEqual(plan.week_position(campaign)["week_count"], 2)

    def test_the_week_endpoint_reports_the_final_week_move(self):
        week_open = week_bounds(self.last_week)[0]
        self._snapshot(week_open - timedelta(hours=2), 600)
        self._snapshot(self.campaign.end_at - timedelta(hours=1), 1500)
        # The poller kept going after the end; the campaign does not count it.
        self._snapshot(self.now - timedelta(hours=1), 300)

        response = Client().get(
            f"{BASE}/{self.campaign.slug}/week", **auth_headers(self.user)
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["ended"])
        self.assertEqual(body["week_start"], self.last_week.isoformat())
        self.assertEqual(body["week_index"], body["week_count"])

        row = next(
            row for row in body["objective_rows"] if row["name"] == "Kamela"
        )
        self.assertEqual(row["progress_percent"], 50.0)
        self.assertEqual(row["change_week"], 30.0)

        progress = {r["system"]: r for r in body["progress"]}["Kamela"]
        self.assertEqual(progress["victory_points_start"], 600)
        self.assertEqual(progress["victory_points_now"], 1500)

    def test_the_week_board_is_the_last_week(self):
        CampaignParticipantDay.objects.create(
            campaign=self.campaign,
            user=self.user,
            day=self.last_week + timedelta(days=1),
            kills=4,
        )

        board = stats.leaderboard(self.campaign, metric="kills", period="week")

        self.assertEqual([row["value"] for row in board], [4.0])
        self.assertEqual(
            stats.week_summary(self.campaign)["week_start"],
            self.last_week.isoformat(),
        )
