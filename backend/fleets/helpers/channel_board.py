"""The schedule message one channel keeps: every fleet any of its
rules match, each once (issue #3556)."""

from __future__ import annotations

import re
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from app.links import new_player_fleet_guide_url, upcoming_fleets_url
from campaigns.services.discord_posts import (
    DISCORD_MESSAGE_LIMIT,
    NO_FLEETS_LINE,
    NO_MENTIONS,
    POSTING_STATUSES,
    campaign_url,
)
from campaigns.services import disclosure
from discord.forwarding import registry
from discord.forwarding.matching import (
    CAMPAIGN_OWNERS,
    RUNNING,
    Owner,
    lists,
)
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from fleets.helpers.channel_facts import (
    alliance_group_id,
    bot_in_channel,
    fleet_facts,
    rule_of,
)
from fleets.models import CAMPAIGN_FLEET_TYPES, EveFleet
from fleets.tasks import (
    TRIBE_FLEETS_FOOTER,
    TRIBE_FLEETS_HEADING,
    _tribe_fleet_line,
    get_fleet_emoji,
)

NO_LOCATION = "No Location"
# How long after its start time an active fleet is still listed.
FORMING_FOR = timedelta(hours=12)
# Custom emoji only render on the alliance server.
CUSTOM_EMOJI = re.compile(r"<a?:\w+:\d+> ?")


def schedule_payload(rows: list) -> dict:
    now = timezone.now()
    rules = [rule_of(row) for row in rows]
    candidates = list(_candidates(now))
    commanders = primary_characters_for_users(
        fleet.created_by_id for fleet in candidates
    )
    alliance_group = alliance_group_id()
    # A rule that isn't a campaign's puts the message in front of readers a
    # narrower audience's objective isn't for.
    campaign_only = all(r.owner in CAMPAIGN_OWNERS for r in rules)
    fleets = []
    for fleet in candidates:
        commander = commanders.get(fleet.created_by_id)
        facts = fleet_facts(
            fleet, commander=commander, alliance_group=alliance_group
        )
        if any(lists(r, facts, now) for r in rules):
            show_objective = campaign_only or facts.audience_open_to_alliance
            fleets.append((fleet, commander, show_objective))
    channel = rows[0].channel
    relay = all(r.owner == Owner.CAMPAIGN_ALLY for r in rules)
    campaign = _shared_campaign(rows)

    head = "## Fleet Schedule"
    if campaign:
        head += f" · {campaign.name}"
    content = _fit(head + "\n", _entries(fleets))
    if channel.guild.guild_id != settings.DISCORD_GUILD_ID:
        content = CUSTOM_EMOJI.sub("", content)
    board_url = (
        campaign_url(campaign, "fleets")
        if campaign
        and (relay or channel.guild.guild_id != settings.DISCORD_GUILD_ID)
        else upcoming_fleets_url()
    )
    return {
        "content": content,
        "allowed_mentions": NO_MENTIONS,
        "components": [
            {
                "type": 1,
                "components": [
                    _link("View Fleet Board", board_url),
                    _link(
                        "New Player Instructions", new_player_fleet_guide_url()
                    ),
                ],
            }
        ],
    }


def schedule_standing(row) -> str:
    """Whether the rule's schedule is kept up, frozen or removed."""
    if row.campaign_link_id:
        campaign = row.campaign_link.campaign
    else:
        campaign = row.campaign
    if row.owner == Owner.CORPORATION and not bot_in_channel(row):
        # Nothing to post to until the server is set up again.
        return registry.FROZEN
    if campaign is None:
        return registry.LIVE
    if campaign.status not in POSTING_STATUSES:
        return registry.FROZEN
    if campaign.undisclosed and row.owner not in CAMPAIGN_OWNERS:
        # Only its managers and coordinators may know of it.
        return registry.REVOKED
    if row.owner == Owner.CAMPAIGN_ALLY and (
        # A draft campaign posts to its coordination server only.
        campaign.status not in RUNNING
        or not disclosure.coordinator_may(campaign, "fleets")
        or not rule_of(row).active
    ):
        return registry.REVOKED
    return registry.LIVE


def _link(label: str, url: str) -> dict:
    return {"type": 2, "style": 5, "label": label, "url": url}


def _candidates(now):
    return (
        EveFleet.objects.filter(invite_only=False)
        .exclude(type__in=CAMPAIGN_FLEET_TYPES)
        .exclude(status__in=("cancelled", "complete"))
        # Older fleets can stay "active" after their instance ended.
        .filter(
            Q(start_time__gte=now)
            | Q(status="active", start_time__gte=now - FORMING_FOR)
        )
        .select_related(
            "location",
            "audience",
            "created_by",
            "doctrine",
            "host_group__tribe",
            "campaign__ally_fleet_audience",
        )
        .prefetch_related(
            "audience__groups", "campaign__ally_fleet_audience__groups"
        )
        .order_by("start_time", "id")
    )


def _shared_campaign(rows):
    """The campaign every rule on the channel is narrowed to."""
    found = set()
    for row in rows:
        if row.campaign_link_id:
            found.add(row.campaign_link.campaign)
        else:
            found.add(row.campaign)
    return found.pop() if len(found) == 1 else None


def _line(fleet, commander, show_objective: bool) -> str:
    """Emoji, EVE time, local time, FC; then the objective where its readers
    may see it, and whether it is forming now. Replaces the campaign board's line once it moves here.
    """
    emoji = get_fleet_emoji(fleet.type)
    when = fleet.start_time.strftime("%Y-%m-%d %H:%M")
    stamp = int(fleet.start_time.timestamp())
    prefix = emoji + " " if emoji else ""
    line = f"- {prefix}{when} EVE (<t:{stamp}>)"
    if commander:
        line += f" {commander.character_name}"
    if fleet.objective and show_objective:
        line += f" · {fleet.objective}"
    if fleet.status == "active":
        line += " · **forming now**"
    return line + "\n"


def _entries(fleets) -> list[tuple[str, bool]]:
    """(line, is a fleet) in message order."""
    by_location: dict[str, list[str]] = {}
    tribe = []
    for fleet, commander, show_objective in fleets:
        if fleet.host_group_id:
            tribe.append(_tribe_fleet_line(fleet, commander))
            continue
        location = fleet.formup_location
        name = location.location_name if location else NO_LOCATION
        by_location.setdefault(name, []).append(
            _line(fleet, commander, show_objective)
        )
    entries = []
    for name in sorted(by_location, key=lambda n: (n == NO_LOCATION, n)):
        entries.append((f"\n**{name}**\n", False))
        entries.extend((line, True) for line in by_location[name])
    if tribe:
        entries.append((f"\n{TRIBE_FLEETS_HEADING}", False))
        entries.extend((line, True) for line in tribe)
    return entries


def _fit(head: str, entries: list[tuple[str, bool]]) -> str:
    """As many lines as fit in one Discord message, then how many fleets
    were left out. A heading is never left without a fleet under it."""
    if not entries:
        return head + NO_FLEETS_LINE
    total = sum(is_fleet for _, is_fleet in entries)
    foot = ""
    if any(line.endswith(TRIBE_FLEETS_HEADING) for line, _ in entries):
        foot = TRIBE_FLEETS_FOOTER
    budget = DISCORD_MESSAGE_LIMIT - len(head) - len(foot)
    budget -= len(f"…and {total} more\n")
    if sum(len(line) for line, _ in entries) <= budget:
        return (head + "".join(line for line, _ in entries) + foot).rstrip()

    shown, pending, used, fleets = [], [], 0, 0
    for line, is_fleet in entries:
        pending.append(line)
        if not is_fleet:
            continue
        size = sum(len(part) for part in pending)
        if used + size > budget:
            break
        shown += pending
        pending, used, fleets = [], used + size, fleets + 1
    body = "".join(shown) + f"…and {total - fleets} more\n"
    if any(line.endswith(TRIBE_FLEETS_HEADING) for line in shown):
        body += foot
    return (head + body).rstrip()
