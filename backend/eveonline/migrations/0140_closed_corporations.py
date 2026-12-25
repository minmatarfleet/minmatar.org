"""Adeptus pinguinus and Belt to Asteroid aren't recruiting, and Wizards And
Warlocks gets the hours its pilots fly (kills and fleets, December 2026)."""

from django.db import migrations

CLOSED = (98843834, 98834427)  # OUSA, B 2 A
WIZARDS_AND_WARLOCKS = 98849119
TIMEZONES = "EUTZ (17:00 - 00:00)"


def forwards(apps, schema_editor):
    EveCorporation = apps.get_model("eveonline", "EveCorporation")
    EveCorporation.objects.filter(corporation_id__in=CLOSED).update(
        recruitment_active=False
    )
    EveCorporation.objects.filter(
        corporation_id=WIZARDS_AND_WARLOCKS, timezones=""
    ).update(timezones=TIMEZONES)


def backwards(apps, schema_editor):
    EveCorporation = apps.get_model("eveonline", "EveCorporation")
    EveCorporation.objects.filter(corporation_id__in=CLOSED).update(
        recruitment_active=True
    )
    EveCorporation.objects.filter(
        corporation_id=WIZARDS_AND_WARLOCKS, timezones=TIMEZONES
    ).update(timezones="")


class Migration(migrations.Migration):
    dependencies = [
        ("eveonline", "0139_idle_assets"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
