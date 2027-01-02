"""What a fleet's scouting post says: Discord's Components V2, which allow a
button beside each row (docs/design/scouting-posts/README.md).

Such a message has no ``content`` or ``embeds``, and holds 40 components and
4,000 characters.
"""

from __future__ import annotations

from datetime import datetime

from eveuniverse.models import EveSolarSystem

from app.links import fleet_scouting_url
from discord.models import DiscordUser
from eveonline.helpers.characters.identity import primary_refs_for_users
from fittings.models import placements_of
from fittings.variant import DoctrineVariant
from fleets.helpers.composition import ROLE_ORDER
from fleets.helpers.scouting import capitals_found
from fleets.models import EveFleet, EveFleetScoutReport, EveFleetScoutRequest
from fleets.notifications import scout_result
from notifications.discord_format import escape_markdown

# The message flag that says it is made of components.
IS_COMPONENTS_V2 = 1 << 15
ACTION_ROW, BUTTON, SELECT, SECTION, TEXT, THUMBNAIL = 1, 2, 3, 9, 10, 11
SEPARATOR, CONTAINER = 14, 17
GREY, LINK = 2, 5
COLOR = 0xB7321E

MAX_COMPONENTS = 40
# Of Discord's 4,000, the rest is for the ping line and "and 3 more".
MAX_CHARACTERS = 3900
# A row with a button is three components. Past ten, one menu.
MAX_BUTTONS = 10
MAX_OPTIONS = 25

# The bot answers these: keep them the same as bot/app/custom_ids.py.
TAKE_CUSTOM_ID_PREFIX = "fleet_scout_take:"
MENU_CUSTOM_ID_PREFIX = "fleet_scout_menu:"


def take_custom_id(request_id: int) -> str:
    return f"{TAKE_CUSTOM_ID_PREFIX}{int(request_id)}"


def menu_custom_id(fleet_id: int) -> str:
    return f"{MENU_CUSTOM_ID_PREFIX}{int(fleet_id)}"


def fleet_name(fleet: EveFleet) -> str:
    return " ".join(fleet.objective.split())[:200] or f"fleet {fleet.pk}"


def count_open(requests: list[EveFleetScoutRequest]) -> int:
    return sum(request.taken_by_id is None for request in requests)


def _text(content: str) -> dict:
    return {"type": TEXT, "content": content}


def _section(content: str, accessory: dict) -> dict:
    return {
        "type": SECTION,
        "components": [_text(content)],
        "accessory": accessory,
    }


def _ago(moment: datetime) -> str:
    """Discord counts it itself, so it needs no edit."""
    return f"<t:{int(moment.timestamp())}:R>"


def _mentions(user_ids: set[int]) -> dict[int, str]:
    """User id -> their Discord mention, or their main's name."""
    found = {
        user_id: escape_markdown(name)
        for user_id, (_, name) in primary_refs_for_users(user_ids).items()
    }
    return found | {
        user_id: f"<@{discord_id}>"
        for user_id, discord_id in DiscordUser.objects.filter(
            user_id__in=user_ids
        ).values_list("user_id", "id")
    }


def scout_mention(user_id: int) -> str:
    return _mentions({user_id}).get(user_id, "")


def _picture(fleet: EveFleet, fc: tuple[int, str] | None) -> str:
    """The first ship of the fleet's doctrine, or the FC."""
    ships = (
        placements_of(
            fleet.doctrine, fleet.variant or DoctrineVariant.OPEN
        ).values_list("role", "fitting__name", "fitting__ship_id")
        if fleet.doctrine_id
        else ()
    )
    first = min(
        ships,
        key=lambda ship: (ROLE_ORDER.get(ship[0], 9), ship[1]),
        default=None,
    )
    if first:
        return f"https://images.evetech.net/types/{first[2]}/render?size=128"
    if fc:
        return (
            f"https://images.evetech.net/characters/{fc[0]}/portrait?size=128"
        )
    return ""


def _header(fleet: EveFleet, over: bool) -> dict:
    fc = primary_refs_for_users([fleet.created_by_id or 0]).get(
        fleet.created_by_id
    )
    lines = [
        f"### [Scouting for {escape_markdown(fleet_name(fleet))}]"
        f"({fleet_scouting_url(fleet.pk)})"
    ]
    if fc:
        lines.append(escape_markdown(fc[1]))
    if fleet.status == "cancelled":
        lines.append("Fleet cancelled")
    elif over:
        lines.append("Fleet over")
    else:
        lines.append(f"{fleet.start_time:%a %H:%M} EVE")
        lines.append(f"-# {_ago(fleet.start_time)}")
    picture = _picture(fleet, fc)
    if not picture:
        return _text("\n".join(lines))
    return _section(
        "\n".join(lines), {"type": THUMBNAIL, "media": {"url": picture}}
    )


def _result(request: EveFleetScoutRequest, report: EveFleetScoutReport) -> str:
    watched = None
    if request.alliance_id and report.resolved:
        watched = report.alliances.get(str(request.alliance_id), 0)
    return scout_result(
        watched=watched,
        system=report.system_name,
        pilots=report.pilots,
        resolved=report.resolved,
        hostile=report.hostile,
        here=not request.alliance_id,
        capitals=capitals_found(request, report),
    )


def _regions(requests: list[EveFleetScoutRequest]) -> dict[int, str]:
    return dict(
        EveSolarSystem.objects.filter(
            id__in=[row.solar_system_id for row in requests]
        ).values_list("id", "eve_constellation__eve_region__name")
    )


def _fitting(rows: list[str], room: int) -> str:
    """As many rows as there is room for."""
    kept: list[str] = []
    for row in rows:
        room -= len(row) + 1
        if room < 0:
            return "\n".join([*kept, f"-# and {len(rows) - len(kept)} more"])
        kept.append(row)
    return "\n".join(kept)


def _characters(components: list[dict]) -> int:
    return sum(
        len(component.get("content", ""))
        + _characters(component.get("components", []))
        for component in components
    )


def count_components(components: list[dict]) -> int:
    return sum(
        1
        + count_components(component.get("components", []))
        + ("accessory" in component)
        for component in components
    )


def _open_rows(
    fleet: EveFleet, waiting: list[tuple[EveFleetScoutRequest, str, str]]
) -> list[dict]:
    """Requests without a scout: a button each, or names and one menu."""
    if len(waiting) <= MAX_BUTTONS:
        return [
            _section(
                f"{title}\n-# {under}" if under else title,
                {
                    "type": BUTTON,
                    "style": GREY,
                    "label": "Take",
                    "custom_id": take_custom_id(request.pk),
                },
            )
            for request, title, under in waiting
        ]
    return [
        _text(_fitting([title for _, title, _ in waiting], 2000)),
        {
            "type": ACTION_ROW,
            "components": [
                {
                    "type": SELECT,
                    "custom_id": menu_custom_id(fleet.pk),
                    "placeholder": "Take one",
                    "options": [
                        {
                            "label": request.title[:100],
                            "value": str(request.pk),
                        }
                        for request, _, _ in waiting[:MAX_OPTIONS]
                    ],
                }
            ],
        },
    ]


def layout(
    fleet: EveFleet,
    requests: list[EveFleetScoutRequest],
    reports: list[EveFleetScoutReport],
    *,
    over: bool,
    results: bool,
) -> dict | None:
    """The post's container, or None when there is nothing to show.
    ``results`` is False where more than Recon reads along."""
    last = {report.request_id: report for report in reports}
    if over:
        requests = [row for row in requests if row.pk in last]
    if not requests:
        return None
    names = _mentions(
        {row.taken_by_id for row in requests if row.taken_by_id}
        | {row.user_id for row in last.values() if row.user_id}
    )
    regions = _regions(requests)
    waiting, on_it, reported = [], [], []
    for request in requests:
        report = last.get(request.pk)
        title = f"**{escape_markdown(request.title[:100])}**"
        if report:
            scout = names.get(report.user_id, "A scout")
            title += f" {_result(request, report)}" if results else ""
            under = scout + ("" if results else " reported")
            under += f", {_ago(report.created_at)}"
        elif request.taken_by_id:
            under = f"{names.get(request.taken_by_id, 'A scout')} is on it"
        elif request.alliance_id:
            under = "Where are they?"
        else:
            under = regions.get(request.solar_system_id) or ""
        if not request.taken_by_id and not over:
            waiting.append((request, title, under))
        elif report:
            reported.append((report.created_at, f"{title}\n-# {under}"))
        else:
            on_it.append((request.active_at, f"{title}\n-# {under}"))
    # Newest first.
    taken = [
        row
        for rows in (on_it, reported)
        for _, row in sorted(rows, key=lambda row: row[0], reverse=True)
    ]

    line = {"type": SEPARATOR}
    parts = [_header(fleet, over), line]
    if waiting:
        parts += _open_rows(fleet, waiting)
    if taken:
        parts += [line] if waiting else []
        parts.append(
            _text(_fitting(taken, MAX_CHARACTERS - _characters(parts)))
        )
    last_row = {
        "type": ACTION_ROW,
        "components": [
            {
                "type": BUTTON,
                "style": LINK,
                "label": "Open scouting",
                "url": fleet_scouting_url(fleet.pk),
            }
        ],
    }
    # Ten buttons, scouts and a ping are one too many: that line goes.
    if count_components([*parts, line, last_row]) + 2 <= MAX_COMPONENTS:
        parts.append(line)
    parts.append(last_row)
    return {"type": CONTAINER, "accent_color": COLOR, "components": parts}


def with_ping(container: dict, mention: str, waiting: int) -> dict:
    """The whole message. It notifies the role in ``mention`` and nobody
    else; ``waiting`` is how many a reminder says still need a scout."""
    need = "needs" if waiting == 1 else "need"
    told = f"{waiting} still {need} a scout" if waiting else ""
    line = " ".join(filter(None, (mention, told)))
    allowed: dict = {"parse": []}
    if mention:
        # <@&id>
        allowed["roles"] = [mention[3:-1]]
    return {
        "flags": IS_COMPONENTS_V2,
        "allowed_mentions": allowed,
        "components": [*([_text(line)] if line else []), container],
    }
