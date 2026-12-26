"""Copy every picked Discord channel into a forwarding rule (issue #3556).

Additive: the old columns and boards stay, and old code keeps reading them.
"""

from django.conf import settings
from django.db import migrations

EVENTS = {
    "timers": ("timerboard",),
    "schedule": ("fleet_schedule",),
    "fleets": ("fleet_ping",),
    "intel": ("structure_intel", "timer_intel"),
}
# DiscordChannelForwardingRule.KEY_FIELDS after the channel, event and owner:
# historical models have no methods.
TARGETS = (
    "corporation",
    "campaign",
    "campaign_link",
    "audience",
    "tribe_group",
)


def _register(
    apps, channel_id, guild_id, events, owner, guild_name="", **target
):
    """Rules for one picked channel; nothing when none is picked."""
    if not channel_id:
        return
    Guild = apps.get_model("discord", "DiscordGuild")
    Channel = apps.get_model("discord", "DiscordChannel")
    Rule = apps.get_model("discord", "DiscordChannelForwardingRule")
    guild, _ = Guild.objects.get_or_create(
        guild_id=guild_id, defaults={"name": guild_name or str(guild_id)}
    )
    channel, _ = Channel.objects.get_or_create(
        channel_id=channel_id,
        defaults={"guild": guild, "name": "", "channel_type": "text"},
    )
    targets = [getattr(target.get(field), "pk", None) for field in TARGETS]
    for event in events:
        key = ":".join(map(str, (channel.pk, event, owner, *targets)))
        Rule.objects.get_or_create(
            rule_key=key,
            defaults={
                "channel": channel,
                "event": event,
                "owner": owner,
                **target,
            },
        )


def copy_rules(apps, schema_editor):
    Campaign = apps.get_model("campaigns", "Campaign")
    Link = apps.get_model("campaigns", "CampaignDiscordLink")
    Audience = apps.get_model("fleets", "EveFleetAudience")
    ours = settings.DISCORD_GUILD_ID

    _register(
        apps,
        _schedule_channel(),
        ours,
        ("fleet_schedule",),
        "alliance",
    )
    for audience in Audience.objects.all():
        _register(
            apps,
            audience.discord_channel_id,
            ours,
            ("fleet_ping",),
            "alliance",
            audience=audience,
        )
    for campaign in Campaign.objects.all():
        for slot, events in EVENTS.items():
            _register(
                apps,
                getattr(campaign, f"coordination_{slot}_channel_id"),
                # No server on record means our own.
                campaign.coordination_guild_id or ours,
                events,
                "campaign_coordination",
                campaign=campaign,
            )
    for link in Link.objects.all():
        for slot, events in EVENTS.items():
            _register(
                apps,
                getattr(link, f"{slot}_channel_id"),
                link.guild_id,
                events,
                "campaign_ally",
                guild_name=link.guild_name,
                campaign_link=link,
            )


def _schedule_channel():
    return getattr(settings, "DISCORD_FLEET_SCHEDULE_CHANNEL_ID", None)


def copy_boards(apps, schema_editor):
    """Boards sharing a channel become one. It keeps no message, so the first
    refresh removes every old one and posts a single message. The empty hash
    makes the first refresh of a lone board edit it."""
    Board = apps.get_model("discord", "DiscordBoard")
    OldBoard = apps.get_model("campaigns", "CampaignDiscordBoard")
    for old in OldBoard.objects.order_by("pk"):
        board, created = Board.objects.get_or_create(
            channel_id=old.channel_id,
            event=EVENTS[old.kind][0],
            defaults={"message_id": old.message_id},
        )
        if not created and board.message_id:
            board.message_id = None
            board.save(update_fields=["message_id"])

    # A campaign board on our #schedule: forget its message so the first
    # post also removes the old alliance one.
    Board.objects.filter(
        channel_id=_schedule_channel() or 0, event="fleet_schedule"
    ).update(message_id=None)


class Migration(migrations.Migration):
    dependencies = [
        ("discord", "0034_boards_pings_exposure"),
        ("campaigns", "0053_campaign_phases_notice"),
        ("fleets", "0073_fleet_mail"),
    ]

    operations = [
        migrations.RunPython(copy_rules, migrations.RunPython.noop),
        migrations.RunPython(copy_boards, migrations.RunPython.noop),
    ]
