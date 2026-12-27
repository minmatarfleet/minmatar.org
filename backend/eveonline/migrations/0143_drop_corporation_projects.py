"""Drop the corporation project tables: a copy of what ESI has, which the
site no longer reads.

0142 took them out of Django's state one release earlier, so no running
container reads them any more (docs/architecture/deploys.md). Going back
creates them again, empty."""

from django.db import migrations
from django.db.migrations.loader import MigrationLoader

# Contributors point at projects, so they go first.
TABLES = (
    "eveonline_evecorporationprojectcontributor",
    "eveonline_evecorporationproject",
)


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
    """As 0141 left them. The state here no longer has the models."""
    old = (
        MigrationLoader(schema_editor.connection)
        .project_state(("eveonline", "0141_corporation_discord_invite"))
        .apps
    )
    for model in ("EveCorporationProject", "EveCorporationProjectContributor"):
        schema_editor.create_model(old.get_model("eveonline", model))


class Migration(migrations.Migration):

    # MySQL cannot run DDL inside a transaction (nor roll it back).
    atomic = False

    dependencies = [
        ("eveonline", "0142_forget_corporation_projects"),
        # Its table points at the projects.
        ("campaigns", "0058_drop_corporation_projects"),
    ]

    operations = [migrations.RunPython(drop_tables, create_tables)]
