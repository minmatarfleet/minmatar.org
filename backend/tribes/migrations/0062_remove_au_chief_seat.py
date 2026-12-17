"""Groups drop their AU chief seat: chiefs are USTZ and EUTZ only.

AU chiefs are unseated (they stay group members). Volunteer offers for the
AU seat lose their region: a pending one is placed in a free seat when it is
approved, like an offer made without a timezone.
"""

from django.db import migrations, models


def remove_au_seats(apps, schema_editor):
    seat = apps.get_model("tribes", "TribeGroupChief")
    volunteer = apps.get_model("tribes", "TribeChiefVolunteer")
    seat.objects.filter(region="AU").delete()
    volunteer.objects.filter(region="AU").update(region="")


class Migration(migrations.Migration):

    dependencies = [
        ("tribes", "0061_intel_tribe"),
    ]

    operations = [
        migrations.RunPython(remove_au_seats, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="tribegroupchief",
            name="region",
            field=models.CharField(
                choices=[("US", "USTZ"), ("EU", "EUTZ")], max_length=2
            ),
        ),
        migrations.AlterField(
            model_name="tribechiefvolunteer",
            name="region",
            field=models.CharField(
                blank=True,
                default="",
                help_text="A group seat's timezone region (US, EU). Empty for "
                "the tribe chief seat.",
                max_length=2,
            ),
        ),
    ]
