# Intel tribe and its Scouts group

from django.db import migrations


def create_intel_tribe(apps, schema_editor):
    Tribe = apps.get_model("tribes", "Tribe")
    TribeGroup = apps.get_model("tribes", "TribeGroup")
    tribe, _ = Tribe.objects.get_or_create(
        slug="intel", defaults={"name": "Intel"}
    )
    TribeGroup.objects.get_or_create(
        code="intel.scouts", defaults={"tribe": tribe, "name": "Scouts"}
    )


def remove_intel_tribe(apps, schema_editor):
    Tribe = apps.get_model("tribes", "Tribe")
    TribeGroup = apps.get_model("tribes", "TribeGroup")
    TribeGroup.objects.filter(code="intel.scouts").delete()
    Tribe.objects.filter(slug="intel", groups__isnull=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("tribes", "0060_tribegroup_intel_task_alerts"),
    ]

    operations = [
        migrations.RunPython(create_intel_tribe, remove_intel_tribe),
    ]
