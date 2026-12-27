"""Stop asking directors for the corporation projects scope: the site no
longer reads projects."""

from datetime import date

from django.db import migrations

SCOPE = "esi-corporations.read_projects.v1"


def forget(apps, schema_editor):
    apps.get_model("esi_health", "ScopeRollout").objects.filter(
        scope=SCOPE
    ).delete()


def ask_again(apps, schema_editor):
    apps.get_model("esi_health", "ScopeRollout").objects.get_or_create(
        scope=SCOPE,
        defaults={
            "scope_group": "Director",
            "label": "corporation projects",
            "added_on": date(2026, 10, 17),
            "mode": "require",
        },
    )


class Migration(migrations.Migration):

    dependencies = [("esi_health", "0005_seed_wallet_and_contacts_labels")]

    operations = [migrations.RunPython(forget, ask_again)]
