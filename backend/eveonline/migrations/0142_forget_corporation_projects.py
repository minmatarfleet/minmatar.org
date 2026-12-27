"""Take corporation projects out of Django's state, and their sync out of
beat, which keeps the row (and sends the task) after the code is gone.

The tables stay until the next release: the containers of the last one keep
running for a while after this has run (docs/architecture/deploys.md)."""

from django.db import migrations


def remove_sync(apps, schema_editor):
    apps.get_model("django_celery_beat", "PeriodicTask").objects.filter(
        task="eveonline.tasks.corporations.sync_corporations_projects"
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("eveonline", "0141_corporation_discord_invite"),
        # Its model points at the project.
        ("campaigns", "0057_forget_corporation_projects"),
        ("django_celery_beat", "0019_alter_periodictasks_options"),
    ]

    operations = [
        migrations.RunPython(remove_sync, migrations.RunPython.noop),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.DeleteModel(
                    name="EveCorporationProjectContributor"
                ),
                migrations.DeleteModel(name="EveCorporationProject"),
            ],
        ),
    ]
