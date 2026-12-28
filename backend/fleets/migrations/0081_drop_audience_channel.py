"""Drop an audience's channel column (issue #3556).

0080 took it out of Django's state one release earlier, so no running
container reads it any more (docs/architecture/deploys.md). The state gets it
back first, so Django can drop it, and restore it on a reverse."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("fleets", "0080_forget_audience_channel"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AddField(
                    model_name="evefleetaudience",
                    name="discord_channel_id",
                    field=models.BigIntegerField(null=True, blank=True),
                ),
            ],
        ),
        migrations.RemoveField(
            model_name="evefleetaudience", name="discord_channel_id"
        ),
    ]
