"""What the campaign bot posts to Discord, and where.

Four channels, each picked on the coordination server (``Campaign``) and on
every server a coordinator linked (``CampaignDiscordLink``), mirrored into
forwarding rules (``services.forwarding_rules``):

| Slot | Posts | Ping |
| --- | --- | --- |
| intel | one line per new structure and per new timer | none |
| timers | one message with every upcoming timer, edited in place | none |
| schedule | one message with every fleet form-up, edited in place | none |
| fleets | one message when a campaign fleet starts forming | @everyone |

A linked server only gets what its coordinators may see
(``Campaign.coordinator_scopes``): structures for structure intel, timers
for timer intel and the timerboard, fleets for the schedule and the pings.

Single posts go through ``discord.outbox`` after the transaction commits.
The timerboard and the schedule are channel boards
(``discord.forwarding.boards``): one message per channel, edited in place.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from django.db.models import Q
from django.utils import timezone

from app.links import site_url
from campaigns.constants import STRUCTURE_TYPE_IDS
from campaigns.models import (
    Campaign,
    CampaignStatus,
    CampaignStructure,
    StructureAffiliation,
)
from campaigns.services import disclosure
from campaigns.services.forwarding_rules import SLOT_EVENTS
from campaigns.services.discord_link_access import link_is_active
from campaigns.services.structures import structure_affiliation
from campaigns.services.tickers import alliance_tickers, owner_alliance
from campaigns.services.timers import TYPE_NAMES, timer_stage
from discord.models import DiscordChannelForwardingRule
from discord.forwarding.matching import RUNNING, Event

logger = logging.getLogger(__name__)

# The intel kinds, each its own event.
TOPIC_EVENTS = {
    "structures": Event.STRUCTURE_INTEL,
    "timers": Event.TIMER_INTEL,
}

INTEL = "intel"
TIMERS = "timers"
SCHEDULE = "schedule"
FLEETS = "fleets"
SLOTS = (INTEL, TIMERS, SCHEDULE, FLEETS)

# Campaign statuses the bot posts for: planning and running, not finished.
POSTING_STATUSES = (
    CampaignStatus.DRAFT,
    CampaignStatus.SCHEDULED,
    CampaignStatus.ACTIVE,
    CampaignStatus.PAUSED,
)

DISCORD_MESSAGE_LIMIT = 2000
NO_MENTIONS = {"parse": []}
EVERYONE = {"parse": ["everyone"]}

STATE_LABELS = {
    "anchoring": "Anchoring",
    "unanchoring": "Unanchoring",
    "armor": "Armor",
    "hull": "Hull",
}
SIDE_HEADINGS = (
    (StructureAffiliation.HOSTILE, "Enemy timers"),
    (StructureAffiliation.FRIENDLY, "Friendly timers"),
    (StructureAffiliation.NEUTRAL, "Other timers"),
)


@dataclass(frozen=True)
class Destination:
    channel_id: int
    # A coordinator's server: the fleet ping links to the campaign page,
    # not to a fleet page only alliance members can open.
    relay: bool


def _slot_scope(slot: str, topic: str = "") -> str:
    if slot == INTEL:
        return topic
    return TIMERS if slot == TIMERS else FLEETS


def _slot_events(slot: str, topic: str) -> tuple:
    if topic:
        return (TOPIC_EVENTS[topic],)
    return SLOT_EVENTS[slot]


def destinations(
    campaign: Campaign, slot: str, topic: str = ""
) -> list[Destination]:
    """Channels registered for ``slot``. ``topic`` is the intel kind
    (``structures`` or ``timers``) and decides what a linked server gets."""
    if campaign.status not in POSTING_STATUSES:
        return []
    rows = DiscordChannelForwardingRule.objects.filter(
        event__in=_slot_events(slot, topic), paused_at__isnull=True
    ).select_related("channel", "campaign_link__linked_by")
    found = {}
    for row in rows.filter(campaign=campaign).order_by("pk"):
        found[row.channel.channel_id] = False
    # A draft campaign posts to its coordination server only.
    if campaign.status in RUNNING and disclosure.coordinator_may(
        campaign, _slot_scope(slot, topic)
    ):
        for row in rows.filter(campaign_link__campaign=campaign).order_by(
            "pk"
        ):
            if link_is_active(row.campaign_link):
                found.setdefault(row.channel.channel_id, True)
    return [Destination(channel, relay) for channel, relay in found.items()]


def campaign_url(campaign: Campaign, tab: str = "") -> str:
    return site_url(
        f"/campaigns/{campaign.slug}/" + (f"#{tab}" if tab else "")
    )


def _when(at) -> str:
    stamp = int(at.timestamp())
    when = at.strftime("%Y-%m-%d %H:%M")
    return f"{when} EVE (<t:{stamp}:R>)"


def clip(lines: list[str], head: str, foot: str = "", limit: int = 0) -> str:
    """``head`` and as many lines as fit in one Discord message, then an
    "…and N more" line."""
    budget = (limit or DISCORD_MESSAGE_LIMIT) - len(head) - len(foot) - 1
    shown = []
    used = 0
    for index, line in enumerate(lines):
        left = len(lines) - index - 1
        more = len(f"…and {left} more\n") if left else 0
        if used + len(line) + more > budget:
            shown.append(f"…and {len(lines) - index} more\n")
            break
        shown.append(line)
        used += len(line)
    return (head + "".join(shown) + foot).rstrip()


def _button(label: str, url: str) -> list[dict]:
    return [
        {
            "type": 1,
            "components": [
                {"type": 2, "style": 5, "label": label, "url": url}
            ],
        }
    ]


# --- Intel ---------------------------------------------------------------

IMAGE_SERVER = "https://images.evetech.net"
SIDE_WORDS = {
    StructureAffiliation.HOSTILE: "Enemy",
    StructureAffiliation.FRIENDLY: "Friendly",
    StructureAffiliation.NEUTRAL: "Neutral",
}
# Embed edge colour by side: fleet red, alliance blue, slate.
SIDE_COLORS = {
    StructureAffiliation.HOSTILE: 0xB91C1C,
    StructureAffiliation.FRIENDLY: 0x2B6CB0,
    StructureAffiliation.NEUTRAL: 0x4A5568,
}
FITTING_FIELD_LIMIT = 1000


def _owner(structure: CampaignStructure) -> str:
    alliance_id, alliance_name = owner_alliance(structure)
    if alliance_id:
        ticker = alliance_tickers([alliance_id], structure.campaign).get(
            alliance_id
        )
        if ticker:
            return f"[{ticker}]"
    return alliance_name or structure.corporation_name or "Unknown owner"


def _side(structure: CampaignStructure | None) -> str:
    if structure is None:
        return StructureAffiliation.NEUTRAL
    return structure_affiliation(structure)


def _type_id(structure_type: str, structure=None) -> int | None:
    if structure is not None and structure.type_id:
        return int(structure.type_id)
    return STRUCTURE_TYPE_IDS.get(structure_type)


def _named(name: str, ticker: str = "") -> str:
    return f"{name} [{ticker}]" if ticker and name else name or ticker


def _recorded_by(user) -> str:
    if user is None:
        return ""
    # pylint: disable-next=import-outside-toplevel
    from eveonline.helpers.characters.characters import (
        user_primary_character,
    )

    character = user_primary_character(user)
    return character.character_name if character else user.username


def _timer_text(timer) -> str:
    _, final = timer_stage(timer.type, timer.state)
    state = STATE_LABELS.get(timer.state, timer.state.title())
    stamp = int(timer.timer.timestamp())
    marker = " (final)" if final else ""
    when = timer.timer.strftime("%Y-%m-%d %H:%M")
    return (
        f"{state}{marker}\n" f"{when} EVE\n" f"<t:{stamp}:F> · <t:{stamp}:R>"
    )


def _sent_by(timer) -> str:
    """The party outside the alliance that sent it with a timer token."""
    if not timer.submitted_via_id:
        return ""
    return f"{timer.submitted_via.party_name} (timer API)"


def _intel_embed(
    campaign: Campaign,
    *,
    heading: str,
    structure: CampaignStructure | None,
    timer=None,
) -> dict:
    """One structure (and its timer) with everything we know about it."""
    structure_type = structure.structure_type if structure else timer.type
    type_name = TYPE_NAMES.get(structure_type, structure_type)
    name = structure.name if structure else timer.name
    system = structure.system_name if structure else timer.system_name
    side = _side(structure)

    fields = []

    def add(label: str, value, inline: bool = True) -> None:
        if value not in (None, ""):
            fields.append(
                {"name": label, "value": str(value)[:1024], "inline": inline}
            )

    if timer is not None:
        add("Timer", _timer_text(timer), inline=False)
        add("Sent by", _sent_by(timer))
    add("Side", SIDE_WORDS[side])
    add("System", system)
    add("Type", type_name)

    author = None
    if structure is not None:
        alliance_id, alliance_name = owner_alliance(structure)
        tickers = alliance_tickers(
            [alliance_id, structure.related_alliance_id], campaign
        )
        add("Corporation", structure.corporation_name)
        add(
            "Alliance",
            _named(
                structure.alliance_name, tickers.get(structure.alliance_id)
            ),
        )
        if structure.related_alliance_name:
            add(
                "Affiliated with",
                _named(
                    structure.related_alliance_name,
                    tickers.get(structure.related_alliance_id),
                ),
            )
        add("Status", structure.get_status_display())
        if structure.reinforce_hour is not None:
            add("Reinforce hour", f"{structure.reinforce_hour:02d}:00 EVE")
        add("Source", structure.get_source_display())
        add("Recorded by", _recorded_by(structure.created_by))
        if structure.fitting.strip():
            fitting = structure.fitting.strip()
            if len(fitting) > FITTING_FIELD_LIMIT:
                fitting = fitting[: FITTING_FIELD_LIMIT - 1] + "…"
            add("Fitting", f"```\n{fitting}\n```", inline=False)
        if alliance_id:
            ticker = tickers.get(alliance_id)
            author = {
                "name": _named(alliance_name, ticker),
                "icon_url": f"{IMAGE_SERVER}/alliances/{alliance_id}"
                "/logo?size=64",
            }
        elif structure.corporation_id:
            author = {
                "name": structure.corporation_name,
                "icon_url": f"{IMAGE_SERVER}/corporations/"
                f"{structure.corporation_id}/logo?size=64",
            }
    else:
        add("Alliance", timer.alliance_name)
        add("Corporation", timer.corporation_name)
        add("Recorded by", _recorded_by(timer.created_by))

    tab = "timers" if timer is not None else "structures"
    embed = {
        "title": f"{type_name} · {name}"[:256],
        "url": campaign_url(campaign, tab),
        "description": f"{heading} for **{campaign.name}**",
        "color": SIDE_COLORS[side],
        "fields": fields,
        "footer": {"text": campaign.name},
        "timestamp": timezone.now().isoformat(),
    }
    type_id = _type_id(structure_type, structure)
    if type_id:
        embed["thumbnail"] = {
            "url": f"{IMAGE_SERVER}/types/{type_id}/render?size=128"
        }
    if author:
        embed["author"] = author
    return embed


def structure_intel(structure: CampaignStructure) -> dict:
    campaign = structure.campaign
    return {
        "embeds": [
            _intel_embed(
                campaign, heading="New structure", structure=structure
            )
        ],
        "allowed_mentions": NO_MENTIONS,
        "components": _button(
            "Open structures", campaign_url(campaign, "structures")
        ),
    }


def timer_intel(campaign: Campaign, timer) -> dict:
    structure = (
        CampaignStructure.objects.filter(campaign=campaign, timer=timer)
        .order_by("-id")
        .first()
    )
    return {
        "embeds": [
            _intel_embed(
                campaign, heading="New timer", structure=structure, timer=timer
            )
        ],
        "allowed_mentions": NO_MENTIONS,
        "components": _button("Open timers", campaign_url(campaign, "timers")),
    }


# --- Timerboard ----------------------------------------------------------


def upcoming_timers(campaign: Campaign) -> list[tuple[object, object]]:
    """(timer, structure or None) for every timer still to come."""
    # Imported here: structures imports campaigns at load time.
    from structures.models import EveStructureTimer  # pylint: disable=C0415

    structures = {
        s.timer_id: s
        for s in campaign.structures.filter(timer__isnull=False)
        .select_related("campaign")
        .order_by("id")
    }
    timers = (
        EveStructureTimer.objects.filter(
            Q(campaign=campaign) | Q(id__in=list(structures))
        )
        .filter(timer__gt=timezone.now())
        .distinct()
        .order_by("timer")
    )
    return [(timer, structures.get(timer.id)) for timer in timers]


def timerboard(campaign: Campaign) -> dict:
    parties = list(campaign.parties.all())
    by_side: dict[str, list[str]] = {side: [] for side, _ in SIDE_HEADINGS}
    for timer, structure in upcoming_timers(campaign):
        side = (
            structure_affiliation(structure, parties)
            if structure
            else StructureAffiliation.NEUTRAL
        )
        by_side[side].append(
            timer_line(
                timer,
                name=structure.name if structure else None,
                owner=_owner(structure) if structure else timer.alliance_name,
            )
        )

    lines = []
    for side, heading in SIDE_HEADINGS:
        if by_side[side]:
            lines.append(f"### {heading}\n")
            lines.extend(by_side[side])
    return timers_message(
        f"## {campaign.name} · Timers\n",
        lines,
        campaign_url(campaign, "timers"),
    )


def timer_line(timer, *, owner: str | None, name: str | None = None) -> str:
    _, final = timer_stage(timer.type, timer.state)
    state = STATE_LABELS.get(timer.state, timer.state.title())
    marker = " (final)" if final else ""
    return (
        f"- {_when(timer.timer)} · {timer.system_name} · "
        f"{TYPE_NAMES.get(timer.type, timer.type)} "
        f"**{name or timer.name}** · "
        f"{state}{marker}" + (f" · {owner}" if owner else "") + "\n"
    )


def timers_message(head: str, lines: list[str], url: str) -> dict:
    if not lines:
        lines = ["No upcoming timers.\n"]
    stamp = int(timezone.now().timestamp())
    return {
        "content": clip(lines, head, f"-# Updated <t:{stamp}:R>"),
        "allowed_mentions": NO_MENTIONS,
        "components": _button("Open timers", url),
    }


# --- Fleet schedule and pings --------------------------------------------


NO_FLEETS_LINE = "- No upcoming fleets, go touch grass you nerd"


def campaign_ping_payload(
    campaign: Campaign,
    *,
    fleet_id: int,
    fleet_type: str,
    location_name: str | None,
    fc,
    alt,
    description: str,
    voice: tuple[str | None, str | None],
    voice_channel_name: str = "",
    relay: bool,
    objective: str | None = None,
) -> dict:
    """The alliance start ping ("INCOMING PING TRANSMISSION..."), with the
    campaign as the audience. A coordinator's server (``relay``) gets the
    campaign page for "View Fleet Information", since the fleet page is
    members only, and our voice channel as a link: a mention of it shows as
    #unknown on another server. The fleet form's preview builds it too."""
    # pylint: disable-next=import-outside-toplevel
    from fleets.notifications import get_fleet_discord_notification

    voice_line, voice_url = voice
    if relay and voice_line and voice_line.startswith("<#") and voice_url:
        label = voice_channel_name or "Voice"
        voice_line = f"[{label}]({voice_url})"
    payload = get_fleet_discord_notification(
        fleet_id=fleet_id,
        fleet_type=fleet_type,
        fleet_location=location_name or "Ask FC",
        fleet_audience=campaign.name,
        fleet_commander_name=fc.character_name if fc else "",
        fleet_commander_id=fc.character_id if fc else 0,
        fleet_commander_in_game_name=alt.character_name if alt else None,
        fleet_description=description,
        fleet_objective=objective,
        fleet_voice_channel=voice_line,
        fleet_voice_channel_link=voice_url,
        content="@everyone",
    )
    if relay:
        for button in payload["components"][0]["components"]:
            if button["label"] == "View Fleet Information":
                button["url"] = campaign_url(campaign, "fleets")
    payload["allowed_mentions"] = EVERYONE
    return payload


def fleet_ping(fleet, relay: bool) -> dict:
    """A campaign fleet's start ping (``campaign_ping_payload``)."""
    # pylint: disable-next=import-outside-toplevel
    from fleets.helpers.voice_channels import ping_voice

    location = fleet.formup_location
    return campaign_ping_payload(
        fleet.campaign,
        fleet_id=fleet.id,
        fleet_type=fleet.get_type_display(),
        location_name=location.location_name if location else None,
        fc=fleet.fleet_commander,
        alt=fleet.fleet_commander_alt,
        description=fleet.description,
        objective=fleet.objective,
        voice=ping_voice(fleet),
        voice_channel_name=fleet.voice_channel_name,
        relay=relay,
    )


# --- Sending -------------------------------------------------------------


def _queue(destination: Destination, payload: dict, context: str) -> None:
    # pylint: disable-next=import-outside-toplevel
    from discord.outbox import queue_channel_message

    queue_channel_message(
        destination.channel_id, payload=payload, context=context
    )


def announce_structure(structure: CampaignStructure) -> None:
    for destination in destinations(structure.campaign, INTEL, "structures"):
        _queue(
            destination,
            structure_intel(structure),
            f"campaign {structure.campaign_id} structure {structure.id}",
        )


def announce_timer(campaign: Campaign, timer) -> None:
    for destination in destinations(campaign, INTEL, "timers"):
        _queue(
            destination,
            timer_intel(campaign, timer),
            f"campaign {campaign.id} timer {timer.id}",
        )


def has_board(campaign: Campaign, kind: str) -> bool:
    """Whether any channel is registered for the campaign's board. Asked of
    every status, so a board an ally just lost is taken down."""
    return (
        DiscordChannelForwardingRule.objects.filter(
            event__in=SLOT_EVENTS[kind]
        )
        .filter(Q(campaign=campaign) | Q(campaign_link__campaign=campaign))
        .exists()
    )


def queue_board_refresh(campaign_id: int, kind: str) -> None:
    """Refresh one board after the transaction commits."""
    # pylint: disable=import-outside-toplevel
    from campaigns.tasks import refresh_campaign_board
    from discord.outbox import on_commit_enqueue

    on_commit_enqueue(
        refresh_campaign_board,
        (campaign_id, kind),
        context=f"campaign {campaign_id} {kind} board",
        countdown=2,
    )


def queue_all_board_refreshes(campaign_id: int) -> None:
    """After channels change: post the boards to new channels and take
    them out of channels no longer picked."""
    for kind in (TIMERS, SCHEDULE):
        queue_board_refresh(campaign_id, kind)
