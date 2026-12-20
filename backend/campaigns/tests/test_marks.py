"""Each system's reading at a moment, read without scanning its history
(#3348, Sentry MINMATAR-REST-API-PT)."""

from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from campaigns.models import (
    CampaignAdvantageReading,
    CampaignSystem,
    CampaignSystemSnapshot,
    SystemGoal,
)
from campaigns.services import marks, objectives, plan
from campaigns.tests.helpers import KAMELA, KOURMONEN, make_campaign

HUOLA = 30003067
FIELD = "captured_at"


class MarksTests(TestCase):
    def setUp(self):
        self.now = timezone.now().replace(microsecond=0)
        self.campaign = make_campaign()
        self.kamela = self.campaign.systems.get(solar_system_id=KAMELA)
        self.kourmonen = CampaignSystem.objects.create(
            campaign=self.campaign,
            solar_system_id=KOURMONEN,
            name="Kourmonen",
            goal=SystemGoal.HOLD,
        )
        self.ids = [self.kamela.id, self.kourmonen.id]
        self.rows = CampaignSystemSnapshot.objects.all()

    def _snap(self, system, at, vp=0):
        return CampaignSystemSnapshot.objects.create(
            campaign_system=system, captured_at=at, victory_points=vp
        )

    def _poll(self, system, start, end, every=timedelta(minutes=30)):
        """Snapshots on the 30-minute schedule from start to end."""
        at = start
        while at <= end:
            self._snap(system, at)
            at += every

    def test_on_schedule_reads_in_one_query(self):
        for system in (self.kamela, self.kourmonen):
            self._poll(system, self.now - timedelta(days=10), self.now)
        with self.assertNumQueries(1):
            found = marks.latest_by_system(
                self.rows, FIELD, self.ids, self.now - timedelta(hours=24)
            )
        self.assertEqual(
            found[self.kamela.id].captured_at, self.now - timedelta(hours=24)
        )

    def test_old_row_found_past_the_window(self):
        old = self._snap(self.kamela, self.now - timedelta(days=9))
        self._snap(self.kamela, self.now + timedelta(minutes=1))
        found = marks.latest_by_system(self.rows, FIELD, self.ids, self.now)
        self.assertEqual(found[self.kamela.id], old)
        self.assertNotIn(self.kourmonen.id, found)

    def test_strict_excludes_the_cut(self):
        before = self._snap(self.kamela, self.now - timedelta(minutes=30))
        self._snap(self.kamela, self.now)
        found = marks.latest_by_system(
            self.rows, FIELD, self.ids, self.now, strict=True
        )
        self.assertEqual(found[self.kamela.id], before)

    def test_opening_is_last_before_else_first_inside(self):
        opens = self.now - timedelta(days=3)
        before = self._snap(self.kamela, opens - timedelta(days=5))
        self._snap(self.kamela, opens + timedelta(hours=1))
        first = self._snap(self.kourmonen, opens + timedelta(hours=5))
        self._snap(self.kourmonen, opens + timedelta(hours=6))
        found = marks.opening_by_system(
            self.rows, FIELD, self.ids, opens, self.now
        )
        self.assertEqual(found[self.kamela.id], before)
        self.assertEqual(found[self.kourmonen.id], first)

    def test_opening_ignores_rows_after_the_clock(self):
        clock = self.now - timedelta(days=1)
        self._snap(self.kamela, clock + timedelta(hours=1))
        found = marks.opening_by_system(
            self.rows, FIELD, self.ids, clock - timedelta(hours=1), clock
        )
        self.assertEqual(found, {})

    def test_opening_after_the_clock_reads_the_clock(self):
        clock = self.now - timedelta(days=1)
        last = self._snap(self.kamela, clock - timedelta(days=2))
        found = marks.opening_by_system(
            self.rows, FIELD, self.ids, self.now, clock
        )
        self.assertEqual(found[self.kamela.id], last)


class WeekQueriesDontGrowTests(TestCase):
    """The week's objective rows and progress cost the same however long
    the campaign has been polled."""

    def setUp(self):
        self.now = timezone.now()
        self.campaign = make_campaign(start_at=self.now - timedelta(days=60))
        self.systems = [self.campaign.systems.get(solar_system_id=KAMELA)]
        for solar_system_id, name in (
            (KOURMONEN, "Kourmonen"),
            (HUOLA, "Huola"),
        ):
            self.systems.append(
                CampaignSystem.objects.create(
                    campaign=self.campaign,
                    solar_system_id=solar_system_id,
                    name=name,
                    goal=SystemGoal.TAKE,
                    is_fw_objective=True,
                )
            )

    def _history(self, days):
        snapshots, readings = [], []
        for system in self.systems:
            for step in range(days * 48):
                at = self.now - timedelta(minutes=30 * step)
                snapshots.append(
                    CampaignSystemSnapshot(
                        campaign_system=system,
                        captured_at=at,
                        victory_points=step,
                        victory_points_threshold=3000,
                    )
                )
                readings.append(
                    CampaignAdvantageReading(
                        campaign_system=system,
                        reported_at=at,
                        our_pct=50,
                        enemy_pct=50,
                        source="frontlines",
                    )
                )
        CampaignSystemSnapshot.objects.bulk_create(snapshots)
        CampaignAdvantageReading.objects.bulk_create(readings)

    def _count(self, call):
        with CaptureQueriesContext(connection) as ctx:
            call()
        return len(ctx.captured_queries)

    def test_query_count_is_flat(self):
        self._history(days=9)
        short = (
            self._count(lambda: objectives.weekly_rows(self.campaign)),
            self._count(lambda: plan.week_system_progress(self.campaign)),
        )
        self._history_more()
        long = (
            self._count(lambda: objectives.weekly_rows(self.campaign)),
            self._count(lambda: plan.week_system_progress(self.campaign)),
        )
        self.assertEqual(short, long)

    def _history_more(self):
        """Another 40 days of polling, older than what is there."""
        CampaignSystemSnapshot.objects.all().delete()
        CampaignAdvantageReading.objects.all().delete()
        self._history(days=49)
