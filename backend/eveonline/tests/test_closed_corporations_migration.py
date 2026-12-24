"""Migration 0140 closes two corporations and gives a third its hours."""

from importlib import import_module

from django.apps import apps
from django.test import TestCase

from eveonline.models import EveCorporation

migration = import_module("eveonline.migrations.0140_closed_corporations")


class ClosedCorporationsTests(TestCase):
    def _corporation(self, corporation_id, **fields):
        return EveCorporation.objects.create(
            corporation_id=corporation_id, name=str(corporation_id), **fields
        )

    def test_closes_only_the_two_and_sets_blank_timezones(self):
        closed = [self._corporation(pk) for pk in migration.CLOSED]
        wizards = self._corporation(migration.WIZARDS_AND_WARLOCKS)
        migration.forwards(apps, None)
        for corporation in [*closed, wizards]:
            corporation.refresh_from_db()
        self.assertEqual(
            [False, False], [c.recruitment_active for c in closed]
        )
        self.assertTrue(wizards.recruitment_active)
        self.assertEqual("EUTZ (17:00 - 00:00)", wizards.timezones)

    def test_keeps_timezones_somebody_set(self):
        wizards = self._corporation(
            migration.WIZARDS_AND_WARLOCKS, timezones="USTZ"
        )
        migration.forwards(apps, None)
        wizards.refresh_from_db()
        self.assertEqual("USTZ", wizards.timezones)
