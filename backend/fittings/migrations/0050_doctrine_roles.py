"""Roles the modules alone don't show.

Rows are found by doctrine and fit name, so this does nothing on a database
without them and is safe to run twice.
"""

from django.db import migrations

# A fit there to do damage, whatever else it carries.
DAMAGE = (
    ("Cruisefields", "[FL33T] Pointrunner Dominix"),
    ("Plexing", "[NVY] Beam Harbinger Navy Issue"),
    ("Plexing", "[NVY] Rail Brutix Navy Issue"),
)


def set_roles(apps, schema_editor):
    placements = apps.get_model(
        "fittings", "EveDoctrineFitting"
    )._base_manager.using(schema_editor.connection.alias)

    for doctrine, fitting in DAMAGE:
        placements.filter(
            doctrine__name=doctrine,
            doctrine__deleted__isnull=True,
            fitting__name=fitting,
            fitting__deleted__isnull=True,
            fleet_role="",
        ).update(fleet_role="damage")


class Migration(migrations.Migration):

    dependencies = [("fittings", "0049_doctrine_fitting_fleet_role")]

    operations = [migrations.RunPython(set_roles, migrations.RunPython.noop)]
