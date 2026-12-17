"""The Intel tribe seed and its "post intel tasks" toggle."""

from importlib import import_module

from django.apps import apps
from django.test import Client

from app.test import TestCase
from app.testing import make_token
from tribes.models import Tribe, TribeGroup, TribeGroupChief
from tribes.tests.publishing_fixtures import make_tribe_group, make_user


class IntelTribeTests(TestCase):
    def setUp(self):
        super().setUp()
        self.chief = make_user("chief")

    def publishing(self, method, group, data=None):
        TribeGroupChief.objects.get_or_create(
            tribe_group=group, region="US", user=self.chief
        )
        kwargs = {
            "HTTP_AUTHORIZATION": f"Bearer {make_token(self.chief)}",
        }
        if data is not None:
            kwargs["data"] = data
            kwargs["content_type"] = "application/json"
        return getattr(Client(), method)(
            f"/api/tribes/groups/{group.pk}/publishing", **kwargs
        )

    def test_intel_tribe_seeded(self):
        group = TribeGroup.objects.get(code="intel.scouts")
        # Migration 0062 folds Intel's Scouts into Support as Recon.
        self.assertEqual(group.name, "Recon")
        self.assertEqual(group.tribe.slug, "support")
        self.assertIs(group.intel_task_alerts, False)

    def test_toggle_only_for_intel_group(self):
        scouts = TribeGroup.objects.get(code="intel.scouts")
        response = self.publishing(
            "patch", scouts, {"intel_task_alerts": True}
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["intel_task_alerts"])
        self.assertTrue(response.json()["intel_task_alerts_available"])
        scouts.refresh_from_db()
        self.assertTrue(scouts.intel_task_alerts)

        other = make_tribe_group()
        self.assertFalse(
            self.publishing("get", other).json()["intel_task_alerts_available"]
        )
        response = self.publishing("patch", other, {"intel_task_alerts": True})
        self.assertEqual(response.status_code, 400, response.content)
        other.refresh_from_db()
        self.assertFalse(other.intel_task_alerts)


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
