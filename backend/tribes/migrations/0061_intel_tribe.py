# Intel tribe and its Scouts group

from django.db import migrations


def create_intel_tribe(apps, schema_editor):
    """Create the tribe and group, adopting ones made by hand."""
    Tribe = apps.get_model("tribes", "Tribe")
    TribeGroup = apps.get_model("tribes", "TribeGroup")
    if TribeGroup.objects.filter(code="intel.scouts").exists():
        return
    tribe = (
        Tribe.objects.filter(slug="intel").first()
        or Tribe.objects.filter(name__iexact="Intel").first()
        or Tribe.objects.create(slug="intel", name="Intel")
    )
    group = TribeGroup.objects.filter(
        tribe=tribe, name__iexact="Scouts"
    ).first()
    if group is None:
        TribeGroup.objects.create(
            tribe=tribe, name="Scouts", code="intel.scouts"
        )
    else:
        # Access is gated by code.
        group.code = "intel.scouts"
        group.save(update_fields=["code"])


class Migration(migrations.Migration):

    dependencies = [
        ("tribes", "0060_tribegroup_intel_task_alerts"),
    ]

    operations = [
        # A rollback must not delete a group or its memberships.
        migrations.RunPython(create_intel_tribe, migrations.RunPython.noop),
    ]
