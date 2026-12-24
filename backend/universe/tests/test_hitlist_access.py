"""Who marks targets and records conditions, and the old intel tasks being
gone."""

from unittest.mock import patch

from django.db import connection
from django.test import Client, SimpleTestCase

from app.test import TestCase
from groups.features.registry import FEATURE_DEFINITIONS
from universe.access import can_mark_targets, can_record_condition


class HitlistAccessTests(SimpleTestCase):
    def allowed(self, *features):
        with patch(
            "universe.access.can_use_feature",
            lambda user, feature: feature in features,
        ):
            return can_mark_targets(None), can_record_condition(None)

    def test_recon_records_but_does_not_mark(self):
        self.assertEqual(self.allowed("intel.tasks"), (False, True))

    def test_commanders_mark_and_record(self):
        for feature in ("intel.tasks.manage", "fleets.manage_any"):
            with self.subTest(feature):
                self.assertEqual(self.allowed(feature), (True, True))

    def test_everyone_else_does_neither(self):
        self.assertEqual(self.allowed("structures.view"), (False, False))


class IntelTasksGoneTests(SimpleTestCase):
    def test_the_old_api_is_gone(self):
        self.assertEqual(Client().get("/api/intel/tasks").status_code, 404)

    def test_the_old_permission_no_longer_makes_a_scout(self):
        self.assertFalse(FEATURE_DEFINITIONS["intel.tasks"].legacy_permission)


class IntelTaskTablesGoneTests(TestCase):
    def test_no_table_or_column_is_left(self):
        with connection.cursor() as cursor:
            tables = connection.introspection.table_names(cursor)
            columns = connection.introspection.get_table_description(
                cursor, "tribes_tribegroup"
            )
        self.assertEqual(
            [name for name in tables if name.startswith("intel_inteltask")], []
        )
        self.assertNotIn("intel_task_alerts", {row.name for row in columns})
