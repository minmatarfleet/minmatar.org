from datetime import date
from unittest.mock import patch

from django.test import TestCase

from intel.capitals import sync, zkill
from intel.models import CapitalPilot, CapitalTarget


@patch.object(sync, "refresh_affiliations", return_value=0)
@patch.object(sync, "read_pilot_history")
@patch.object(sync, "read_activity")
@patch.object(sync, "read_month")
@patch.object(sync, "read_history_step")
class SyncTests(TestCase):
    def target(self, **fields):
        fields.setdefault("alliance_id", 1)
        fields.setdefault("name", "Foes")
        return CapitalTarget.objects.create(**fields)

    def test_daily_increment_reads_this_month_and_last_once(
        self, step, month, *_
    ):
        target = self.target(history_complete=True)
        step.return_value = False
        sync.run(today=date(2026, 12, 10))
        self.assertEqual(
            [c.args[1] for c in month.call_args_list],
            [date(2026, 12, 1), date(2026, 11, 1)],
        )
        target.refresh_from_db()
        self.assertEqual(target.synced_on, date(2026, 12, 10))
        sync.run(today=date(2026, 12, 10))
        self.assertEqual(month.call_count, 2)

    def test_zkill_down_stops_the_run(self, step, month, activity, *_):
        self.target()
        CapitalPilot.objects.create(character_id=5)
        step.side_effect = zkill.ZkillUnavailable("x")
        self.assertTrue(sync.run(today=date(2026, 12, 10))["failed"])
        activity.assert_not_called()

    def test_removed_targets_are_not_read(self, step, month, *_):
        self.target(is_active=False)
        sync.run(today=date(2026, 12, 10))
        step.assert_not_called()
        month.assert_not_called()

    def test_no_time_left_reads_nothing_from_zkill(self, step, month, *_):
        self.target()
        sync.run(budget_seconds=0, today=date(2026, 12, 10))
        step.assert_not_called()
        month.assert_not_called()
