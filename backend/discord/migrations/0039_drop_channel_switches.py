"""Drop a channel's receive_* switch columns (issue #3556).

0038 took them out of Django's state one release earlier, so no running
container reads them any more (docs/architecture/deploys.md). The state gets
them back first, so Django can drop them, and restore them on a reverse."""

from django.db import migrations, models

SWITCHES = (
    "receive_capital_pings",
    "receive_amarr_fleet_pings",
    "receive_lp_buyback",
    "receive_buyback",
    "receive_lp_conversion_alerts",
    "receive_recruiter_alerts",
    "receive_ship_haul_requests",
)


class Migration(migrations.Migration):

    dependencies = [
        ("discord", "0038_switches_off_channels"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AddField(
                    model_name="discordchannel",
                    name=name,
                    field=models.BooleanField(default=False, db_default=False),
                )
                for name in SWITCHES
            ],
        ),
        *(
            migrations.RemoveField(model_name="discordchannel", name=name)
            for name in SWITCHES
        ),
    ]
