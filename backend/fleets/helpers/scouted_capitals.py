"""Counting a group's capital pilots for a fleet (docs/fleets/scouting.md):
who in Local is known to fly one, and what earlier fleets counted."""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from django.db.models import Max, Q

from fleets.models import EveFleet, EveFleetScoutReport
from intel.capitals.constants import CAPITAL_GROUP_IDS
from intel.capitals.status import ACTIVE, hulls, status
from intel.models import CapitalPilot


def count_capitals(
    alliance_id: int, names: list[str], characters: list[dict]
) -> dict:
    """The report fields for a pasted Local. ``characters`` is who ESI says
    they are, empty when it didn't answer: then the names have to do."""
    here = {
        row["id"] for row in characters if row["alliance_id"] == alliance_id
    }
    resolved = {row["name"].lower() for row in characters if row["standing"]}
    unknown = {name.lower() for name in names} - resolved
    known = list(
        CapitalPilot.objects.filter(
            Q(alliance_id=alliance_id) | Q(character_id__in=here)
        ).order_by("name")
    )
    return {
        "capitals": [
            {
                "id": pilot.character_id,
                "name": pilot.name or f"Character {pilot.character_id}",
                "group": pilot.corporation_name,
                "hulls": hulls(pilot),
            }
            for pilot in known
            if pilot.character_id in here or pilot.name.lower() in unknown
        ],
        "capitals_active": sum(
            pilot.alliance_id == alliance_id and status(pilot) == ACTIVE
            for pilot in known
        ),
    }


def hull_counts(report: EveFleetScoutReport) -> list[dict]:
    """How many of the pilots fly each class, in the site's order."""
    counts = Counter(
        hull for pilot in report.capitals or [] for hull in pilot["hulls"]
    )
    return [
        {"group_id": group_id, "count": counts[group_id]}
        for group_id in CAPITAL_GROUP_IDS
        if counts[group_id]
    ]


def capitals_row(report: EveFleetScoutReport, fleet: EveFleet) -> dict:
    """One fleet's count, for its card and for the group's own page."""
    return {
        "count": len(report.capitals or []),
        "system_name": report.system_name,
        "at": report.created_at,
        "active": report.capitals_active,
        "hulls": hull_counts(report),
        "fleet_id": fleet.pk,
        "fleet_name": " ".join(fleet.objective.split())[:200],
    }


def earlier_counts(
    visible: Q,
    alliance_id: int,
    *,
    limit: int,
    fleet: EveFleet | None = None,
    before: datetime | None = None,
) -> list[EveFleetScoutReport]:
    """The last count of each fleet the viewer may see (``visible``, from
    ``visible_fleets_q``), newest first, without ``fleet``'s own. A fleet that found no sign of them counted
    nothing."""
    reports = EveFleetScoutReport.objects.filter(
        request__count_capitals=True,
        request__alliance_id=alliance_id,
        solar_system_id__isnull=False,
    )
    if fleet is not None:
        reports = reports.exclude(request__eve_fleet=fleet)
    if before is not None:
        reports = reports.filter(created_at__lt=before)
    newest = reports.order_by().values("request_id").annotate(last=Max("pk"))
    return list(
        EveFleetScoutReport.objects.filter(
            pk__in=newest.values("last"),
            request__eve_fleet__in=EveFleet.objects.filter(visible),
        )
        .select_related("request__eve_fleet")
        .defer("characters")
        .order_by("-created_at")[:limit]
    )
