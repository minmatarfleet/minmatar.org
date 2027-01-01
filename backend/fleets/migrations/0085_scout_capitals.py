from django.db import migrations, models


def drop_capitals(apps, schema_editor):
    request = apps.get_model("fleets", "EveFleetScoutRequest")
    request.objects.filter(count_capitals=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("fleets", "0084_doctrine_variants"),
    ]

    operations = [
        migrations.AddField(
            model_name="evefleetscoutreport",
            name="capitals",
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="evefleetscoutreport",
            name="capitals_active",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="evefleetscoutrequest",
            name="count_capitals",
            field=models.BooleanField(db_default=False, default=False),
        ),
        migrations.AddConstraint(
            model_name="evefleetscoutrequest",
            constraint=models.UniqueConstraint(
                fields=("eve_fleet", "alliance_id", "count_capitals"),
                name="fleet_scout_group_once",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="evefleetscoutrequest",
            name="fleet_scout_alliance_once",
        ),
        # Going back, a fleet can ask for an alliance once again.
        migrations.RunPython(migrations.RunPython.noop, drop_capitals),
    ]
