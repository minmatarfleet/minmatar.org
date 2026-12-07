# Generated manually for Metenox upsert (one active drill per moon).

from django.db import migrations, models
from django.db.models import Count, F, Q

METENOX_MOON_DRILL = 81826


def _dedupe_metenox_on_moons(apps, schema_editor):
    EveStructure = apps.get_model("structures", "EveStructure")
    dupes = (
        EveStructure.objects.filter(
            type_id=METENOX_MOON_DRILL,
            moon__isnull=False,
            deleted__isnull=True,
        )
        .values("moon_id")
        .annotate(n=Count("id"))
        .filter(n__gt=1)
    )
    for row in dupes:
        drills = EveStructure.objects.filter(
            moon_id=row["moon_id"],
            type_id=METENOX_MOON_DRILL,
            deleted__isnull=True,
        ).order_by(
            F("last_confirmed_at").desc(nulls_last=True),
            F("reported_at").desc(nulls_last=True),
            "-id",
        )
        for extra in drills[1:]:
            extra.moon_id = None
            extra.save(update_fields=["moon"])


class Migration(migrations.Migration):

    dependencies = [
        ("structures", "0026_evestructure_moon"),
    ]

    operations = [
        migrations.RunPython(
            _dedupe_metenox_on_moons, migrations.RunPython.noop
        ),
        migrations.AddConstraint(
            model_name="evestructure",
            constraint=models.UniqueConstraint(
                condition=Q(
                    ("deleted__isnull", True),
                    ("moon__isnull", False),
                    ("type_id", METENOX_MOON_DRILL),
                ),
                fields=("moon",),
                name="unique_active_metenox_per_moon",
            ),
        ),
    ]
