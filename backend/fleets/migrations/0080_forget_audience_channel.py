"""Take an audience's channel column out of the state: it is a forwarding
rule (issue #3556).

The column stays until the next release: the containers of the last one keep
running for a while after this has run (docs/architecture/deploys.md). It is
nullable."""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("fleets", "0079_scouting"),
        # It copies this column, so it needs it in the state.
        ("discord", "0035_copy_channels_to_rules"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RemoveField(
                    model_name="evefleetaudience", name="discord_channel_id"
                ),
            ],
        ),
    ]
