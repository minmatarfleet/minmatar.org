"""The six weekly tops."""

from datetime import date, datetime, timedelta
from datetime import timezone as datetime_timezone
from unittest.mock import patch

from django.test import TestCase

from achievements.helpers import weekly
from achievements.models import WeeklyTop
from achievements.tests.helpers import (
    CAPSULE,
    MUNINN,
    NAGLFAR,
    SCIMITAR,
    make_fleet,
    make_kill,
    make_pilot,
    seed_ships,
)

WEEK = date(2026, 12, 10)
AT = datetime(2026, 12, 12, 19, tzinfo=datetime_timezone.utc)


class WeeklyTopTests(TestCase):
    def setUp(self):
        seed_ships()
        self.ada, (self.ada_main, self.ada_alt) = make_pilot("Ada", "Ada Alt")
        self.bo, (self.bo_main,) = make_pilot("Bo")

    def winners(self):
        weekly.close_week(WEEK)
        return {
            row.code: (row.user, row.value) for row in WeeklyTop.objects.all()
        }

    def test_kills_are_split_by_how_many_were_on_them(self):
        make_kill(AT, self.ada_main)
        for _ in range(2):
            make_kill(AT, self.bo_main, others=9)
        make_kill(AT, self.ada_main, others=10)
        winners = self.winners()
        self.assertEqual(winners["solo"], (self.ada, 1))
        self.assertEqual(winners["small-gang"], (self.bo, 2))
        self.assertNotIn("capital", winners)

    def test_capsules_and_our_own_dont_count(self):
        make_kill(AT, self.ada_main, victim_ship=CAPSULE)
        make_kill(AT, self.ada_main, victim=self.bo_main)
        self.assertEqual(self.winners(), {})

    def test_two_characters_in_one_kill_are_one_pilot(self):
        make_kill(AT, self.ada_main, self.ada_alt)
        self.assertEqual(self.winners()["small-gang"], (self.ada, 1))

    def test_capital_kills_count_the_ship_flown(self):
        make_kill(AT, self.ada_main, others=30, ship=NAGLFAR)
        self.assertEqual(self.winners()["capital"], (self.ada, 1))

    def test_fleets_support_and_command(self):
        make_fleet(AT, self.bo, (self.ada_main, MUNINN))
        make_fleet(
            AT, self.bo, (self.ada_main, MUNINN), (self.bo_main, SCIMITAR)
        )
        winners = self.winners()
        self.assertEqual(winners["fleet"], (self.ada, 2))
        self.assertEqual(winners["support"], (self.bo, 1))
        self.assertEqual(winners["fc"], (self.bo, 2))

    def test_a_tie_goes_to_the_most_kills(self):
        make_fleet(
            AT, self.bo, (self.ada_main, MUNINN), (self.bo_main, MUNINN)
        )
        make_kill(AT, self.bo_main, others=30)
        self.assertEqual(self.winners()["fleet"][0], self.bo)

    def test_the_week_opens_on_thursday_at_eleven(self):
        opens = datetime(2026, 12, 10, 11, tzinfo=datetime_timezone.utc)
        make_kill(opens - timedelta(minutes=1), self.ada_main)
        make_kill(opens + timedelta(days=7), self.ada_main)
        self.assertEqual(self.winners(), {})
        make_kill(opens, self.ada_main)
        self.assertIn("solo", self.winners())

    def test_a_week_that_failed_halfway_is_decided_again(self):
        make_kill(AT, self.ada_main)
        make_fleet(AT, self.ada, (self.ada_main, MUNINN))
        real = WeeklyTop.objects.get_or_create
        calls = []

        def second_fails(**kwargs):
            calls.append(kwargs)
            if len(calls) == 2:
                raise RuntimeError("database gone")
            return real(**kwargs)

        with patch.object(
            type(WeeklyTop.objects), "get_or_create", side_effect=second_fails
        ):
            with self.assertRaises(RuntimeError):
                weekly.close_week(WEEK)
        self.assertFalse(WeeklyTop.objects.exists())
        self.assertGreater(len(self.winners()), 1)


class ClosingTests(TestCase):
    def close_at(self, moment):
        with patch.object(weekly.timezone, "now", return_value=moment):
            return weekly.close_finished_weeks()

    def test_every_missed_week_is_decided_once(self):
        seed_ships()
        _, (main,) = make_pilot("Ada")
        for weeks in (0, 1, 3):
            make_kill(AT - timedelta(weeks=weeks), main)
        now = datetime(2026, 12, 18, 12, tzinfo=datetime_timezone.utc)
        with patch.object(weekly, "WEEKLY_TOPS_START", date(2026, 11, 12)):
            self.assertEqual(self.close_at(now), 3)
            self.assertEqual(self.close_at(now), 0)

    def test_a_week_waits_a_day_for_late_killmails(self):
        seed_ships()
        _, (main,) = make_pilot("Ada")
        make_kill(AT, main)
        ended = datetime(2026, 12, 17, 11, tzinfo=datetime_timezone.utc)
        with patch.object(weekly, "WEEKLY_TOPS_START", WEEK):
            self.assertEqual(self.close_at(ended + timedelta(hours=23)), 0)
            self.assertEqual(self.close_at(ended + timedelta(hours=24)), 1)
