"""0046 applies the December 2026 doctrine and fitting overhaul."""

import importlib
import json
from types import SimpleNamespace

from django.apps import apps
from django.db import connection
from django.test import TestCase

from fittings.models import (
    EveDoctrine,
    EveDoctrineFitting,
    EveDoctrineHistory,
    EveFitting,
    EveFittingHistory,
    EveFittingRefit,
    EveFittingTag,
)
from fleets.helpers.refits import default_refit_label
from market.helpers import contracts

migration = importlib.import_module(
    "fittings.migrations.0046_doctrine_overhaul"
)

TYPHOON = """[Typhoon, {name}]

Damage Control II

500MN Cold-Gas Enduring Microwarpdrive
Fleeting Compact Stasis Webifier
Faint Epsilon Scoped Warp Scrambler

Torpedo Launcher II, Inferno Rage Torpedo


Warrior II x5


Navy Cap Booster 800 x12"""

VEXOR = """[Vexor Navy Issue, [NVY] 2Rep Blaster Vexor Navy Issue]

Damage Control II

50MN Cold-Gas Enduring Microwarpdrive


Acolyte II x5
Acolyte II x5
Hammerhead II x2


Nanite Repair Paste x50"""

MYRMIDON = """[Myrmidon, [FL33T] Pointrunner Myrmidon]

Damage Control II

Fleeting Compact Stasis Webifier
Faint Epsilon Scoped Warp Scrambler


Nanite Repair Paste x50
EMP S x1000"""

ARMAGEDDON = """[Armageddon, [FL33T] Armageddon]

Damage Control II

Heavy Infectious Scoped Energy Neutralizer
Heavy Infectious Scoped Energy Neutralizer


Navy Cap Booster 800 x28"""


class DoctrineOverhaulTests(TestCase):
    def setUp(self):
        # One line per change: keep them out of the test output.
        migration.logger.propagate = False
        self.addCleanup(setattr, migration.logger, "propagate", True)

    def fitting(self, name, hull, eft=None, description="", **kwargs):
        eft = eft or f"[{hull}, {name}]\n\nDamage Control II"
        return EveFitting.objects.create(
            name=name,
            ship_id=1,
            # Production stores EFTs with Windows line endings.
            eft_format=eft.replace("\n", "\r\n"),
            description=description,
            **kwargs,
        )

    def run_overhaul(self):
        return migration.apply_overhaul(
            apps, SimpleNamespace(connection=connection)
        )

    def lines(self, row):
        row.refresh_from_db()
        self.assertNotIn("\n", row.eft_format.replace("\r\n", ""))
        return row.eft_format.split("\r\n")

    def test_no_fits_changes_nothing(self):
        overhaul = self.run_overhaul()
        self.assertEqual((overhaul.applied, overhaul.skipped), (0, 0))

    def test_standard_modules_replace_fitted_ones_and_cargo_is_added(self):
        name = "[FL33T] Torpedo Typhoon"
        fit = self.fitting(name, "Typhoon", TYPHOON.format(name=name))
        old_version = fit.latest_version
        old_eft = fit.eft_format

        self.run_overhaul()

        lines = self.lines(fit)
        self.assertIn("500MN Quad LiF Restrained Microwarpdrive", lines)
        self.assertIn("Warp Scrambler II", lines)
        self.assertIn("X5 Enduring Stasis Webifier", lines)
        self.assertNotIn("Faint Epsilon Scoped Warp Scrambler", lines)
        self.assertEqual(lines[-4:][0], "Mobile Depot x1")
        self.assertNotEqual(fit.latest_version, old_version)
        history = EveFittingHistory.objects.get(fitting=fit)
        self.assertEqual(history.superseded_version_id, old_version)
        self.assertEqual(history.eft_format, old_eft)

    def test_refit_change_bumps_the_base_fits_version(self):
        base = "[FL33T] Torpedo Typhoon"
        # The base already has the new modules and cargo: only the refit
        # changes.
        fit = self.fitting(base, "Typhoon")
        name = "[FL33T] Torpedo Typhoon Omni MaxTank"
        refit = EveFittingRefit.objects.create(
            base_fitting=fit,
            name=name,
            eft_format=TYPHOON.format(name=name),
        )
        old_version = fit.latest_version

        self.run_overhaul()

        refit.refresh_from_db()
        self.assertIn("\nWarp Scrambler II\n", refit.eft_format)
        fit.refresh_from_db()
        self.assertNotEqual(fit.latest_version, old_version)
        self.assertEqual(EveFittingHistory.objects.count(), 1)

    def test_rename_keeps_the_old_name_as_an_alias(self):
        fit = self.fitting(
            "[NVY] 2Rep Blaster Vexor Navy Issue",
            "Vexor Navy Issue",
            VEXOR,
            aliases="[NVY] VNI",
        )
        self.run_overhaul()
        lines = self.lines(fit)
        self.assertEqual(fit.name, "[NVY] Blaster Vexor Navy Issue")
        self.assertEqual(
            lines[0], "[Vexor Navy Issue, [NVY] Blaster Vexor Navy Issue]"
        )
        self.assertEqual(
            fit.aliases, "[NVY] VNI, [NVY] 2Rep Blaster Vexor Navy Issue"
        )
        # Two stacks of the same drone became one.
        self.assertEqual(lines.count("Acolyte II x10"), 1)
        self.assertNotIn("Acolyte II x5", lines)

    def test_removed_cargo_line_and_cleared_description(self):
        myrmidon = self.fitting(
            "[FL33T] Pointrunner Myrmidon", "Myrmidon", MYRMIDON
        )
        magus = self.fitting(
            "[FL33T] 3X Magus",
            "Magus",
            description=(
                "Tanky boosher.   \r\n\r\nSwap Multispectrum Coating II for "
                "the Nanofiber Internal Structure II for use with the ER "
                "NOmen fleet."
            ),
        )
        self.run_overhaul()
        self.assertNotIn("EMP S x1000", self.lines(myrmidon))
        magus.refresh_from_db()
        self.assertEqual(magus.description, "Tanky boosher.")

    def test_tag_added_and_version_history_keeps_the_old_tags(self):
        fit = self.fitting("[FL33T] Pulse Apocalypse", "Apocalypse")
        EveFittingTag.objects.get_or_create(
            slug="new_player_friendly", defaults={"label": "New"}
        )
        self.run_overhaul()
        fit.refresh_from_db()
        self.assertEqual(fit.tag_slugs(), ["new_player_friendly"])
        self.assertEqual(EveFittingHistory.objects.get(fitting=fit).tags, [])

    def test_edited_by_hand_is_skipped(self):
        # Two heavy neuts instead of the five the change expects.
        fit = self.fitting("[FL33T] Armageddon", "Armageddon", ARMAGEDDON)
        with self.assertLogs(migration.logger, "WARNING") as logs:
            self.run_overhaul()
        lines = self.lines(fit)
        self.assertEqual(
            lines.count("Heavy Infectious Scoped Energy Neutralizer"), 2
        )
        self.assertIn("Navy Cap Booster 800 x26", lines)
        self.assertTrue(
            any("[FL33T] Armageddon: 2 of" in line for line in logs.output)
        )

    def test_wrong_hull_is_left_alone(self):
        fit = self.fitting("[FL33T] Guardian", "Augoror")
        self.run_overhaul()
        fit.refresh_from_db()
        self.assertEqual(fit.name, "[FL33T] Guardian")

    def _sacs(self):
        sacs = EveDoctrine.objects.create(
            name="Sacs", type="experimental", description=""
        )
        prober = self.fitting("[FL33T] Provi Prober Heretic", "Heretic")
        oneiros = self.fitting("[FL33T] Provi Oneiros", "Oneiros")
        self.fitting("[FL33T] Heretic", "Heretic")
        for fit in (prober, oneiros):
            EveDoctrineFitting.objects.create(
                doctrine=sacs, fitting=fit, role="support"
            )
        return sacs, prober, oneiros

    def test_doctrine_changes_write_one_history_row(self):
        sacs, prober, oneiros = self._sacs()
        old_version = sacs.latest_version
        self.run_overhaul()
        placed = {
            row.fitting.name: row.role
            for row in EveDoctrineFitting.objects.filter(doctrine=sacs)
        }
        self.assertEqual(
            placed,
            {"[FL33T] Heretic": "utility", "[FL33T] 50mn Oneiros": "support"},
        )
        history = EveDoctrineHistory.objects.get(doctrine=sacs)
        self.assertEqual(history.superseded_version_id, old_version)
        self.assertEqual(
            history.composition["support"], sorted([prober.pk, oneiros.pk])
        )
        sacs.refresh_from_db()
        self.assertNotEqual(sacs.latest_version, old_version)
        self.assertFalse(EveFitting.objects.filter(pk=prober.pk).exists())

    def test_renamed_fit_takes_the_deleted_fits_name(self):
        unused = self.fitting("[FL33T] 50mn Oneiros", "Oneiros")
        kept = self.fitting("[FL33T] Provi Oneiros", "Oneiros")
        self.run_overhaul()
        self.assertEqual(
            EveFitting.objects.get(name="[FL33T] 50mn Oneiros").pk, kept.pk
        )
        self.assertFalse(EveFitting.objects.filter(pk=unused.pk).exists())
        # Again: the fit that now has the name is the one we keep.
        self.run_overhaul()
        self.assertTrue(EveFitting.objects.filter(pk=kept.pk).exists())

    def test_contracts_match_the_live_fit_with_a_reused_name(self):
        self.fitting("[FL33T] 50mn Oneiros", "Oneiros")
        kept = self.fitting("[FL33T] Provi Oneiros", "Oneiros")
        self.run_overhaul()
        self.addCleanup(contracts.fitting_cache.clear)
        for title in ("[FL33T] 50mn Oneiros", "[FL33T] Provi Oneiros"):
            contracts.fitting_cache.clear()
            self.assertEqual(
                contracts.get_fitting_for_contract(title).pk, kept.pk
            )

    def test_refit_label_drops_the_renamed_fits_old_name(self):
        fit = self.fitting(
            "[FL33T] Tempest Fleet Issue", "Tempest Fleet Issue"
        )
        self.run_overhaul()
        fit.refresh_from_db()
        refit = SimpleNamespace(
            name="[FL33T] Tempest Fleet Issue 500mn Anti-Laser"
        )
        self.assertEqual(default_refit_label(fit, refit), "500mn Anti-Laser")

    def test_a_fit_still_in_a_doctrine_is_not_deleted(self):
        unused = self.fitting("[FL33T] 50mn Oneiros", "Oneiros")
        kept = self.fitting("[FL33T] Provi Oneiros", "Oneiros")
        other = EveDoctrine.objects.create(
            name="Other", type="strategic", description=""
        )
        EveDoctrineFitting.objects.create(
            doctrine=other, fitting=unused, role="support"
        )
        self.run_overhaul()
        self.assertTrue(EveFitting.objects.filter(pk=unused.pk).exists())
        kept.refresh_from_db()
        self.assertEqual(kept.name, "[FL33T] Provi Oneiros")

    def test_support_ships_join_their_doctrines(self):
        napocs = EveDoctrine.objects.create(
            name="Napocs", type="strategic", description=""
        )
        for name, hull in (
            ("[FL33T] AOE Nestor", "Nestor"),
            ("[FL33T] Kitsune", "Kitsune"),
            ("[FL33T] Griffin", "Griffin"),
            ("[FL33T] Cyno Rapier", "Rapier"),
            ("[FL33T] Cyno Pilgrim", "Pilgrim"),
        ):
            self.fitting(name, hull)
        self.run_overhaul()
        self.assertEqual(
            {
                row.fitting.name: row.role
                for row in EveDoctrineFitting.objects.filter(doctrine=napocs)
            },
            {
                "[FL33T] AOE Nestor": "primary",
                "[FL33T] Kitsune": "support",
                "[FL33T] Griffin": "secondary",
                "[FL33T] Cyno Rapier": "alts",
                "[FL33T] Cyno Pilgrim": "alts",
            },
        )

    def test_second_run_changes_nothing(self):
        name = "[FL33T] Torpedo Typhoon"
        self.fitting(name, "Typhoon", TYPHOON.format(name=name))
        self._sacs()
        self.run_overhaul()
        before = list(EveFitting.all_objects.order_by("pk").values())
        placed = list(EveDoctrineFitting.objects.order_by("pk").values())
        overhaul = self.run_overhaul()
        self.assertEqual(overhaul.applied, 0)
        self.assertEqual(
            list(EveFitting.all_objects.order_by("pk").values()), before
        )
        self.assertEqual(
            list(EveDoctrineFitting.objects.order_by("pk").values()), placed
        )

    def test_every_change_names_a_known_operation(self):
        changes = json.loads(migration.CHANGES_FILE.read_text("utf-8"))
        known = set(migration.EFT_OPS) | {
            "description_replace",
            "tag_add",
            "rename",
            "doctrine_add_fitting",
            "doctrine_remove_fitting",
            "fitting_delete",
        }
        self.assertEqual(len(changes), 163)
        self.assertLessEqual({change["op"] for change in changes}, known)
