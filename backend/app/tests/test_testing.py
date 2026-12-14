"""The shared test helpers do what tests rely on them for."""

import signal

from django.test import SimpleTestCase

from app.testing import time_limit


def spin():
    while True:
        pass


class TimeLimitTestCase(SimpleTestCase):
    def test_a_block_that_ends_in_time_passes(self):
        with time_limit(5):
            total = sum(range(1000))
        self.assertEqual(499500, total)

    def test_a_block_that_never_ends_fails(self):
        with self.assertRaises(AssertionError):
            with time_limit(0.05):
                spin()

    def test_a_block_that_swallows_the_alarm_still_fails(self):
        """Code that catches every exception can't hide that it ran over."""
        with self.assertRaises(AssertionError) as raised:
            with time_limit(0.05):
                try:
                    spin()
                except Exception:  # pylint: disable=broad-exception-caught
                    # expected: stands in for code that catches everything
                    pass
        self.assertIn("took longer", str(raised.exception))

    def test_the_alarm_is_off_afterwards(self):
        before = signal.getsignal(signal.SIGALRM)
        with time_limit(5):
            pass
        self.assertEqual((0.0, 0.0), signal.getitimer(signal.ITIMER_REAL))
        self.assertIs(before, signal.getsignal(signal.SIGALRM))

    def test_the_alarm_is_off_after_a_failure(self):
        before = signal.getsignal(signal.SIGALRM)
        with self.assertRaises(AssertionError):
            with time_limit(0.05):
                spin()
        self.assertEqual((0.0, 0.0), signal.getitimer(signal.ITIMER_REAL))
        self.assertIs(before, signal.getsignal(signal.SIGALRM))

    def test_an_error_in_the_block_is_not_hidden(self):
        with self.assertRaises(ZeroDivisionError):
            with time_limit(5):
                _ = 1 / 0
        self.assertEqual((0.0, 0.0), signal.getitimer(signal.ITIMER_REAL))
