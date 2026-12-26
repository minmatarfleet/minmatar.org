"""A corporation's registered channels for the fleet schedule and fleet
pings, seen from its Settings tab (#3556)."""

from __future__ import annotations

from collections import defaultdict

from discord.channel_exposure import apply_pause
from discord.outbox import on_commit_enqueue
from discord.tasks import check_guild_exposure
from discord.models import (
    DiscordChannel,
    DiscordChannelExposure,
    DiscordChannelForwardingRule,
)
from discord.forwarding.matching import Event, Owner
from eveonline.helpers.corporations.fleet_follows import (
    ELIGIBLE_TYPES,
    FollowError,
    GuildView,
    bot_ready,
    follow_warnings,
)
from eveonline.models import EveCorporation

EVENTS = (Event.FLEET_SCHEDULE.value, Event.FLEET_PING.value)
# How the settings log names each event.
EVENT_LABELS = {EVENTS[0]: "fleet schedule", EVENTS[1]: "fleet pings"}


def _rows(corporation: EveCorporation):
    return DiscordChannelForwardingRule.objects.filter(
        owner=Owner.CORPORATION, corporation=corporation
    )


def describe_rule(
    corporation: EveCorporation, event: str
) -> tuple[int | None, str]:
    """The channel an event is posted to now, and the settings log's words
    for it. Two channels can share a name, so compare both."""
    row = _rows(corporation).filter(event=event).select_related("channel")
    rule = row.first()
    if rule is None:
        return None, "off"
    only = " (own fleets only)" if rule.own_fleets_only else ""
    return rule.channel.channel_id, f"#{rule.channel.name}{only}"


def rules_response(
    corporation: EveCorporation, view: GuildView | None = None
) -> dict:
    ready = bot_ready(corporation)
    if ready and view is None:
        view = GuildView(corporation.discord_guild.guild_id)
    reachable = bool(ready and view and view.reachable)
    channels = view.channels if reachable else {}
    rows = list(_rows(corporation).select_related("channel").order_by("event"))
    exposed = defaultdict(list)
    for seen in DiscordChannelExposure.objects.filter(
        channel_id__in=[row.channel.channel_id for row in rows],
        resolved_at__isnull=True,
    ).order_by("username"):
        exposed[seen.channel_id].append(
            {"username": seen.username, "reason": seen.reason}
        )
    rules = []
    for row in rows:
        channel_id = row.channel.channel_id
        warnings = []
        if reachable:
            warnings = (
                follow_warnings(view.permissions(channel_id))
                if channel_id in channels
                else ["channel_missing"]
            )
        rules.append(
            {
                "event": row.event,
                "channel_id": str(channel_id),
                "channel_name": row.channel.name,
                "own_fleets_only": row.own_fleets_only,
                "warnings": warnings,
                "last_posted_at": row.last_posted_at,
                "last_error": row.last_error,
                # Who can see it and shouldn't, from the last check.
                "exposed": exposed[channel_id],
                "paused_reason": row.paused_reason if row.paused_at else "",
            }
        )
    guild = corporation.discord_guild
    if guild:
        guild.refresh_from_db()
    return {
        "bot_ready": ready,
        "pause_exposed": bool(guild and guild.pause_exposed_channels),
        "exposure_checked_at": guild.exposure_checked_at if guild else None,
        "exposure_check_failed": bool(guild and guild.exposure_check_failed),
        "channels": [
            {"id": str(c["id"]), "name": c.get("name", "")}
            for c in sorted(
                channels.values(),
                key=lambda c: (c.get("position", 0), int(c["id"])),
            )
        ],
        "rules": rules,
    }


def register_channel(
    corporation: EveCorporation,
    event: str,
    channel_id: str,
    own_fleets_only: bool,
    user,
) -> dict:
    """One channel per event: a new one replaces the old."""
    if corporation.type not in ELIGIBLE_TYPES:
        raise FollowError("not_eligible")
    if not bot_ready(corporation):
        raise FollowError("not_connected")
    view = GuildView(corporation.discord_guild.guild_id)
    if not view.reachable:
        raise FollowError("discord_unreachable")
    try:
        raw = view.channels.get(int(channel_id))
    except ValueError:
        raw = None
    if raw is None:
        raise FollowError("unknown_channel")
    if "cant_post" in follow_warnings(view.permissions(int(raw["id"]))):
        raise FollowError("cant_post")
    channel, _ = DiscordChannel.objects.update_or_create(
        channel_id=int(raw["id"]),
        defaults={
            "guild": corporation.discord_guild,
            "name": raw.get("name", "")[:100],
            "channel_type": "text",
        },
    )
    _rows(corporation).filter(event=event).exclude(channel=channel).delete()
    DiscordChannelForwardingRule.register(
        channel=channel,
        event=event,
        owner=Owner.CORPORATION,
        corporation=corporation,
        own_fleets_only=own_fleets_only,
        registered_by=user,
    )
    # Known viewers pause the channel at once; new ones are looked for now,
    # not at the next hourly pass.
    apply_pause(corporation.discord_guild)
    on_commit_enqueue(
        check_guild_exposure,
        (corporation.discord_guild.pk,),
        context=f"exposure check for corporation {corporation.pk}",
    )
    return rules_response(corporation, view)


def remove_rule(corporation: EveCorporation, event: str) -> dict:
    _rows(corporation).filter(event=event).delete()
    return rules_response(corporation)


def set_pause_exposed(corporation: EveCorporation, pause: bool) -> dict:
    """Whether posting stops while someone who shouldn't can see a channel."""
    guild = corporation.discord_guild
    if guild is None:
        raise FollowError("not_connected")
    guild.pause_exposed_channels = pause
    guild.save(update_fields=["pause_exposed_channels", "updated_at"])
    apply_pause(guild)
    return rules_response(corporation)
