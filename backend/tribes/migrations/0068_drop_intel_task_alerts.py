"""Drop the "Post intel tasks" column, which 0067 took out of Django's state
one release earlier (docs/architecture/deploys.md)."""

from django.db import migrations

TABLE = "tribes_tribegroup"
COLUMN = "intel_task_alerts"


def drop_column(apps, schema_editor):
    connection = schema_editor.connection
    with connection.cursor() as cursor:
        columns = connection.introspection.get_table_description(cursor, TABLE)
    # Gone already where a later change rebuilt the table (SQLite).
    if COLUMN in {column.name for column in columns}:
        quote = schema_editor.quote_name
        schema_editor.execute(
            f"ALTER TABLE {quote(TABLE)} DROP COLUMN {quote(COLUMN)}"
        )


def add_column(apps, schema_editor):
    """As 0060 made it: off, with a database default."""
    quote = schema_editor.quote_name
    schema_editor.execute(
        f"ALTER TABLE {quote(TABLE)} "
        f"ADD COLUMN {quote(COLUMN)} bool NOT NULL DEFAULT 0"
    )


class Migration(migrations.Migration):

    # MySQL cannot run DDL inside a transaction (nor roll it back).
    atomic = False

    dependencies = [
        ("tribes", "0067_forget_intel_task_alerts"),
    ]

    operations = [
        migrations.RunPython(drop_column, add_column),
    ]
