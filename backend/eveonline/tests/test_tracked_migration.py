"""0132 adds EveCorporation.tracked: every corporation already stored stays
tracked, so nothing the site syncs, lists or shows changes on deploy."""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, tag

BEFORE = [("eveonline", "0131_corporation_contract_issuer_name")]
AFTER = [("eveonline", "0132_evecorporation_tracked")]


@tag("migration")
class EveCorporationTrackedMigrationTest(TransactionTestCase):
    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_existing_corporations_are_tracked(self):
        executor = MigrationExecutor(connection)
        executor.migrate(BEFORE)
        old = executor.loader.project_state(BEFORE).apps.get_model(
            "eveonline", "EveCorporation"
        )
        old.objects.create(corporation_id=98000001, name="Ours")
        old.objects.create(corporation_id=98000002, name="")

        executor.loader.build_graph()
        executor.migrate(AFTER)

        new = executor.loader.project_state(AFTER).apps.get_model(
            "eveonline", "EveCorporation"
        )
        self.assertEqual(
            {98000001: True, 98000002: True},
            dict(new.objects.values_list("corporation_id", "tracked")),
        )
        # Code that predates the column inserts without it (db_default).
        old_style = old.objects.create(corporation_id=98000003, name="Late")
        self.assertTrue(new.objects.get(pk=old_style.pk).tracked)
