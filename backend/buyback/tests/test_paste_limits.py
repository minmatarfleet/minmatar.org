"""A paste is bounded: its size, and the cost of parsing one hostile line."""

from django.test import Client, SimpleTestCase, TestCase

from app.limits import MAX_PASTE_CHARS, MAX_PASTE_LINE_CHARS
from app.testing import time_limit
from buyback.helpers.paste import parse_eve_paste
from buyback.tests.helpers import BASE_URL


class ParseLimitsTestCase(SimpleTestCase):
    def test_a_long_line_of_spaces_parses_in_linear_time(self):
        for hostile in (
            "a" + " " * 100_000 + "b",
            "1" + " " * 100_000 + "x",
            "a x " + "1" * 100_000 + " " * 100_000 + "!",
        ):
            with time_limit(5):
                self.assertEqual([], parse_eve_paste(hostile))

    def test_a_line_over_the_cap_is_skipped_and_the_rest_parsed(self):
        long_line = "Tritanium\t" + "9" * MAX_PASTE_LINE_CHARS
        lines = parse_eve_paste(f"{long_line}\nPyerite\t5")
        self.assertEqual(["Pyerite"], [line.name for line in lines])

    def test_a_normal_paste_is_unchanged(self):
        lines = parse_eve_paste("Tritanium 1,000\n5 x Pyerite\nIsogen\t7")
        self.assertEqual(
            [("Tritanium", 1000), ("Pyerite", 5), ("Isogen", 7)],
            [(line.name, line.quantity) for line in lines],
        )


class PasteSizeEndpointTestCase(TestCase):
    def test_appraise_refuses_a_paste_over_the_cap(self):
        response = Client().post(
            f"{BASE_URL}/appraise",
            {"paste": "x" * (MAX_PASTE_CHARS + 1)},
            content_type="application/json",
        )
        self.assertEqual(422, response.status_code)

    def test_fill_refuses_a_paste_over_the_cap(self):
        response = Client().post(
            f"{BASE_URL}/stock/fill",
            {"paste": "x" * (MAX_PASTE_CHARS + 1)},
            content_type="application/json",
        )
        self.assertEqual(422, response.status_code)
