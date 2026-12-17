"""One intel task per system in a constellation."""

from unittest.mock import patch

from intel.models import IntelTask
from intel.services import fixtures
from intel.tests.test_task_rules import AMAMAKE, TaskTestCase

VARD = 30002538


class ConstellationTaskTests(TaskTestCase):
    def setUp(self):
        super().setUp()
        patcher = patch.object(
            fixtures,
            "load_constellations",
            return_value={"Hed": [AMAMAKE, VARD]},
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_one_task_per_system_in_one_batch(self):
        made = self.create(system_names=[], constellation=" hed ")

        self.assertEqual(
            [task.solar_system_id for task in made], [AMAMAKE, VARD]
        )
        self.assertTrue(made[0].batch)
        self.assertEqual(made[0].batch, made[1].batch)

    def test_replaces_system_names(self):
        made = self.create(system_names=["Jita"], constellation="Hed")

        self.assertEqual(len(made), 2)

    def test_unknown_constellation_creates_nothing(self):
        message = self.assert_error(400, self.create, constellation="Nowhere")

        self.assertEqual(message, "We don't know that constellation.")
        self.assertFalse(IntelTask.objects.exists())

    def test_structure_check_takes_no_constellation(self):
        message = self.assert_error(
            400,
            self.create,
            kind="check_structure",
            system_names=[],
            constellation="Hed",
        )

        self.assertEqual(message, "The structure already names the system.")


class ConstellationFixtureTests(TaskTestCase):
    def test_lists_exactly_the_systems_of_the_intel_map(self):
        listed = [
            system_id
            for system_ids in fixtures.load_constellations().values()
            for system_id in system_ids
        ]

        self.assertCountEqual(
            listed, [int(key) for key in fixtures.load_map()["systems"]]
        )

    def test_name_lookup_ignores_case(self):
        names = fixtures.constellation_systems("HED")

        self.assertIn("Amamake", names)
        self.assertEqual(names, fixtures.constellation_systems("hed"))
        self.assertEqual(fixtures.constellation_systems("Nowhere"), [])
