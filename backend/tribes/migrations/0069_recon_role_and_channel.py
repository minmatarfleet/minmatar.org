"""Make Recon's Discord role and private #recon channel, and link them.

A Discord failure is logged and never stops the deploy: the hourly
``ensure_tribe_discord_roles`` still makes the role, and the channel can be
made by hand and picked in the group's settings.
"""

import logging

from django.conf import settings
from django.db import migrations

logger = logging.getLogger(__name__)


def make_channel(apps, schema_editor):
    # Tests build their own rows and call the helper.
    if getattr(settings, "TESTING", False):
        return
    # pylint: disable-next=import-outside-toplevel
    from discord.client import DiscordClient  # noqa: PLC0415

    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.recon_channel import (  # noqa: PLC0415
        make_recon_channel,
    )

    try:
        make_recon_channel(apps, DiscordClient())
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("Could not make Recon's Discord channel")


class Migration(migrations.Migration):

    # Each step saves on its own: a later failure must not forget a role or
    # channel Discord already made.
    atomic = False

    dependencies = [
        ("tribes", "0068_drop_intel_task_alerts"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("discord", "0033_discordchannel_receive_ship_haul_requests"),
    ]

    operations = [
        migrations.RunPython(make_channel, migrations.RunPython.noop),
    ]
