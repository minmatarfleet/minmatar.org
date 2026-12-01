"""0027 keeps one active Metenox per moon before the unique constraint."""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, tag


@tag("migration")
class MetenoxMoonUniqueMigrationTest(TransactionTestCase):
    def test_keeps_the_most_recently_confirmed_drill(self):
        executor = MigrationExecutor(connection)
        migrate_from = [("structures", "0026_evestructure_moon")]
        migrate_to = [("structures", "0027_unique_metenox_per_moon")]

        executor.migrate(migrate_from)
        apps = executor.loader.project_state(migrate_from).apps
        EveStructure = apps.get_model("structures", "EveStructure")
        EveMoon = apps.get_model("moons", "EveMoon")

        moon = EveMoon.objects.create(system="Amamake", planet="I", moon=1)
        older_id = -1_000_000_000_000_001
        newer_id = -1_000_000_000_000_002
        older = EveStructure.objects.create(
            id=older_id,
            system_id=30002537,
            system_name="Amamake",
            type_id=81826,
            type_name="Metenox Moon Drill",
            name="Older",
            moon_id=moon.id,
            visibility="alliance",
            source="reported",
        )
        newer = EveStructure.objects.create(
            id=newer_id,
            system_id=30002537,
            system_name="Amamake",
            type_id=81826,
            type_name="Metenox Moon Drill",
            name="Newer",
            moon_id=moon.id,
            visibility="alliance",
            source="reported",
        )
        EveStructure.objects.filter(pk=older.pk).update(
            last_confirmed_at="2020-01-01T00:00:00Z"
        )
        EveStructure.objects.filter(pk=newer.pk).update(
            last_confirmed_at="2021-01-01T00:00:00Z"
        )

        executor.loader.build_graph()
        executor.migrate(migrate_to)

        after = executor.loader.project_state(migrate_to).apps
        Structure = after.get_model("structures", "EveStructure")
        linked = Structure.objects.filter(
            moon_id=moon.id, deleted__isnull=True
        )
        self.assertEqual(linked.count(), 1)
        self.assertEqual(linked.get().pk, newer_id)
        self.assertIsNone(Structure.objects.get(pk=older_id).moon_id)
