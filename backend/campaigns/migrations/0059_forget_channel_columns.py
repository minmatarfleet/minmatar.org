"""Take the channel columns and the old board table out of the campaigns'
state: the channels are forwarding rules (issue #3556).

The columns and the table stay until the next release: the containers of the
last one keep running for a while after this has run
(docs/architecture/deploys.md). The columns are all nullable.

The table is emptied now: discord 0035 copied its rows, nothing has read them
since, and once Django forgets the table a row would block deleting its
campaign."""

from django.db import migrations

SLOTS = ("timers", "fleets", "intel", "schedule")


def empty_boards(apps, schema_editor):
    apps.get_model("campaigns", "CampaignDiscordBoard").objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("campaigns", "0058_drop_corporation_projects"),
        # It copies these columns, so it needs them in the state.
        ("discord", "0035_copy_channels_to_rules"),
    ]

    operations = [
        migrations.RunPython(empty_boards, migrations.RunPython.noop),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                *(
                    migrations.RemoveField(
                        model_name="campaign",
                        name=f"coordination_{slot}_channel_id",
                    )
                    for slot in SLOTS
                ),
                *(
                    migrations.RemoveField(
                        model_name="campaigndiscordlink",
                        name=f"{slot}_channel_id",
                    )
                    for slot in SLOTS
                ),
                migrations.DeleteModel(name="CampaignDiscordBoard"),
            ],
        ),
    ]
