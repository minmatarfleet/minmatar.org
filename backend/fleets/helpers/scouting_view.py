"""The Scouting tab as one viewer may see it."""

from __future__ import annotations

from django.db.models import Q

from eveonline.helpers.characters.identity import primary_refs_for_users
from fleets.helpers import scouting, scouting_options
from fleets.helpers.scouted_capitals import capitals_row, earlier_counts
from fleets.helpers.visibility import visible_fleets_q
from fleets.models import EveFleet, EveFleetScoutReport, EveFleetScoutRequest

# Reports the "how it changed" bars show.
HISTORY = 3


def _option(user, option) -> dict:
    return {
        "key": option.key,
        "name": option.name,
        "alliance_id": option.alliance_id,
        "form_up": option.form_up,
        "count_capitals": option.count_capitals,
        **scouting_options.reason(user, option),
    }


def _options(user, fleet: EveFleet, requests) -> dict:
    """What the form offers, without what was already asked for."""
    asked = {
        (row.solar_system_id, row.alliance_id, row.count_capitals)
        for row in requests
    }
    counted = {row.alliance_id for row in requests if row.count_capitals}
    places = scouting_options.locations(user, fleet)
    return {
        kind: [
            _option(user, option)
            for option in options
            if option.target not in asked
        ]
        for kind, options in (
            ("locations", places),
            ("groups", scouting_options.groups(places)),
            (
                "capital_groups",
                scouting_options.capital_groups(user, places, counted),
            ),
        )
    }


def _report(report: EveFleetScoutReport, refs: dict) -> dict:
    ref = refs.get(report.user_id)
    return {
        "id": report.pk,
        "created_at": report.created_at,
        "scout": _pilot(ref),
        "system_name": report.system_name,
        "note": report.note,
        "pilots": report.pilots,
        "resolved": report.resolved,
        "hostile": report.hostile,
        "neutral": report.neutral,
        "friendly": report.friendly,
        "groups": report.groups,
    }


def _pilot(ref) -> dict | None:
    return {"character_id": ref[0], "character_name": ref[1]} if ref else None


def _location_history(own: list[EveFleetScoutReport]) -> list[dict]:
    known = [report for report in own if report.resolved]
    return [
        {"at": report.created_at, "count": report.hostile}
        for report in known[-HISTORY:]
    ]


def _sightings(
    request: EveFleetScoutRequest, reports: list[EveFleetScoutReport]
) -> tuple[list[dict], list[dict]]:
    """Where a watched alliance is, from every report on the fleet: the
    newest count of each system, most first, and how the first changed.
    "No sign of them" takes back what its own scout saw before."""
    alliance_id = request.alliance_id
    gone = max(
        (
            report.pk
            for report in reports
            if report.request_id == request.pk and not report.solar_system_id
        ),
        default=0,
    )

    def count(report) -> int:
        return report.alliances.get(str(alliance_id), 0)

    by_system: dict[int, list[EveFleetScoutReport]] = {}
    for report in reports:
        if report.request_id == request.pk and report.pk < gone:
            continue
        if report.solar_system_id and report.resolved:
            by_system.setdefault(report.solar_system_id, []).append(report)
    seen = sorted(
        (rows for rows in by_system.values() if count(rows[-1])),
        key=lambda rows: (-count(rows[-1]), rows[-1].system_name),
    )
    systems = [
        {
            "system_name": rows[-1].system_name,
            "count": count(rows[-1]),
            "at": rows[-1].created_at,
        }
        for rows in seen
    ]
    history = [
        {"at": report.created_at, "count": count(report)}
        for report in (seen[0][-HISTORY:] if seen else [])
    ]
    return systems, history


def _capitals(
    visible: Q,
    fleet: EveFleet,
    request: EveFleetScoutRequest,
    own: list[EveFleetScoutReport],
) -> tuple[dict | None, list[dict]]:
    """The count to show, and how it changed from fleet to fleet."""
    last = own[-1] if own else None
    earlier = earlier_counts(
        visible,
        request.alliance_id,
        limit=HISTORY,
        fleet=fleet,
        before=last.created_at if last else None,
    )
    shown = [
        capitals_row(report, report.request.eve_fleet)
        for report in reversed(earlier)
    ]
    if last:
        shown.append(capitals_row(last, fleet))
    return (
        shown[-1] if shown else None,
        [
            {key: row[key] for key in ("at", "count", "fleet_id")}
            for row in shown
        ],
    )


def view(user, fleet: EveFleet) -> dict:
    asks = scouting.can_ask(user, fleet)
    scouts = scouting.can_scout(user)
    over = scouting.is_over(fleet)
    requests = list(
        fleet.scout_requests.select_related(
            "timer__structure__corporation", "structure__corporation"
        )
    )
    if not scouting_options.sees_capitals(user):
        requests = [row for row in requests if not row.count_capitals]
    reports = list(
        EveFleetScoutReport.objects.filter(request__eve_fleet=fleet).defer(
            "characters"
        )
    )
    holders = {row.pk: row.taken_by_id for row in requests}
    refs = primary_refs_for_users(
        ({*holders.values()} | {report.user_id for report in reports}) - {None}
    )
    visible = (
        visible_fleets_q(user)
        if any(row.count_capitals for row in requests)
        else Q()
    )
    rows = []
    for request in requests:
        own = [row for row in reports if row.request_id == request.pk]
        capitals = None
        if request.count_capitals:
            systems = []
            capitals, history = _capitals(visible, fleet, request, own)
        elif request.alliance_id and own:
            systems, history = _sightings(request, reports)
        else:
            systems, history = [], _location_history(own)
        holder = holders[request.pk]
        rows.append(
            {
                "id": request.pk,
                "name": request.name,
                "alliance_id": request.alliance_id,
                **scouting_options.reason(user, request),
                "scout": _pilot(refs.get(holder)),
                "taken": holder is not None,
                "mine": holder == user.pk,
                "report": _report(own[-1], refs) if own else None,
                "systems": systems,
                "history": history,
                "count_capitals": request.count_capitals,
                "capitals": capitals,
            }
        )
    return {
        "fleet_id": fleet.pk,
        "can_ask": asks and not over,
        "can_scout": scouts and not over,
        "over": over,
        "silence": scouting.silence(fleet) if asks else "",
        "requests": rows,
        **(
            _options(user, fleet, requests)
            if asks and not over
            else {"locations": [], "groups": [], "capital_groups": []}
        ),
    }
