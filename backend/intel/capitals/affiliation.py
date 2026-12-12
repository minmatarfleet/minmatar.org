"""Where each tracked pilot is now."""

from __future__ import annotations

from datetime import timedelta

from django.db.models import F, Q
from django.utils import timezone

from eveonline.client import EsiClient
from intel.affiliations.names import esi_names, names_for
from intel.capitals.constants import AFFILIATION_REFRESH_HOURS
from intel.models import CapitalPilot

CHUNK = 1000


class BadId(Exception):
    """ESI refused the batch because of an id in it."""


class EsiDown(Exception):
    """ESI isn't answering: asking again only spends the error limit."""


def _lookup(ids: list[int]) -> dict[int, dict]:
    response = EsiClient(None).get_character_affiliations(ids)
    if response.success():
        return {row["character_id"]: row for row in response.results() or []}
    if response.response_code in (400, 404):
        raise BadId
    raise EsiDown


def _lookup_splitting(ids: list[int]) -> dict[int, dict]:
    """ESI fails a whole batch over one dead id, so halve until it is alone."""
    try:
        return _lookup(ids)
    except BadId:
        if len(ids) == 1:
            return {}
    middle = len(ids) // 2
    return {
        **_lookup_splitting(ids[:middle]),
        **_lookup_splitting(ids[middle:]),
    }


def _group_name(
    names: dict, new_id: int | None, old_id: int | None, old_name: str
) -> str:
    """An ESI blip leaves an unchanged corporation or alliance its name."""
    return names.get(new_id) or (old_name if new_id == old_id else "")


def refresh_affiliations(limit: int = CHUNK) -> int:
    stale = timezone.now() - timedelta(hours=AFFILIATION_REFRESH_HOURS)
    pilots = list(
        CapitalPilot.objects.filter(
            Q(affiliation_checked_at__isnull=True)
            | Q(affiliation_checked_at__lt=stale)
        ).order_by(F("affiliation_checked_at").asc(nulls_first=True))[:limit]
    )
    if not pilots:
        return 0
    ids = [p.character_id for p in pilots]
    try:
        found = _lookup_splitting(ids)
    except EsiDown:
        # Leave them all due.
        return 0
    # One id ESI refuses would fail the whole batch of names.
    names = esi_names(
        [
            p.character_id
            for p in pilots
            if not p.name and p.character_id in found
        ]
    )
    # Corporations and alliances are named here, so the page never asks ESI.
    group_names = names_for(
        i
        for row in found.values()
        for i in (row.get("corporation_id"), row.get("alliance_id"))
        if i
    )
    now = timezone.now()
    retry_name = timedelta(hours=AFFILIATION_REFRESH_HOURS - 1)
    for pilot in pilots:
        row = found.get(pilot.character_id)
        # No row among rows: ESI refuses this id, so the alliance on an old
        # killmail no longer counts. No rows at all says nothing.
        if found:
            corporation_id = (row or {}).get("corporation_id")
            alliance_id = (row or {}).get("alliance_id")
            pilot.corporation_name = _group_name(
                group_names,
                corporation_id,
                pilot.corporation_id,
                pilot.corporation_name,
            )
            pilot.alliance_name = _group_name(
                group_names,
                alliance_id,
                pilot.alliance_id,
                pilot.alliance_name,
            )
            pilot.corporation_id = corporation_id
            pilot.alliance_id = alliance_id
        pilot.name = pilot.name or names.get(pilot.character_id, "")
        # Local check matches names: ask for a missing one again in an hour.
        pilot.affiliation_checked_at = (
            now if pilot.name or not row else now - retry_name
        )
    CapitalPilot.objects.bulk_update(
        pilots,
        [
            "corporation_id",
            "alliance_id",
            "corporation_name",
            "alliance_name",
            "name",
            "affiliation_checked_at",
        ],
    )
    return len(pilots)
