"""Drop the table of corporation projects put toward campaigns, and the
campaign switch for their tab.

0057 took them out of Django's state one release earlier, so no running
container reads them any more (docs/architecture/deploys.md). The table was
empty in production. The state no longer has them, so this works from the
state before 0057, and only on what exists: MySQL can't roll DDL back, and a
second run has to get past what the first one dropped."""

from django.db import migrations
from django.db.migrations.loader import MigrationLoader


def _old(schema_editor, model):
    return (
        MigrationLoader(schema_editor.connection)
        .project_state(("campaigns", "0056_rename_campaign_awards"))
        .apps.get_model("campaigns", model)
    )


def drop(apps, schema_editor):
    connection = schema_editor.connection
    link = _old(schema_editor, "CampaignProject")
    campaign = _old(schema_editor, "Campaign")
    with connection.cursor() as cursor:
        tables = connection.introspection.table_names(cursor)
        columns = [
            column.name
            for column in connection.introspection.get_table_description(
                cursor, campaign._meta.db_table
            )
        ]
    if link._meta.db_table in tables:
        schema_editor.delete_model(link)
    if "projects_enabled" in columns:
        schema_editor.remove_field(
            campaign, campaign._meta.get_field("projects_enabled")
        )


def create(apps, schema_editor):
    """Empty, and every campaign's switch on."""
    schema_editor.create_model(_old(schema_editor, "CampaignProject"))
    campaign = _old(schema_editor, "Campaign")
    schema_editor.add_field(
        campaign, campaign._meta.get_field("projects_enabled")
    )


class Migration(migrations.Migration):

    # MySQL cannot run DDL inside a transaction (nor roll it back).
    atomic = False

    dependencies = [("campaigns", "0057_forget_corporation_projects")]

    operations = [migrations.RunPython(drop, create)]
