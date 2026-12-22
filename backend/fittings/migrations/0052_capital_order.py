"""The capitals' order in the doctrines that bring both Revelations.

Rows are found by doctrine and fit name, so this does nothing on a database
without them and is safe to run twice.
"""

from django.db import migrations

DOCTRINES = ("Napocs", "TFIs")
ORDER = (
    ("[FL33T] Anti-Cap Revelation Navy Issue", "primary"),
    ("[FL33T] Anti-Cap Revelation", "secondary"),
    ("[FL33T] Archon", "primary"),
    ("[FL33T] Buffer Apostle", "primary"),
)


def set_order(apps, schema_editor):
    placements = apps.get_model(
        "fittings", "EveDoctrineFitting"
    )._base_manager.using(schema_editor.connection.alias)

    for fitting, place in ORDER:
        placements.filter(
            doctrine__name__in=DOCTRINES,
            doctrine__deleted__isnull=True,
            fitting__name=fitting,
            fitting__deleted__isnull=True,
            role="capitals",
            capital_order="",
        ).update(capital_order=place)


class Migration(migrations.Migration):

    dependencies = [("fittings", "0051_doctrine_fitting_capital_order")]

    operations = [migrations.RunPython(set_order, migrations.RunPython.noop)]
