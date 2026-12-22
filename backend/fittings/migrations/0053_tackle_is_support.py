"""Tackle ships leave the academy's list for support: every pilot flies them.

Rows are found by doctrine and fit name, so this does nothing on a database
without them and is safe to run twice.
"""

from django.db import migrations, models

TACKLE = (
    ("Assfrigs", "[FL33T] Tackle Punisher"),
    ("Torpfields", "[FL33T] Tackle Punisher"),
    ("Torpfields", "[FL33T] Tackle Maller"),
    ("Cruisefields", "[FL33T] Tackle Slasher"),
)


def move_tackle(apps, schema_editor):
    placements = apps.get_model(
        "fittings", "EveDoctrineFitting"
    )._base_manager.using(schema_editor.connection.alias)
    for doctrine, fitting in TACKLE:
        found = placements.filter(
            doctrine__name=doctrine,
            doctrine__deleted__isnull=True,
            fitting__name=fitting,
            fitting__deleted__isnull=True,
        )
        secondary = found.filter(role="secondary")
        if found.filter(role="support").exists():
            secondary.delete()
        else:
            secondary.update(role="support")


class Migration(migrations.Migration):

    dependencies = [("fittings", "0052_capital_order")]

    operations = [
        migrations.RunPython(move_tackle, migrations.RunPython.noop),
        # Only the labels: "Primary" now names a capital's place.
        migrations.AlterField(
            model_name="evedoctrinefitting",
            name="role",
            field=models.CharField(
                choices=[
                    ("primary", "Core"),
                    ("secondary", "Academy"),
                    ("support", "Support"),
                    ("utility", "Utility"),
                    ("alts", "Alts"),
                    ("capitals", "Capitals"),
                ],
                max_length=255,
            ),
        ),
    ]
