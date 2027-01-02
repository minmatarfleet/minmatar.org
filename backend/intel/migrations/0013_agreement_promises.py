# What each side promised takes the place of the kind of agreement. Its column
# stays in the database until a later release drops it
# (docs/architecture/deploys.md: drop after the code that reads it is gone).

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("intel", "0012_recon_audience"),
    ]

    operations = [
        migrations.AddField(
            model_name="intelrecord",
            name="we_promised",
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="intelrecord",
            name="they_promised",
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RemoveField(
                    model_name="intelrecord",
                    name="agreement",
                ),
            ],
        ),
        migrations.AlterField(
            model_name="intelrecord",
            name="audience",
            field=models.CharField(
                choices=[
                    ("alliance", "Everyone in the alliance"),
                    ("fleet_commanders", "Fleet Commanders and Recon"),
                    ("diplomats", "Diplomats"),
                    ("members", "Alliance, no trials"),
                    ("leaders", "CEOs and directors"),
                    ("strategic", "Strat FCs, executors and Diplomats"),
                ],
                max_length=20,
            ),
        ),
    ]
