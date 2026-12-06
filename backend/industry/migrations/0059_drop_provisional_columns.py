# Drop the provisional order columns and table from the database.
#
# 0058 removed them from Django's state one release earlier, so no running
# container selects them any more (docs/architecture/deploys.md). The state
# has no fields left to hand RemoveField, so this drops them directly. It
# checks what exists first, so it is safe on a database that never had them.

from django.db import migrations

ORDER_TABLE = "industry_industryorder"
UNFULFILLED_TABLE = "industry_industryorderunfulfilleditem"
STARTS_AT_INDEX = "industry_order_starts_at_idx"
COLUMNS = ("starts_at", "started_at", "selection_notified_at")


def drop_provisional_schema(apps, schema_editor):
    connection = schema_editor.connection
    quote = schema_editor.quote_name
    introspection = connection.introspection
    with connection.cursor() as cursor:
        tables = introspection.table_names(cursor)
        if UNFULFILLED_TABLE in tables:
            schema_editor.execute(f"DROP TABLE {quote(UNFULFILLED_TABLE)}")
        if ORDER_TABLE not in tables:
            return
        if STARTS_AT_INDEX in introspection.get_constraints(
            cursor, ORDER_TABLE
        ):
            if connection.vendor == "mysql":
                schema_editor.execute(
                    f"ALTER TABLE {quote(ORDER_TABLE)} "
                    f"DROP INDEX {quote(STARTS_AT_INDEX)}"
                )
            else:
                schema_editor.execute(f"DROP INDEX {quote(STARTS_AT_INDEX)}")
        existing = {
            column.name
            for column in introspection.get_table_description(
                cursor, ORDER_TABLE
            )
        }
    for column in COLUMNS:
        if column in existing:
            schema_editor.execute(
                f"ALTER TABLE {quote(ORDER_TABLE)} DROP COLUMN {quote(column)}"
            )


class Migration(migrations.Migration):

    # MySQL cannot run DDL inside a transaction (nor roll it back).
    atomic = False

    dependencies = [
        ("industry", "0058_remove_provisional_orders_state"),
    ]

    operations = [
        migrations.RunPython(
            drop_provisional_schema, migrations.RunPython.noop
        ),
    ]
