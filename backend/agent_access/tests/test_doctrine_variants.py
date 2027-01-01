"""list_doctrines keeps the ships of a doctrine's two variants apart."""

from django.contrib.auth.models import User

from agent_access.fitting_tools import list_doctrines
from app.test import TestCase
from fittings.variant_fixtures import make_typhoons, place


class DoctrineVariantToolTests(TestCase):
    def listed(self):
        result, error = list_doctrines(User.objects.create(username="m"), {})
        self.assertEqual("", error)
        return result["doctrines"][0]

    def names(self, by_role, role):
        return sorted(
            fit["name"].removeprefix("[FL33T] ") for fit in by_role[role]
        )

    def test_navy_and_open_ships_are_listed_apart(self):
        doctrine, _ = make_typhoons()
        place(doctrine, "Loki", "support", variant="open")
        row = self.listed()
        self.assertEqual(
            ["Guardian", "Loki", "Nestor"],
            self.names(row["fittings"], "support"),
        )
        self.assertEqual(
            ["Augoror"], self.names(row["navy_fittings"], "support")
        )

    def test_without_a_navy_variant_there_is_one_list(self):
        make_typhoons(navy_variant=False)
        row = self.listed()
        self.assertNotIn("navy_fittings", row)
        self.assertIn("Augoror", self.names(row["fittings"], "support"))
