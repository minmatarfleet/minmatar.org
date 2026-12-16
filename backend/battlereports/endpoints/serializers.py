"""Report rows and payloads for the endpoints."""

from __future__ import annotations

from collections import Counter

from eveonline.helpers.characters.characters import user_primary_character
from eveuniverse.models import EveSolarSystem

from battlereports.models import BattleReport
from battlereports.services import access
from battlereports.services.report import pilot_count, report_sides
from fleets.helpers.fights.rounds import parse_time

ZKILL_RELATED = "https://zkillboard.com/related/{system}/{hour}/"


def creator_name(report: BattleReport, mains: dict | None = None) -> str:
    user = report.created_by
    if user is None:
        return ""
    if mains is not None:
        character = mains.get(user.id)
    else:
        character = user_primary_character(user)
    return character.character_name if character else user.username


def _system_rows(ids, names: dict | None = None) -> list[dict]:
    names = names or {}
    missing = [i for i in ids if str(i) not in names]
    if missing:
        names = {
            **names,
            **{
                str(i): n
                for i, n in EveSolarSystem.objects.filter(
                    id__in=missing
                ).values_list("id", "name")
            },
        }
    return [{"id": i, "name": names.get(str(i)) or f"System {i}"} for i in ids]


def list_item(report: BattleReport, user, mains: dict) -> dict:
    return {
        "slug": report.slug,
        "title": report.title,
        "status": report.status,
        "visibility": report.visibility,
        "killmail_count": report.killmail_count,
        "isk_destroyed": report.isk_destroyed,
        "started_at": report.started_at,
        "systems": _system_rows(
            report.system_ids, (report.names or {}).get("systems")
        ),
        "created_by_name": creator_name(report, mains),
        "created_at": report.created_at,
        "can_manage": access.may_manage(user, report),
    }


def _zkill_url(rows: list[dict]) -> str:
    if not rows:
        return ""
    hours = Counter(
        (row["system"], parse_time(row["t"]).strftime("%Y%m%d%H00"))
        for row in rows
    )
    (system, hour), _ = hours.most_common(1)[0]
    return ZKILL_RELATED.format(system=system, hour=hour)


def full(report: BattleReport, user) -> dict:
    rows = report.killmails or []
    names = report.names or {}
    sides, killmails, systems, activity = report_sides(
        rows, names, report.sides
    )
    times = [parse_time(row["t"]) for row in rows]
    sources = report.sources or {}
    system_names = names.get("systems") or {}
    return {
        "slug": report.slug,
        "title": report.title,
        "description": report.description,
        "visibility": report.visibility,
        "status": report.status,
        "error": report.error,
        "incomplete": report.incomplete,
        "created_by_name": creator_name(report),
        "created_at": report.created_at,
        "built_at": report.built_at,
        "can_manage": access.may_manage(user, report),
        "fights": [
            {
                "systems": _system_rows(fight["systems"], system_names),
                "start": fight["start"],
                "end": fight["end"],
            }
            for fight in sources.get("fights") or []
        ],
        "url": sources.get("url") or "",
        "killmail_ids": len(sources.get("killmail_ids") or []),
        "start": min(times) if times else None,
        "end": max(times) if times else None,
        "minutes": (
            round((max(times) - min(times)).total_seconds() / 60)
            if times
            else 0
        ),
        "pilots": pilot_count(rows),
        "isk_destroyed": sum(row["isk"] or 0 for row in rows),
        "systems": systems,
        "custom_sides": bool(report.sides),
        "sides": sides,
        "killmails": killmails,
        "activity": activity,
        "zkill_url": _zkill_url(rows),
    }
