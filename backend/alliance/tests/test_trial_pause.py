"""Leave pauses the trial clock (#3512)."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from alliance.helpers.trial_pause import (
    since_trial,
    trial_days,
    trial_leave_periods,
)
from alliance.helpers.trial_peers import build_trial_lengths
from app.test import TestCase
from groups.models import UserCommunityStatusHistory

CORP_ID = 98000001


class TrialPauseTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.now = timezone.now()
        self.pilot = User.objects.create(username="pilot")

    def _change(self, from_status, to_status, days_ago, user=None):
        row = UserCommunityStatusHistory.objects.create(
            user=user or self.pilot,
            from_status=from_status,
            to_status=to_status,
        )
        # changed_at is auto_now_add.
        UserCommunityStatusHistory.objects.filter(pk=row.pk).update(
            changed_at=self.now - timedelta(days=days_ago)
        )

    def _days(self, started_days_ago=50, trial_started_days_ago=50):
        periods = trial_leave_periods([self.pilot.pk], self.now).get(
            self.pilot.pk, []
        )
        return trial_days(
            self.now - timedelta(days=started_days_ago),
            self.now,
            since_trial(
                periods, self.now - timedelta(days=trial_started_days_ago)
            ),
        )

    def test_no_history_counts_every_day(self):
        self.assertEqual(trial_leave_periods([self.pilot.pk], self.now), {})
        self.assertEqual(self._days(), 50)

    def test_one_leave_period_is_left_out(self):
        self._change(None, "trial", 50)
        self._change("trial", "on_leave", 30)
        self._change("on_leave", "trial", 20)
        self.assertEqual(self._days(), 40)

    def test_two_leave_periods_are_left_out(self):
        self._change(None, "trial", 50)
        self._change("trial", "on_leave", 40)
        self._change("on_leave", "trial", 35)
        self._change("trial", "on_leave", 20)
        self._change("on_leave", "trial", 8)
        self.assertEqual(self._days(), 33)

    def test_still_on_leave_pauses_until_now(self):
        self._change(None, "trial", 50)
        self._change("trial", "on_leave", 10)
        periods = trial_leave_periods([self.pilot.pk], self.now)
        self.assertEqual(
            periods[self.pilot.pk],
            [(self.now - timedelta(days=10), self.now)],
        )
        self.assertEqual(self._days(), 40)

    def test_leave_from_active_does_not_shift(self):
        self._change(None, "active", 50)
        self._change("active", "on_leave", 30)
        self._change("on_leave", "active", 20)
        self.assertEqual(trial_leave_periods([self.pilot.pk], self.now), {})
        self.assertEqual(self._days(), 50)

    def test_leave_before_the_current_trial_does_not_shift(self):
        """Trial, leave, back to active; much later on trial again: the old
        leave isn't this trial's."""
        self._change(None, "trial", 200)
        self._change("trial", "on_leave", 180)
        self._change("on_leave", "active", 170)
        self._change("active", "trial", 30)
        self.assertEqual(
            self._days(started_days_ago=30, trial_started_days_ago=30), 30
        )

    def test_one_query_for_many_pilots(self):
        others = [User.objects.create(username=f"p{i}") for i in range(3)]
        for user in others:
            self._change("trial", "on_leave", 5, user=user)
        with self.assertNumQueries(1):
            periods = trial_leave_periods([u.pk for u in others], self.now)
        self.assertEqual(len(periods), 3)

    def test_trial_lengths_leave_out_leave(self):
        """90 days from trial to member, 20 of them on leave: a 70-day
        trial, and coming back from leave doesn't start a new one."""
        self._change(None, "trial", 100)
        self._change("trial", "on_leave", 60)
        self._change("on_leave", "trial", 40)
        self._change("trial", "active", 10)
        lengths = build_trial_lengths(
            now=self.now, primary_corp={self.pilot.pk: CORP_ID}
        )
        self.assertEqual(lengths["alliance"], {"days": 70, "count": 1})
