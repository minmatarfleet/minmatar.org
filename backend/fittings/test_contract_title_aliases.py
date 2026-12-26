"""0058 makes the contract titles sellers use count for the fit they mean."""

import importlib
from types import SimpleNamespace

from django.apps import apps
from django.db import connection
from django.test import TestCase

from fittings.models import EveFitting, EveFittingHistory
from market.helpers.contracts import fitting_cache, get_fitting_for_contract

migration = importlib.import_module(
    "fittings.migrations.0058_contract_title_aliases"
)


class ContractTitleAliasesTests(TestCase):
    def setUp(self):
        fitting_cache.clear()
        self.addCleanup(fitting_cache.clear)

    def fitting(self, name, hull, aliases=""):
        return EveFitting.objects.create(
            name=name,
            ship_id=1,
            eft_format=f"[{hull}, {name}]",
            description="",
            aliases=aliases,
        )

    def run_migration(self):
        return migration.forwards(apps, SimpleNamespace(connection=connection))

    def test_each_title_finds_its_fit(self):
        fits = {
            name: self.fitting(name, hull)
            for name, hull, _ in migration.TITLES
        }
        self.assertIsNone(get_fitting_for_contract("[FL33T] Sac"))
        self.assertEqual(self.run_migration(), len(migration.TITLES))
        for name, _, titles in migration.TITLES:
            for title in titles:
                with self.subTest(title=title):
                    self.assertEqual(
                        get_fitting_for_contract(title), fits[name]
                    )

    def test_old_aliases_stay_and_history_keeps_what_was_there(self):
        old = "[FL33T] Provi Sacrilege"
        sac = self.fitting("[FL33T] HML Sacrilege", "Sacrilege", old)
        self.assertEqual(self.run_migration(), 1)
        sac.refresh_from_db()
        self.assertEqual(sac.aliases, f"{old}, [FL33T] Sacrilege, [FL33T] Sac")
        self.assertEqual(
            EveFittingHistory.objects.get(fitting=sac).aliases, old
        )

    def test_a_second_run_and_another_hull_change_nothing(self):
        self.fitting("[FL33T] AOE Nestor", "Nestor")
        other = self.fitting("[FL33T] 3X Damnation", "Vulture")
        self.assertEqual(self.run_migration(), 1)
        self.assertEqual(self.run_migration(), 0)
        other.refresh_from_db()
        self.assertEqual(other.aliases, "")

    def test_titles_we_are_not_sure_of_still_count_for_nothing(self):
        for name, hull, _ in migration.TITLES:
            self.fitting(name, hull)
        self.fitting("[FL33T] Heretic", "Heretic")
        self.fitting("[FL33T] 0X Pontifex", "Pontifex")
        self.run_migration()
        for title in ("[FL33T] Heretic RC", "[FL33T] 0x Pontifex RC"):
            with self.subTest(title=title):
                self.assertIsNone(get_fitting_for_contract(title))
