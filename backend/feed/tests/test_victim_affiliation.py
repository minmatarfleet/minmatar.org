"""FeedKillmail keeps the victim's corporation, alliance and faction in
columns, so readers that scan many mails don't extract them from JSON."""

from __future__ import annotations

import importlib
from types import SimpleNamespace
from unittest.mock import Mock, patch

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
        _mail(
            4,
            {
                "corporation_id": 98000003,
                "alliance_id": None,
                "faction_id": None,
            },
        )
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

    def test_migration_skips_columns_a_failed_run_already_added(self):
        """Production added the columns, then failed the backfill: a rerun
        must not stop on "Duplicate column name"."""
        migration = importlib.import_module(
            "feed.migrations.0022_feedkillmail_victim_affiliation"
        )
        editor = SimpleNamespace(connection=connection, add_field=Mock())

        migration.add_missing_columns(apps, editor)

        editor.add_field.assert_not_called()

    def test_migration_adds_only_the_missing_columns(self):
        migration = importlib.import_module(
            "feed.migrations.0022_feedkillmail_victim_affiliation"
        )
        editor = SimpleNamespace(connection=connection, add_field=Mock())
        present = {"id", "victim_corporation_id", "victim_alliance_id"}

        with patch.object(
            migration, "_existing_columns", return_value=present
        ):
            migration.add_missing_columns(apps, editor)

        self.assertEqual(
            [call.args[1].name for call in editor.add_field.call_args_list],
            ["victim_faction_id"],
        )
