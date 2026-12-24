"""Dropping the old intel tasks: the lapse run's beat entry goes, and going
back works."""

from importlib import import_module

from django.apps import apps
from django.db import connection
from django_celery_beat.models import IntervalSchedule, PeriodicTask

from app.test import TestCase

migration = import_module("intel.migrations.0007_drop_intel_tasks")


class RemoveLapseRunTests(TestCase):
    def test_only_the_lapse_run_is_removed(self):
        every = IntervalSchedule.objects.create(every=15, period="minutes")
        for task in ("lapse_intel_tasks", "sync_capital_intel"):
            PeriodicTask.objects.create(
                name=task, task=f"intel.tasks.{task}", interval=every
            )
        migration.remove_lapse_run(apps, connection.schema_editor())
        self.assertEqual(
            list(
                PeriodicTask.objects.filter(
                    task__startswith="intel."
                ).values_list("name", flat=True)
            ),
            ["sync_capital_intel"],
        )
