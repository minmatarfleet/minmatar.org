"""Report rows and payloads for the endpoints."""

from __future__ import annotations

from collections import Counter
from urllib.parse import urlparse

from app.cache import cache_get, cache_set

from eveonline.helpers.characters.characters import user_primary_character
from eveuniverse.models import EveSolarSystem

from battlereports.models import BattleReport
from battlereports.services import access
from battlereports.services.report import pilot_count, report_sides
from fleets.helpers.fights.rounds import parse_time

ZKILL_RELATED = "https://zkillboard.com/related/{system}/{hour}/"
BRTOOLS_RELATED = "https://br.evetools.org/related/{system}/{hour}"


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


def list_system_names(reports) -> dict[str, str]:
    """System names for a page of reports, in one query: the list never
    loads a report's snapshot or names."""
    ids = {i for report in reports for i in report.system_ids or []}
    return {
        str(system_id): name
        for system_id, name in EveSolarSystem.objects.filter(
            id__in=ids
        ).values_list("id", "name")
    }


def list_item(
    report: BattleReport, user, mains: dict, system_names: dict
) -> dict:
    return {
        "slug": report.slug,
        "title": report.title,
        "status": report.shown_status,
        "visibility": report.visibility,
        "killmail_count": report.killmail_count,
        "isk_destroyed": report.isk_destroyed,
        "started_at": report.started_at,
        "systems": _system_rows(report.system_ids, system_names),
        "created_by_name": creator_name(report, mains),
        "created_at": report.created_at,
        "can_manage": access.may_manage(user, report),
    }


def _busiest_hour(rows: list[dict]):
    """(system, YYYYMMDDHH00) with the most mails, or None."""
    if not rows:
        return None
    hours = Counter(
        (row["system"], parse_time(row["t"]).strftime("%Y%m%d%H00"))
        for row in rows
    )
    return hours.most_common(1)[0][0]


def _zkill_url(rows: list[dict]) -> str:
    busiest = _busiest_hour(rows)
    if not busiest:
        return ""
    return ZKILL_RELATED.format(system=busiest[0], hour=busiest[1])


def _source_url(url: str, host: str) -> str:
    try:
        netloc = urlparse(url).netloc.lower()
    except ValueError:
        return ""
    return url if netloc == host or netloc.endswith("." + host) else ""


def _brtools_url(rows: list[dict], url: str) -> str:
    """The br.evetools report the creator linked, else its related page."""
    linked = _source_url(url, "br.evetools.org")
    if linked:
        return linked
    busiest = _busiest_hour(rows)
    if not busiest:
        return ""
    return BRTOOLS_RELATED.format(system=busiest[0], hour=busiest[1])


def _region(report: BattleReport, system_ids) -> str:
    """The region every system is in, or "" when they span regions;
    cached per saved version of the report, like its sides."""
    stamp = report.updated_at.timestamp() if report.updated_at else 0
    key = f"battlereports:region:v1:{report.id}:{stamp}"
    cached = cache_get(key)
    if cached is not None:
        return cached
    regions = set(
        EveSolarSystem.objects.filter(id__in=list(system_ids)).values_list(
            "eve_constellation__eve_region__name", flat=True
        )
    )
    region = (regions.pop() or "") if len(regions) == 1 else ""
    cache_set(key, region, SIDES_CACHE_SECONDS)
    return region


STALLED = "The build stopped. Try a rebuild."
# Computed sides are cached per saved version of the report: up to a few
# thousand mails take a few hundred milliseconds, and the page polls while
# a rebuild runs.
SIDES_CACHE_SECONDS = 60 * 60


def _sides(report: BattleReport):
    stamp = report.updated_at.timestamp() if report.updated_at else 0
    key = f"battlereports:sides:v2:{report.id}:{stamp}"
    cached = cache_get(key)
    if cached is None:
        cached = report_sides(
            report.killmails or [], report.names or {}, report.sides
        )
        cache_set(key, cached, SIDES_CACHE_SECONDS)
    return cached


def full(report: BattleReport, user) -> dict:
    rows = report.killmails or []
    names = report.names or {}
    sides, killmails, systems, activity = _sides(report)
    times = [parse_time(row["t"]) for row in rows]
    sources = report.sources or {}
    system_names = names.get("systems") or {}
    return {
        "slug": report.slug,
        "title": report.title,
        "description": report.description,
        "visibility": report.visibility,
        "status": report.shown_status,
        "error": STALLED if report.stalled else report.error,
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
        "brtools_url": _brtools_url(rows, sources.get("url") or ""),
        "region": _region(report, [system["id"] for system in systems]),
    }
