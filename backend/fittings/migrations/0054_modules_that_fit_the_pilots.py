"""Two modules go back to the ones 0046 replaced, for the CPU they save.

Eleven fits and refits get the Faint Epsilon scrambler again, and the AC
Thrasher Fleet Issue its Fleeting Compact web: with real pilots' skills some
no longer had the CPU. Applied with 0046's own rules: a fit is found by name
and hull, one that was edited since is skipped and logged, and what it was
before is kept in its history.
"""

from importlib import import_module

from django.db import migrations

overhaul = import_module("fittings.migrations.0046_doctrine_overhaul")

SCRAMBLER = ("Warp Scrambler II", "Faint Epsilon Scoped Warp Scrambler")
WEB = ("X5 Enduring Stasis Webifier", "Fleeting Compact Stasis Webifier")
FITS = (
    ("[FL33T] Tackle Maller", "Maller"),
    ("[FL33T] Tackle Punisher", "Punisher"),
    ("[FL33T] Tackle Slasher", "Slasher"),
    ("[NVY] AC Thrasher", "Thrasher"),
    ("[FL33T] Torpedo Typhoon", "Typhoon"),
    ("[FL33T] Pointrunner Myrmidon", "Myrmidon"),
    ("[FL33T] Pointrunner Dominix", "Dominix"),
    ("[FL33T] Torpedo Typhoon Fleet Issue", "Typhoon Fleet Issue"),
)
TYPHOON_REFITS = (
    "[FL33T] Torpedo Typhoon Omni MaxTank",
    "[FL33T] Torpedo Typhoon Anti-Laser 1BCS",
    "[FL33T] Torpedo Typhoon Anti-Laser MaxTank",
)


def _change(target, modules):
    old, new = modules
    return {
        "op": "eft_replace_fitted_module",
        "target": target,
        "old": old,
        "new": new,
        "count": 1,
    }


def changes():
    fits = [
        ({"model": "fitting", "name": name, "hull": hull}, SCRAMBLER)
        for name, hull in FITS
    ]
    refits = [
        (
            {
                "model": "refit",
                "name": name,
                "hull": "Typhoon",
                "parent_fitting_name": "[FL33T] Torpedo Typhoon",
            },
            SCRAMBLER,
        )
        for name in TYPHOON_REFITS
    ]
    thrasher = {
        "model": "fitting",
        "name": "[NVY] AC Thrasher Fleet Issue",
        "hull": "Thrasher Fleet Issue",
    }
    return [_change(*row) for row in fits + refits + [(thrasher, WEB)]]


def forwards(apps, schema_editor):
    run = overhaul.Overhaul(apps, schema_editor.connection.alias)
    run.run(changes())
    return run


class Migration(migrations.Migration):

    dependencies = [("fittings", "0053_tackle_is_support")]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
