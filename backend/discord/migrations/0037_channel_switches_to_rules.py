"""The receive_* switches on a Discord channel become forwarding rules too
(issue #3556). Additive: the switches stay, and old code keeps reading them."""

from django.db import migrations, models

# switch -> (event, whether only one channel may have it)
SWITCHES = {
    "receive_capital_pings": ("capital_ping", False),
    "receive_amarr_fleet_pings": ("amarr_fleet_ping", False),
    "receive_lp_buyback": ("lp_buyback", True),
    "receive_buyback": ("buyback", True),
    "receive_lp_conversion_alerts": ("lp_conversion_alert", True),
    "receive_recruiter_alerts": ("recruiter_alert", True),
}


def copy_switches(apps, schema_editor):
    Channel = apps.get_model("discord", "DiscordChannel")
    Rule = apps.get_model("discord", "DiscordChannelForwardingRule")
    for switch, (event, single) in SWITCHES.items():
        # Where two channels share a single switch, the one in use wins:
        # on an active server, first by name.
        for channel in Channel.objects.filter(**{switch: True}).order_by(
            "-guild__is_active", "name", "pk"
        ):
            # DiscordChannelForwardingRule.key(): no methods here.
            full = (channel.pk, event, "alliance", *(None,) * 5)
            Rule.objects.get_or_create(
                rule_key=event if single else ":".join(map(str, full)),
                defaults={
                    "channel": channel,
                    "event": event,
                    "owner": "alliance",
                },
            )


class Migration(migrations.Migration):

    dependencies = [
        ("discord", "0036_guild_member_list"),
    ]

    operations = [
        migrations.AlterField(
            model_name="discordboard",
            name="event",
            field=models.CharField(
                choices=[
                    ("fleet_schedule", "Fleet schedule"),
                    ("fleet_ping", "Fleet ping"),
                    ("timerboard", "Timerboard"),
                    ("structure_intel", "Structure intel"),
                    ("timer_intel", "Timer intel"),
                    ("capital_ping", "Capital ping"),
                    ("amarr_fleet_ping", "Amarr fleet ping"),
                    ("lp_buyback", "LP buyback orders"),
                    ("buyback", "Buyback orders"),
                    ("lp_conversion_alert", "LP conversion alert"),
                    ("recruiter_alert", "Recruiter alert"),
                ],
                max_length=32,
            ),
        ),
        migrations.AlterField(
            model_name="discordchannelforwardingrule",
            name="event",
            field=models.CharField(
                choices=[
                    ("fleet_schedule", "Fleet schedule"),
                    ("fleet_ping", "Fleet ping"),
                    ("timerboard", "Timerboard"),
                    ("structure_intel", "Structure intel"),
                    ("timer_intel", "Timer intel"),
                    ("capital_ping", "Capital ping"),
                    ("amarr_fleet_ping", "Amarr fleet ping"),
                    ("lp_buyback", "LP buyback orders"),
                    ("buyback", "Buyback orders"),
                    ("lp_conversion_alert", "LP conversion alert"),
                    ("recruiter_alert", "Recruiter alert"),
                ],
                max_length=32,
            ),
        ),
        migrations.RunPython(copy_switches, migrations.RunPython.noop),
    ]
