"""Contract titles that sellers use, as aliases on the fit they mean.

A contract counts for a fit by its title (`get_fitting_for_contract`), so
"[FL33T] Sac" counted for nothing. Each of these hulls has one live fit, so
the title can only mean that one. A fit is found by name and hull, and what it
was before is kept in its history, as in 0046.
"""

from importlib import import_module

from django.db import migrations

overhaul = import_module("fittings.migrations.0046_doctrine_overhaul")

# Fit, hull, contract titles.
TITLES = (
    (
        "[FL33T] HML Sacrilege",
        "Sacrilege",
        ("[FL33T] Sacrilege", "[FL33T] Sac"),
    ),
    (
        "[FL33T] Pulse Apocalypse Navy Issue",
        "Apocalypse Navy Issue",
        ("[FL33T] Pulse NApoc",),
    ),
    ("[FL33T] AOE Nestor", "Nestor", ("[FL33T] Nestor",)),
    ("[FL33T] 3X Damnation", "Damnation", ("[FL33T] Damnation",)),
    ("[FL33T] Arty Maelstrom", "Maelstrom", ("[FL33T] Maelstrom",)),
    (
        "[FL33T] 50mn Oneiros",
        "Oneiros",
        ("[FL33T] Oneiros", "[FL33T] Oneiros 50mn"),
    ),
    ("[FL33T] 3X Claymore", "Claymore", ("[FL33T] Claymore",)),
)


def add_titles(run, name, hull, titles):
    """Whether the fit gained an alias. `run` is 0046's Overhaul."""
    before = run._fitting(name, hull)
    if before is None:
        return False
    current = [a.strip() for a in (before.aliases or "").split(",")]
    current = [alias for alias in current if alias]
    known = {alias.lower() for alias in current}
    missing = [title for title in titles if title.lower() not in known]
    if not missing:
        return False
    fitting = run.fittings.get(pk=before.pk)
    fitting.aliases = ", ".join([*current, *missing])
    run._save_fitting(before, fitting, [])
    return True


def forwards(apps, schema_editor):
    run = overhaul.Overhaul(apps, schema_editor.connection.alias)
    return sum(add_titles(run, *row) for row in TITLES)


class Migration(migrations.Migration):

    dependencies = [("fittings", "0057_deployed_ship_slots")]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
