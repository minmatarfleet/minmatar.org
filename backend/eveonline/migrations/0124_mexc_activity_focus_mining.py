"""M-EXC's Members tab measures mining from the start (#3266)."""

from django.db import migrations

BUYBACK_CORPORATION_ID = (
    98838663  # M-EXC; buyback.models.BUYBACK_CORPORATION_ID
)


def mining(apps, schema_editor):
    EveCorporation = apps.get_model("eveonline", "EveCorporation")
    EveCorporation.objects.filter(
        corporation_id=BUYBACK_CORPORATION_ID, activity_focus="pvp"
    ).update(activity_focus="mining")


def pvp(apps, schema_editor):
    EveCorporation = apps.get_model("eveonline", "EveCorporation")
    EveCorporation.objects.filter(
        corporation_id=BUYBACK_CORPORATION_ID, activity_focus="mining"
    ).update(activity_focus="pvp")


class Migration(migrations.Migration):
    dependencies = [
        ("eveonline", "0123_corporation_activity_focus"),
    ]

    operations = [migrations.RunPython(mining, pvp)]
