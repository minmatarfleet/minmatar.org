"""Take the "Post intel tasks" switch out of Django's state. The column has a
database default and is dropped in the next release
(docs/architecture/deploys.md)."""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("tribes", "0066_any_number_of_chiefs"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RemoveField(
                    model_name="tribegroup", name="intel_task_alerts"
                ),
            ],
        ),
    ]
