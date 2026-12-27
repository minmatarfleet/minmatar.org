"""Take corporation projects out of the campaigns' state.

The table and the column stay until the next release: the containers of the
last one keep running for a while after this has run
(docs/architecture/deploys.md). The column gets a database default, because
new code no longer sends a value for it."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("campaigns", "0056_rename_campaign_awards"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.AlterField(
                    model_name="campaign",
                    name="projects_enabled",
                    field=models.BooleanField(
                        db_default=True,
                        default=True,
                        help_text="The Projects tab.",
                    ),
                ),
            ],
            state_operations=[
                migrations.DeleteModel(name="CampaignProject"),
                migrations.RemoveField(
                    model_name="campaign", name="projects_enabled"
                ),
            ],
        ),
    ]
