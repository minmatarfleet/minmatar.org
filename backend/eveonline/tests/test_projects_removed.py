"""Corporation projects are gone (their beat entry too), and what the last
release may still send while it is being replaced is harmless."""

from importlib import import_module

from django.apps import apps
from django.db import connection
from django.test import Client
from django_celery_beat.models import IntervalSchedule, PeriodicTask

from app.test import TestCase
from campaigns.models import Campaign
from campaigns.tests.helpers import make_campaign
from eveonline.tasks.corporations import (
    sync_corporation_projects,
    sync_corporations_projects,
)

CORP_TASKS = "eveonline.tasks.corporations"


class ProjectsRemovedTestCase(TestCase):
    def test_only_the_projects_sync_leaves_beat(self):
        migration = import_module(
            "eveonline.migrations.0142_forget_corporation_projects"
        )
        every = IntervalSchedule.objects.create(every=30, period="minutes")
        for task in ("sync_corporations_projects", "update_corporations"):
            PeriodicTask.objects.create(
                name=task, task=f"{CORP_TASKS}.{task}", interval=every
            )
        migration.remove_sync(apps, connection.schema_editor())
        self.assertEqual(
            list(
                PeriodicTask.objects.filter(
                    task__startswith=CORP_TASKS
                ).values_list("name", flat=True)
            ),
            ["update_corporations"],
        )

    def test_runs_still_queued_do_nothing(self):
        # No network in tests: reaching ESI would fail here.
        self.assertIsNone(sync_corporations_projects())
        self.assertIsNone(sync_corporation_projects(98000001))

    def test_the_endpoints_are_gone(self):
        campaign = make_campaign()
        for url in (
            "/api/eveonline/corporations/corporations/98000001/projects",
            f"/api/campaigns/{campaign.slug}/projects",
        ):
            with self.subTest(url):
                self.assertEqual(Client().get(url).status_code, 404)

    def test_a_campaign_saves_without_the_old_switch(self):
        # The column is still in the database, and may not be null.
        campaign = make_campaign()
        self.assertNotIn("projects", campaign.features)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT projects_enabled FROM campaigns_campaign "
                "WHERE id = %s",
                [campaign.pk],
            )
            self.assertEqual(cursor.fetchone()[0], 1)
        self.assertTrue(Campaign.objects.filter(pk=campaign.pk).exists())
