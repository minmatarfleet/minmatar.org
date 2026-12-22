"""0054 puts back two modules 0046 replaced, for the CPU they save."""

import importlib
from types import SimpleNamespace

from django.apps import apps
from django.db import connection
from django.test import TestCase

from fittings.models import EveFitting, EveFittingHistory, EveFittingRefit

migration = importlib.import_module(
    "fittings.migrations.0054_modules_that_fit_the_pilots"
)
FAINT = "Faint Epsilon Scoped Warp Scrambler"


class ModulesThatFitThePilotsTests(TestCase):
    def fitting(self, name, hull, *modules):
        eft = "\r\n".join([f"[{hull}, {name}]", "", *modules])
        return EveFitting.objects.create(
            name=name, ship_id=1, eft_format=eft, description=""
        )

    def run_migration(self):
        return migration.forwards(apps, SimpleNamespace(connection=connection))

    def lines(self, row):
        row.refresh_from_db()
        return row.eft_format.split("\r\n")

    def test_the_faint_scrambler_is_back_and_the_history_keeps_the_other(self):
        fits = [
            self.fitting(name, hull, "Warp Scrambler II")
            for name, hull in migration.FITS
        ]
        run = self.run_migration()
        self.assertEqual(run.applied, 8)
        for fit in fits:
            self.assertEqual(self.lines(fit)[2:], [FAINT])
            old = EveFittingHistory.objects.get(fitting=fit)
            self.assertIn("Warp Scrambler II", old.eft_format)

    def test_the_typhoons_refits_change_with_a_new_version(self):
        base = self.fitting("[FL33T] Torpedo Typhoon", "Typhoon", FAINT)
        version = base.latest_version
        refits = [
            EveFittingRefit.objects.create(
                base_fitting=base,
                name=name,
                eft_format=f"[Typhoon, {name}]\r\n\r\nWarp Scrambler II",
            )
            for name in migration.TYPHOON_REFITS
        ]
        self.run_migration()
        for refit in refits:
            self.assertEqual(self.lines(refit)[2:], [FAINT])
        base.refresh_from_db()
        self.assertNotEqual(base.latest_version, version)

    def test_the_thrasher_fleet_issue_keeps_its_scrambler(self):
        fit = self.fitting(
            "[NVY] AC Thrasher Fleet Issue",
            "Thrasher Fleet Issue",
            "X5 Enduring Stasis Webifier",
            "Warp Scrambler II",
        )
        self.run_migration()
        self.assertEqual(
            self.lines(fit)[2:],
            ["Fleeting Compact Stasis Webifier", "Warp Scrambler II"],
        )

    def test_other_fits_a_spare_in_cargo_and_a_second_run_change_nothing(self):
        heretic = self.fitting(
            "[FL33T] Heretic", "Heretic", "Warp Scrambler II"
        )
        maller = self.fitting(
            "[FL33T] Tackle Maller",
            "Maller",
            "Warp Scrambler II",
            "",
            "Warp Scrambler II x1",
        )
        self.run_migration()
        self.assertEqual(self.lines(heretic)[2:], ["Warp Scrambler II"])
        after = [FAINT, "", "Warp Scrambler II x1"]
        self.assertEqual(self.lines(maller)[2:], after)
        self.assertEqual(self.run_migration().applied, 0)
        self.assertEqual(self.lines(maller)[2:], after)
