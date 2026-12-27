from datetime import timedelta

from django.test import SimpleTestCase

from structures.models import EveStructureTimer
from structures.repair_window import (
    LONGEST_REPAIR,
    UPWELL_TYPES,
    repair_known,
    repair_window,
)


class RepairWindowTest(SimpleTestCase):
    def test_upwell_repairs_15_minutes_after_armor_and_30_after_hull(self):
        self.assertEqual(
            timedelta(minutes=15), repair_window("fortizar", "armor")
        )
        self.assertEqual(
            timedelta(minutes=30), repair_window("astrahus", "hull")
        )
        self.assertEqual(
            timedelta(minutes=15), repair_window("raitaru", "anchoring")
        )

    def test_a_skyhook_repairs_after_fifteen_minutes(self):
        for state in ("armor", "hull"):
            self.assertEqual(
                timedelta(minutes=15), repair_window("orbital_skyhook", state)
            )

    def test_other_types_stay_an_hour(self):
        for structure_type in (
            "player_owned_customs_office",
            "player_owned_starbase",
            "mercenary_den",
        ):
            self.assertEqual(
                timedelta(hours=1), repair_window(structure_type, "hull")
            )

    def test_only_confirmed_windows_are_known(self):
        self.assertTrue(repair_known("fortizar", "armor"))
        self.assertTrue(repair_known("orbital_skyhook", "unanchoring"))
        self.assertTrue(repair_known("orbital_skyhook", "armor"))
        self.assertFalse(repair_known("player_owned_customs_office", "armor"))
        self.assertFalse(repair_known("mercenary_den", "hull"))

    def test_unanchoring_leaves_nothing_to_shoot(self):
        self.assertEqual(
            timedelta(0), repair_window("keepstar", "unanchoring")
        )
        self.assertEqual(
            timedelta(0), repair_window("orbital_skyhook", "unanchoring")
        )

    def test_every_type_is_known_and_within_the_longest_window(self):
        types = {value for value, _ in EveStructureTimer.type_choices}
        self.assertLessEqual(UPWELL_TYPES, types)
        for structure_type in types:
            for state, _ in EveStructureTimer.state_choices:
                self.assertLessEqual(
                    repair_window(structure_type, state), LONGEST_REPAIR
                )
