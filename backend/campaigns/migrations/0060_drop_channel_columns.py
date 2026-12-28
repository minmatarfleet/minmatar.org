"""Drop the campaigns' channel columns and the old board table (issue #3556).

0059 took them out of Django's state one release earlier, so no running
container reads them any more (docs/architecture/deploys.md). The state gets
them back first, so Django can drop them, and restore them on a reverse."""

import django.db.models.deletion
from django.db import migrations, models

COLUMNS = [
    (model, f"{prefix}{slot}_channel_id")
    for model, prefix in (
        ("campaign", "coordination_"),
        ("campaigndiscordlink", ""),
    )
    for slot in ("timers", "fleets", "intel", "schedule")
]


class Migration(migrations.Migration):

    dependencies = [
        ("campaigns", "0059_forget_channel_columns"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                *(
                    migrations.AddField(
                        model_name=model,
                        name=name,
                        field=models.BigIntegerField(null=True, blank=True),
                    )
                    for model, name in COLUMNS
                ),
                migrations.CreateModel(
                    name="CampaignDiscordBoard",
                    fields=[
                        (
                            "id",
                            models.BigAutoField(
                                auto_created=True,
                                primary_key=True,
                                serialize=False,
                                verbose_name="ID",
                            ),
                        ),
                        ("channel_id", models.BigIntegerField()),
                        ("kind", models.CharField(max_length=16)),
                        (
                            "message_id",
                            models.BigIntegerField(blank=True, null=True),
                        ),
                        (
                            "content_hash",
                            models.CharField(
                                blank=True, default="", max_length=64
                            ),
                        ),
                        ("updated_at", models.DateTimeField(auto_now=True)),
                        (
                            "campaign",
                            models.ForeignKey(
                                on_delete=django.db.models.deletion.CASCADE,
                                related_name="discord_boards",
                                to="campaigns.campaign",
                            ),
                        ),
                    ],
                    options={
                        "constraints": [
                            models.UniqueConstraint(
                                fields=("campaign", "channel_id", "kind"),
                                name="campaign_discord_board_unique",
                            )
                        ],
                    },
                ),
            ],
        ),
        *(
            migrations.RemoveField(model_name=model, name=name)
            for model, name in COLUMNS
        ),
        migrations.DeleteModel(name="CampaignDiscordBoard"),
    ]
