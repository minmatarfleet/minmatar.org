"""0055 gives two logistics fits a module that needs less power grid."""

import importlib
from types import SimpleNamespace

from django.apps import apps
from django.db import connection
from django.test import TestCase

from fittings.models import EveFitting, EveFittingHistory

migration = importlib.import_module(
    "fittings.migrations.0055_less_power_grid_for_logi"
)


class LessPowerGridForLogiTests(TestCase):
    def fitting(self, name, hull, *modules):
        eft = "\r\n".join([f"[{hull}, {name}]", "", *modules])
        return EveFitting.objects.create(
            name=name, ship_id=1, eft_format=eft, description=""
        )

    def run_migration(self):
        return migration.forwards(apps, SimpleNamespace(connection=connection))

    def modules(self, fit):
        fit.refresh_from_db()
        return fit.eft_format.split("\r\n")[2:]

    def test_both_fits_change_and_the_history_keeps_the_old_module(self):
        fits = [
            (self.fitting(name, hull, old), old, new)
            for name, hull, old, new in migration.SWAPS
        ]
        self.assertEqual(self.run_migration().applied, 2)
        for fit, old, new in fits:
            self.assertEqual(self.modules(fit), [new])
            before = EveFittingHistory.objects.get(fitting=fit)
            self.assertIn(old, before.eft_format)

    def test_other_fits_and_a_second_run_change_nothing(self):
        mwd = "50MN Cold-Gas Enduring Microwarpdrive"
        basilisk = self.fitting("[FL33T] 50mn Basilisk", "Basilisk", mwd)
        self.fitting("[FL33T] 50mn Osprey", "Osprey", mwd)
        self.assertEqual(self.run_migration().applied, 1)
        self.assertEqual(self.modules(basilisk), [mwd])
        self.assertEqual(self.run_migration().applied, 0)
