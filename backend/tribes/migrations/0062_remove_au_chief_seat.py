"""Groups drop their AU chief seat: chiefs are USTZ and EUTZ only.

AU chiefs are unseated (they stay group members). A pending offer for the
AU seat moves to a free USTZ or EUTZ seat, where the seat cards show it;
with both seats filled it is closed, as when its seat is filled. Decided AU
offers lose their region.
"""

from django.db import migrations, models
from django.utils import timezone

from tribes.helpers.chief_regions import pick_region

REGIONS = ("US", "EU")


def remove_au_seats(apps, schema_editor):
    seat = apps.get_model("tribes", "TribeGroupChief")
    volunteer = apps.get_model("tribes", "TribeChiefVolunteer")
    seat.objects.filter(region="AU").delete()
    offers = volunteer.objects.filter(region="AU", status="pending")
    for offer in offers.order_by("created_at"):
        taken = seat.objects.filter(
            tribe_group_id=offer.tribe_group_id
        ).values_list("region", flat=True)
        region = pick_region(None, taken, REGIONS)
        if region:
            offer.region = region
            offer.save(update_fields=["region"])
        else:
            offer.region = ""
            offer.status = "closed"
            offer.decided_at = timezone.now()
            offer.save(update_fields=["region", "status", "decided_at"])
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
