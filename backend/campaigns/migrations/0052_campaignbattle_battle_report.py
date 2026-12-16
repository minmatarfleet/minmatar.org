import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("battlereports", "0001_initial"),
        ("campaigns", "0051_battle_redesign_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="campaignbattle",
            name="battle_report",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="campaign_battles",
                to="battlereports.battlereport",
            ),
        ),
    ]
