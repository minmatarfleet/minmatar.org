"""Where each tracked pilot is now."""

from __future__ import annotations

from datetime import timedelta

from django.db.models import F, Q
from django.utils import timezone

from eveonline.client import EsiClient
from intel.affiliations.names import esi_names
from intel.capitals.constants import AFFILIATION_REFRESH_HOURS
from intel.models import CapitalPilot

CHUNK = 1000


def _lookup(ids: list[int]) -> dict[int, dict] | None:
    response = EsiClient(None).get_character_affiliations(ids)
    if not response.success():
        return None
    return {row["character_id"]: row for row in response.results() or []}


def _lookup_splitting(ids: list[int]) -> dict[int, dict]:
    """ESI fails a whole batch over one dead id, so halve until it is alone."""
    found = _lookup(ids)
    if found is not None:
        return found
    if len(ids) == 1:
        return {}
    middle = len(ids) // 2
    return {
        **_lookup_splitting(ids[:middle]),
        **_lookup_splitting(ids[middle:]),
    }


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
    found = _lookup(ids)
    if found is None:
        found = _lookup_splitting(ids)
        # Nothing at all: ESI is down, so leave them due.
        if not found:
            return 0
    names = esi_names([p.character_id for p in pilots if not p.name])
    now = timezone.now()
    for pilot in pilots:
        row = found.get(pilot.character_id)
        if row:
            pilot.corporation_id = row.get("corporation_id")
            pilot.alliance_id = row.get("alliance_id")
        pilot.name = pilot.name or names.get(pilot.character_id, "")
        pilot.affiliation_checked_at = now
    CapitalPilot.objects.bulk_update(
        pilots,
        ["corporation_id", "alliance_id", "name", "affiliation_checked_at"],
    )
    return len(pilots)
