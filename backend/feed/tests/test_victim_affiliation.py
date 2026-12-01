"""FeedKillmail keeps the victim's corporation, alliance and faction in
columns, so readers that scan many mails don't extract them from JSON."""

from __future__ import annotations

import importlib
from types import SimpleNamespace

from django.apps import apps
from django.db import connection
from django.test import TestCase
from django.utils import timezone

from feed.models import FeedKillmail

VICTIM = {
    "corporation_id": 98000001,
    "alliance_id": 99000001,
    "faction_id": 500002,
}


def _mail(killmail_id: int, victim: dict) -> FeedKillmail:
    return FeedKillmail.objects.create(
        killmail_id=killmail_id,
        hash=f"h{killmail_id}",
        killmail_time=timezone.now(),
        solar_system_id=30002537,
        raw_killmail={"victim": victim},
    )


class VictimAffiliationTestCase(TestCase):
    def test_save_copies_the_victim_from_the_raw_killmail(self):
        mail = _mail(1, VICTIM)
        mail.refresh_from_db()

        self.assertEqual(
            (
                mail.victim_corporation_id,
                mail.victim_alliance_id,
                mail.victim_faction_id,
            ),
            (98000001, 99000001, 500002),
        )

    def test_saving_new_raw_killmail_fields_updates_the_columns(self):
        mail = _mail(2, VICTIM)
        mail.raw_killmail = {"victim": {"corporation_id": 98000002}}
        mail.save(update_fields=["raw_killmail"])
        mail.refresh_from_db()

        self.assertEqual(
            (mail.victim_corporation_id, mail.victim_alliance_id),
            (98000002, None),
        )

    def test_migration_backfills_existing_mails(self):
        _mail(3, VICTIM)
        _mail(4, {"corporation_id": 98000003, "faction_id": None})
        # Rows written before the columns existed.
        FeedKillmail.objects.update(
            victim_corporation_id=None,
            victim_alliance_id=None,
            victim_faction_id=None,
        )
        migration = importlib.import_module(
            "feed.migrations.0022_feedkillmail_victim_affiliation"
        )

        migration.copy_victim_affiliation(
            apps, SimpleNamespace(connection=connection)
        )

        self.assertEqual(
            sorted(
                FeedKillmail.objects.values_list(
                    "killmail_id",
                    "victim_corporation_id",
                    "victim_alliance_id",
                    "victim_faction_id",
                )
            ),
            [
                (3, 98000001, 99000001, 500002),
                (4, 98000003, None, None),
            ],
        )

    def test_migration_drops_columns_left_by_a_failed_run(self):
        # The first production run added the columns, then failed in the
        # fill; MariaDB kept the columns but not the migration record.
        migration = importlib.import_module(
            "feed.migrations.0022_feedkillmail_victim_affiliation"
        )
        table = FeedKillmail._meta.db_table
        editor = SimpleNamespace(
            connection=connection,
            quote_name=connection.ops.quote_name,
            execute=lambda sql: connection.cursor().execute(sql),
        )

        def columns():
            with connection.cursor() as cursor:
                return {
                    column.name
                    for column in connection.introspection.get_table_description(
                        cursor, table
                    )
                }

        migration.drop_leftover_columns(apps, editor)
        # A database without the columns is left alone.
        migration.drop_leftover_columns(apps, editor)

        self.assertFalse(set(migration.COLUMNS) & columns())
