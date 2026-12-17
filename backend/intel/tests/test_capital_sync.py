from datetime import date
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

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
        fields.setdefault("founded_on", date(2016, 1, 1))
        return CapitalTarget.objects.create(**fields)

    def member(self, character_id, alliance_id=1, **fields):
        fields.setdefault("affiliation_checked_at", timezone.now())
        return CapitalPilot.objects.create(
            character_id=character_id, alliance_id=alliance_id, **fields
        )

    def test_a_refused_pilot_does_not_block_the_next(
        self, step, month, activity, *_
    ):
        self.target(history_complete=True, synced_on=date(2026, 12, 10))
        bad, good = self.member(5), self.member(6)

        def read(pilot):
            if pilot.pk == bad.pk:
                raise zkill.ZkillRejected("x")

        activity.side_effect = read
        stats = sync.run(today=date(2026, 12, 10))
        self.assertFalse(stats["failed"])
        self.assertIn(good.pk, [c.args[0].pk for c in activity.call_args_list])
        activity.reset_mock()
        sync.run(today=date(2026, 12, 10))
        self.assertNotIn(
            bad.pk, [c.args[0].pk for c in activity.call_args_list]
        )

    def test_three_refusals_in_a_row_stop_the_run(
        self, step, month, activity, history, *_
    ):
        self.target(history_complete=True, synced_on=date(2026, 12, 10))
        for character_id in range(5, 10):
            self.member(character_id)
        activity.side_effect = zkill.ZkillRejected("x")
        self.assertTrue(sync.run(today=date(2026, 12, 10))["failed"])
        self.assertEqual(activity.call_count, 3)
        history.assert_not_called()

    def test_only_confirmed_members_get_the_per_pilot_reads(
        self, step, month, activity, history, *_
    ):
        self.target(history_complete=True, synced_on=date(2026, 12, 10))
        member = self.member(5)
        self.member(6, affiliation_checked_at=None)
        self.member(7, alliance_id=2)  # never flew for the target
        sync.run(today=date(2026, 12, 10))
        for mocked in (activity, history):
            self.assertEqual(
                [c.args[0].pk for c in mocked.call_args_list], [member.pk]
            )

    def test_a_gap_is_filled_month_by_month(self, step, month, *_):
        self.target(history_complete=True, synced_on=date(2026, 9, 20))
        sync.run(today=date(2026, 12, 10))
        self.assertEqual(
            [c.args[1].month for c in month.call_args_list], [8, 9, 10, 11, 12]
        )

    def test_a_long_gap_keeps_the_months_it_got_through(self, step, month, *_):
        target = self.target(history_complete=True, synced_on=date(2026, 1, 5))

        def read(_, when):
            if when == date(2026, 4, 1):
                raise sync.OutOfTime

        month.side_effect = read
        sync.run(today=date(2026, 12, 10))
        target.refresh_from_db()
        self.assertEqual(target.synced_on, date(2026, 4, 1))
        month.reset_mock(side_effect=True)
        sync.run(today=date(2026, 12, 10))
        self.assertEqual(month.call_args_list[0].args[1], date(2026, 4, 1))
        target.refresh_from_db()
        self.assertEqual(target.synced_on, date(2026, 12, 10))

    def test_a_slow_previous_month_does_not_starve_this_one(
        self, step, month, *_
    ):
        self.target(history_complete=True, synced_on=date(2026, 12, 5))

        def read(_, when):
            if when == date(2026, 11, 1):
                return
            raise sync.OutOfTime

        month.side_effect = read
        sync.run(today=date(2026, 12, 10))
        month.reset_mock()
        sync.run(today=date(2026, 12, 10))
        self.assertEqual(
            [c.args[1] for c in month.call_args_list], [date(2026, 12, 1)]
        )

    def test_a_throttle_ends_the_run_at_once(self, step, month, activity, *_):
        self.target(history_complete=True, synced_on=date(2026, 12, 10))
        self.member(5)
        pilot = self.member(6)
        activity.side_effect = zkill.ZkillThrottled("x")
        self.assertTrue(sync.run(today=date(2026, 12, 10))["failed"])
        activity.assert_called_once()
        pilot.refresh_from_db()
        self.assertIsNone(pilot.failed_at)

    def test_history_leaves_time_for_the_pilot_reads(
        self, step, month, activity, *_
    ):
        self.target(history_complete=False)
        self.member(5)
        clock = [0]

        def read(target, **_):
            clock[0] += 40

        step.side_effect = read
        with patch.object(sync.time, "monotonic", lambda: clock[0]):
            sync.run(budget_seconds=300, today=date(2026, 12, 10))
        activity.assert_called_once()
        # What the pilot reads didn't need goes back to the history.
        self.assertEqual(step.call_count, 8)

    def test_one_pilot_zkill_cannot_answer_does_not_end_the_run(
        self, step, month, activity, *_
    ):
        self.target(history_complete=True, synced_on=date(2026, 12, 10))
        bad, good = self.member(5), self.member(6)

        def read(pilot):
            if pilot.pk == bad.pk:
                raise zkill.ZkillUnavailable("x")

        activity.side_effect = read
        self.assertFalse(sync.run(today=date(2026, 12, 10))["failed"])
        self.assertIn(good.pk, [c.args[0].pk for c in activity.call_args_list])
        bad.refresh_from_db()
        self.assertIsNotNone(bad.failed_at)

    def test_daily_increment_reads_this_month_and_last_once(
        self, step, month, *_
    ):
        target = self.target(history_complete=True)
        step.return_value = False
        sync.run(today=date(2026, 12, 10))
        self.assertEqual(
            [c.args[1] for c in month.call_args_list],
            [date(2026, 11, 1), date(2026, 12, 1)],
        )
        target.refresh_from_db()
        self.assertEqual(target.synced_on, date(2026, 12, 10))
        sync.run(today=date(2026, 12, 10))
        self.assertEqual(month.call_count, 2)

    def test_the_day_after_a_run_on_the_first_reads_the_month_before(
        self, step, month, *_
    ):
        target = self.target(
            history_complete=True, synced_on=date(2026, 11, 30)
        )
        sync.run(today=date(2026, 12, 1))
        target.refresh_from_db()
        self.assertEqual(target.synced_on, date(2026, 12, 1))
        month.reset_mock()
        sync.run(today=date(2026, 12, 2))
        self.assertEqual(
            [c.args[1] for c in month.call_args_list],
            [date(2026, 12, 1), date(2026, 11, 1)],
        )
        target.refresh_from_db()
        self.assertEqual(target.synced_on, date(2026, 12, 2))

    def test_zkill_down_stops_the_run(self, step, month, activity, *_):
        for alliance_id in (1, 2, 3):
            self.target(alliance_id=alliance_id)
        self.member(5)
        step.side_effect = zkill.ZkillUnavailable("x")
        self.assertTrue(sync.run(today=date(2026, 12, 10))["failed"])
        activity.assert_not_called()

    @patch.object(sync, "EsiClient")
    def test_the_founding_date_is_read_before_the_history(
        self, client, step, *_
    ):
        target = self.target(founded_on=None)
        step.side_effect = lambda t, **_: setattr(t, "history_complete", True)
        alliance = client.return_value.get_alliance
        alliance.return_value.success.return_value = True
        alliance.return_value.results.return_value = {
            "date_founded": "2020-05-04T00:00:00Z"
        }
        sync.run(today=date(2026, 12, 10))
        target.refresh_from_db()
        self.assertEqual(target.founded_on, date(2020, 5, 4))
        sync.run(today=date(2026, 12, 10))
        alliance.assert_called_once()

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
