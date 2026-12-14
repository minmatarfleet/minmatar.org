"""The SDE subset the capability tests run on (make_fixture.py)."""

from django.test import SimpleTestCase

from capabilities.tests import make_fixture
from capabilities.tests.helpers import fixture_snapshot


class SubsetTest(SimpleTestCase):
    def test_every_fixture_fit_name_is_in_the_subset(self):
        # Rebuilding from the subset itself keeps every type it holds.
        rebuilt = make_fixture.subset(
            fixture_snapshot(), make_fixture.fixture_names()
        )
        self.assertEqual(
            set(fixture_snapshot()["types"]), set(rebuilt["types"])
        )

    def test_a_name_the_sde_does_not_have_is_an_error(self):
        # A typo in a fixture fit must never drop the type silently.
        with self.assertRaisesRegex(ValueError, "Tremor LL"):
            make_fixture.subset(fixture_snapshot(), {"Quake L", "Tremor LL"})

    def test_names_listed_as_unresolved_are_skipped(self):
        found = make_fixture.subset(
            fixture_snapshot(), {"Quake L", *make_fixture.UNRESOLVED}
        )
        self.assertIn(12761, found["types"])
