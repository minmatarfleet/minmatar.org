"""Offer the militia Discord as a fleet voice option (#3552).

Our bot is on that server, so the fleet form lists its voice channels. A
fleet with no channel picked (the flash form, or Discord unreachable) links
the channel the form starts on. All of it can be changed in the admin.
"""

from django.db import migrations

NAME = "Minmatar Militia Discord"
GUILD_ID = 712126510374584320
# "FC Controlled Fleet Comms"
CHANNEL_ID = 1551135609958178817


def add_militia_option(apps, schema_editor):
    FleetVoiceOption = apps.get_model("fleets", "FleetVoiceOption")
    if FleetVoiceOption.objects.filter(discord_guild_id=GUILD_ID).exists():
        return
    FleetVoiceOption.objects.get_or_create(
        name=NAME,
        defaults={
            "kind": "discord",
            "link": f"https://discord.com/channels/{GUILD_ID}/{CHANNEL_ID}",
            "discord_guild_id": GUILD_ID,
            "discord_channel_id": CHANNEL_ID,
            "is_default": False,
            "is_active": True,
            # Between the alliance Discord (0) and Mumble (10).
            "order": 5,
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ("fleets", "0074_recut_recent_fight_skirmishes"),
    ]

    operations = [
        migrations.RunPython(add_militia_option, migrations.RunPython.noop),
    ]
