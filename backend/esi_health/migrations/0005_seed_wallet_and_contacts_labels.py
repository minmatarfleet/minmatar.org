"""Name the scopes added on 2026-12-18, for the "Update ESI" task.

Basic gained the pilot's own wallet, structure access lists, activities and
owned structures, and their contracts and orders (from Market), and Fleet Commander gained contacts so an
FC can set temporary standings. Without a row the task says "newer Basic
scopes", which tells a pilot nothing. Suggest is the same as having no row; a
superuser can still switch one to Don't ask. Alliance contacts (Executor) need
no row: Executor tokens are never asked.
"""

from datetime import date

from django.db import migrations

ADDED_ON = date(2026, 12, 18)
# Added together, so one shared label reads as one phrase.
WALLET = "your wallet, contracts and structures"
ROWS = (
    ("esi-wallet.read_character_wallet.v1", "Basic", WALLET),
    ("esi-access.read_lists.v1", "Basic", WALLET),
    ("esi-activities.read_character.v1", "Basic", WALLET),
    ("esi-structures.read_character.v1", "Basic", WALLET),
    ("esi-contracts.read_character_contracts.v1", "Basic", WALLET),
    ("esi-markets.read_character_orders.v1", "Basic", WALLET),
    ("esi-characters.read_contacts.v1", "FleetCommander", "contacts"),
    ("esi-characters.write_contacts.v1", "FleetCommander", "contacts"),
)


def seed(apps, schema_editor):
    ScopeRollout = apps.get_model("esi_health", "ScopeRollout")
    for scope, group, label in ROWS:
        ScopeRollout.objects.get_or_create(
            scope=scope,
            defaults={
                "scope_group": group,
                "label": label,
                "added_on": ADDED_ON,
                "mode": "suggest",
            },
        )


def unseed(apps, schema_editor):
    ScopeRollout = apps.get_model("esi_health", "ScopeRollout")
    ScopeRollout.objects.filter(scope__in=[row[0] for row in ROWS]).delete()


class Migration(migrations.Migration):
    dependencies = [("esi_health", "0004_seed_basic_scope_labels")]

    operations = [migrations.RunPython(seed, unseed)]
