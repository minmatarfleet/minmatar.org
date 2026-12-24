"""The Intel tribe seed."""

from importlib import import_module

from django.apps import apps

from app.test import TestCase
from tribes.models import Tribe, TribeGroup


class IntelTribeTests(TestCase):
    def test_intel_tribe_seeded(self):
        group = TribeGroup.objects.get(code="intel.scouts")
        # Migration 0062 folds Intel's Scouts into Support as Recon.
        self.assertEqual(group.name, "Recon")
        self.assertEqual(group.tribe.slug, "support")


class IntelTribeSeedTests(TestCase):
    def test_seed_adopts_an_existing_tribe_and_group_by_name(self):
        Tribe.objects.filter(slug="intel").delete()
        # Migration 0062 moved the seeded group into Support.
        TribeGroup.objects.filter(code="intel.scouts").delete()
        tribe = Tribe.objects.create(name="intel", slug="intelligence")
        group = TribeGroup.objects.create(
            tribe=tribe, name="scouts", code="intelligence.scouts"
        )

        seed = import_module("tribes.migrations.0061_intel_tribe")
        seed.create_intel_tribe(apps, None)

        group.refresh_from_db()
        self.assertEqual(group.code, "intel.scouts")
        self.assertEqual(Tribe.objects.filter(name__iexact="intel").count(), 1)
        self.assertEqual(tribe.groups.count(), 1)
