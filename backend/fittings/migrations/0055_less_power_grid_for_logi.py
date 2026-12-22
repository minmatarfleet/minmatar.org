"""The 50mn Osprey and Active Apostle each get a module that needs less grid.

With real pilots' skills both were short of power grid. Applied with 0046's
own rules: a fit is found by name and hull, one that was edited since is
skipped and logged, and what it was before is kept in its history.
"""

from importlib import import_module

from django.db import migrations

overhaul = import_module("fittings.migrations.0046_doctrine_overhaul")

# Fit, hull, module now, module that needs less power grid.
SWAPS = (
    (
        "[FL33T] 50mn Osprey",
        "Osprey",
        "50MN Cold-Gas Enduring Microwarpdrive",
        "50MN Y-T8 Compact Microwarpdrive",
    ),
    (
        "[FL33T] Active Apostle",
        "Apostle",
        "Capital Capacitor Booster II",
        "Capital F-RX Compact Capacitor Booster",
    ),
)


def changes():
    return [
        {
            "op": "eft_replace_fitted_module",
            "target": {"model": "fitting", "name": name, "hull": hull},
            "old": old,
            "new": new,
            "count": 1,
        }
        for name, hull, old, new in SWAPS
    ]


def forwards(apps, schema_editor):
    run = overhaul.Overhaul(apps, schema_editor.connection.alias)
    run.run(changes())
    return run


class Migration(migrations.Migration):

    dependencies = [("fittings", "0054_modules_that_fit_the_pilots")]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
