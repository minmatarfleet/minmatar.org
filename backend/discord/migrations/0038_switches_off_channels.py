"""A channel's receive_* switches are forwarding rules alone (issue #3556).

Ship haul requests, which 0037 left on their switch, get a rule. The columns
stay until the next release: the containers of the last one keep running for
a while after this has run (docs/architecture/deploys.md). They get a
database default, because new code no longer sends a value for them."""

from django.db import migrations, models

EVENTS = [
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
    ("ship_haul_request", "Ship haul request"),
]
# The other three have a database default already.
WITHOUT_DEFAULT = (
    "receive_capital_pings",
    "receive_amarr_fleet_pings",
    "receive_lp_buyback",
    "receive_buyback",
)
SWITCHES = (
    *WITHOUT_DEFAULT,
    "receive_lp_conversion_alerts",
    "receive_recruiter_alerts",
    "receive_ship_haul_requests",
)


def copy_ship_haul_requests(apps, schema_editor):
    Channel = apps.get_model("discord", "DiscordChannel")
    Rule = apps.get_model("discord", "DiscordChannelForwardingRule")
    channel = (
        Channel.objects.filter(receive_ship_haul_requests=True)
        .order_by("-guild__is_active", "name", "pk")
        .first()
    )
    if channel is not None:
        # DiscordChannelForwardingRule.key(): one channel, so the event alone.
        Rule.objects.get_or_create(
            rule_key="ship_haul_request",
            defaults={
                "channel": channel,
                "event": "ship_haul_request",
                "owner": "alliance",
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ("discord", "0037_channel_switches_to_rules"),
    ]

    operations = [
        migrations.AlterField(
            model_name="discordboard",
            name="event",
            field=models.CharField(choices=EVENTS, max_length=32),
        ),
        migrations.AlterField(
            model_name="discordchannelforwardingrule",
            name="event",
            field=models.CharField(choices=EVENTS, max_length=32),
        ),
        migrations.RunPython(
            copy_ship_haul_requests, migrations.RunPython.noop
        ),
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.AlterField(
                    model_name="discordchannel",
                    name=name,
                    field=models.BooleanField(default=False, db_default=False),
                )
                for name in WITHOUT_DEFAULT
            ],
            state_operations=[
                migrations.RemoveField(model_name="discordchannel", name=name)
                for name in SWITCHES
            ],
        ),
    ]
