"""Drop the intel task tables.

0006 took them out of Django's state one release earlier, so no running
container reads them any more (docs/architecture/deploys.md). They were empty
in production. The state has no models left to hand DeleteModel, so this drops
them directly, and only the ones that exist. Going back creates them again,
empty.

Also removes the beat entry of the 15-minute lapse run: beat keeps the row
and kept sending the task after #3900 removed it."""

from django.db import migrations
from django.db.migrations.loader import MigrationLoader

# Deliveries point at tasks, so they go first.
TABLES = ("intel_inteltaskdelivery", "intel_inteltaskpost", "intel_inteltask")


def drop_tables(apps, schema_editor):
    connection = schema_editor.connection
    with connection.cursor() as cursor:
        existing = connection.introspection.table_names(cursor)
    for table in TABLES:
        if table in existing:
            schema_editor.execute(
                f"DROP TABLE {schema_editor.quote_name(table)}"
            )


def create_tables(apps, schema_editor):
    """As 0005 left them. The state here no longer has the models."""
    old = (
        MigrationLoader(schema_editor.connection)
        .project_state(("intel", "0005_intel_tasks"))
        .apps
    )
    for model in ("IntelTask", "IntelTaskPost", "IntelTaskDelivery"):
        schema_editor.create_model(old.get_model("intel", model))


def remove_lapse_run(apps, schema_editor):
    apps.get_model("django_celery_beat", "PeriodicTask").objects.filter(
        task="intel.tasks.lapse_intel_tasks"
    ).delete()


class Migration(migrations.Migration):

    # MySQL cannot run DDL inside a transaction (nor roll it back).
    atomic = False

    dependencies = [
        ("intel", "0006_forget_intel_tasks"),
        ("django_celery_beat", "0019_alter_periodictasks_options"),
    ]

    operations = [
        migrations.RunPython(remove_lapse_run, migrations.RunPython.noop),
        migrations.RunPython(drop_tables, create_tables),
    ]
