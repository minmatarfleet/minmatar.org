"""The Support tribe seed (migration 0063) and its coming-soon groups."""

from importlib import import_module

from django.apps import apps

from app.test import TestCase
from tribes.models import Tribe, TribeGroup
from tribes.reports.registry import get_binding

seed = import_module("tribes.migrations.0063_support_tribe")

SUPPORT_CODES = ("intel.scouts", "support.diplomacy", "support.structures")


class SupportTribeSeedTests(TestCase):
    def test_fresh_database_matches_production_layout(self):
        support = Tribe.objects.get(slug="support")
        self.assertEqual(support.name, "Support")
        self.assertTrue(support.description)
        names = {
            g.code: g.name for g in TribeGroup.objects.filter(tribe=support)
        }
        self.assertEqual(names["intel.scouts"], "Recon")
        self.assertEqual(names["support.diplomacy"], "Diplomacy")
        self.assertEqual(names["support.structures"], "Structures")
        for code in SUPPORT_CODES:
            with self.subTest(code=code):
                self.assertTrue(TribeGroup.objects.get(code=code).description)
        self.assertFalse(Tribe.objects.get(slug="intel").is_active)

    def test_moves_readiness_in_and_archives_only_emptied_tribes(self):
        support = Tribe.objects.get(slug="support")
        combat = Tribe.objects.create(slug="combat", name="Combat")
        readiness = TribeGroup.objects.create(
            tribe=combat, name="Readiness", code="pulse.readiness"
        )
        TribeGroup.objects.create(
            tribe=combat, name="Dreads", code="capitals.dreads"
        )

        seed.create_support_tribe(apps, None)

        readiness.refresh_from_db()
        combat.refresh_from_db()
        self.assertEqual(readiness.tribe_id, support.pk)
        self.assertTrue(combat.is_active)

    def test_keeps_what_chiefs_wrote_and_runs_twice(self):
        recon = TribeGroup.objects.get(code="intel.scouts")
        recon.name = "Eyes"
        recon.description = "Our own words."
        recon.save()
        support = Tribe.objects.get(slug="support")
        support.description = "Chief's lede."
        support.save()

        seed.create_support_tribe(apps, None)
        seed.create_support_tribe(apps, None)

        recon.refresh_from_db()
        support.refresh_from_db()
        self.assertEqual(recon.name, "Eyes")
        self.assertEqual(recon.description, "Our own words.")
        self.assertEqual(support.description, "Chief's lede.")
        self.assertEqual(Tribe.objects.filter(slug="support").count(), 1)
        for code in SUPPORT_CODES:
            self.assertEqual(TribeGroup.objects.filter(code=code).count(), 1)

    def test_support_groups_are_coming_soon(self):
        for code in SUPPORT_CODES:
            with self.subTest(code=code):
                binding = get_binding(code)
                self.assertIsNotNone(binding)
                self.assertTrue(binding.manual)
