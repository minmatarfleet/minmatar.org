from datetime import timedelta

from django.db import migrations, models
from django.db.models import F
from django.db.models.functions import Coalesce, Least, Now


def backfill(apps, schema_editor):
    """Fleets cancelled before this field existed. Their last save is the
    best record of when, capped so none stays on the board longer than the
    old rule kept it (an hour past its start time): a fleet cancelled long
    ago and edited since doesn't come back."""
    EveFleet = apps.get_model("fleets", "EveFleet")
    EveFleet.objects.filter(status="cancelled").update(
        cancelled_at=Least(
            Coalesce("updated_at", Now()),
            F("start_time") - timedelta(hours=23),
        )
    )


class Migration(migrations.Migration):

    dependencies = [
        ("fleets", "0071_evefleet_ally_fleet"),
    ]

    operations = [
        migrations.AddField(
            model_name="evefleet",
            name="cancelled_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
