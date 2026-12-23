"""ESI industry cost indices: sync into DB and read for the planner."""

from __future__ import annotations

import logging
from typing import Dict, List, Tuple

from django.utils import timezone

from app.cache import cache_add
from eveonline.client import (
    _esi_to_python,
    assert_esi_http_allowed,
    esi_provider,
    live_esi_allowed,
)
from eveonline.helpers.db_sync import replace_with_bulk_create
from industry.helpers.facility_profiles import AMAMAKE_SYSTEM_ID
from industry.helpers.stored_data import only_stored, read_once
from industry.models import IndustrySystemCostIndex

logger = logging.getLogger(__name__)

# ESI ``activity`` names stored on IndustrySystemCostIndex.
_ACTIVITIES = ("manufacturing", "reaction", "invention", "copying")


def _parse_system_indices(row: dict) -> Dict[str, float] | None:
    """ESI row → {"solar_system_id", "manufacturing", "reaction", ...}."""
    system_id = int(row.get("solar_system_id") or 0)
    if not system_id:
        return None
    parsed: Dict[str, float] = {activity: 0.0 for activity in _ACTIVITIES}
    for entry in row.get("cost_indices") or []:
        activity = entry.get("activity")
        if activity in parsed:
            parsed[activity] = float(entry.get("cost_index") or 0.0)
    parsed["solar_system_id"] = system_id
    return parsed


def fetch_industry_systems_from_esi() -> List[dict]:
    """
    Fetch GET /industry/systems/ without ETag (avoids HTTPNotModified 304).

    Returns the raw list of system rows from ESI.
    """
    assert_esi_http_allowed()
    try:
        rows = _esi_to_python(
            esi_provider.client.Industry.GetIndustrySystems().results(
                use_etag=False
            )
        )
    except Exception as exc:
        raise ValueError(
            f"Failed to fetch ESI industry cost indices: {exc}"
        ) from exc
    if not isinstance(rows, list):
        raise ValueError(
            f"Unexpected ESI industry systems payload type: {type(rows)!r}"
        )
    return rows


def sync_industry_system_cost_indices() -> int:
    """
    Pull ESI industry systems and replace the local cost-index cache.

    Returns the number of systems stored.
    """
    rows = fetch_industry_systems_from_esi()
    now = timezone.now()
    instances: List[IndustrySystemCostIndex] = []
    for row in rows:
        parsed = _parse_system_indices(row)
        if parsed is None:
            continue
        instances.append(
            IndustrySystemCostIndex(
                solar_system_id=int(parsed["solar_system_id"]),
                manufacturing=parsed["manufacturing"],
                reaction=parsed["reaction"],
                invention=parsed["invention"],
                copying=parsed["copying"],
                updated_at=now,
            )
        )
    count = replace_with_bulk_create(
        delete_queryset=IndustrySystemCostIndex.objects.all(),
        instances=instances,
    )
    logger.info(
        "Synced industry system cost indices for %s solar system(s)",
        count,
    )
    return count


SYNC_LOCK_KEY = "industry-cost-index-request-sync"
SYNC_LOCK_SECONDS = 10 * 60


def _is_solar_system_id(system_id: int) -> bool:
    """New Eden's k-space and wormhole system ids; anything else has no row."""
    return 30_000_000 <= system_id < 32_000_000


def _cost_index_row(system_id: int) -> IndustrySystemCostIndex:
    return read_once(
        ("cost_index", system_id), lambda: _load_cost_index_row(system_id)
    )


def _load_cost_index_row(system_id: int) -> IndustrySystemCostIndex:
    """Cached row for a system; syncs from ESI once if the table lacks it."""
    row = IndustrySystemCostIndex.objects.filter(
        solar_system_id=system_id
    ).first()
    if row is None:
        if only_stored() or not _is_solar_system_id(system_id):
            raise ValueError(
                f"No industry cost indices for system {system_id}"
            )
        if not live_esi_allowed():
            raise ValueError(
                f"No industry cost indices for system {system_id} "
                "(refusing ESI sync during unit tests)"
            )
        # The beat job keeps the table current; a request only fills a table
        # that was never synced, and at most once per window.
        if not cache_add(SYNC_LOCK_KEY, 1, SYNC_LOCK_SECONDS):
            raise ValueError(
                f"No industry cost indices for system {system_id}"
            )
        logger.info(
            "No cached cost indices for system %s; syncing from ESI once",
            system_id,
        )
        sync_industry_system_cost_indices()
        row = IndustrySystemCostIndex.objects.filter(
            solar_system_id=system_id
        ).first()
    if row is None:
        raise ValueError(f"No industry cost indices for system {system_id}")
    return row


def fetch_system_cost_indices(
    system_id: int = AMAMAKE_SYSTEM_ID,
) -> Tuple[float, float]:
    """
    Return (manufacturing_index, reaction_index) for a solar system.

    Reads the Celery-backed cache. If the system is missing (empty DB / first
    deploy), runs a one-shot ESI sync then re-reads. Steady-state planner
    traffic does not call ESI. Unit tests never auto-sync from ESI.
    """
    row = _cost_index_row(system_id)
    logger.info(
        "Cached cost indices for system %s: manufacturing=%.6f reaction=%.6f",
        system_id,
        row.manufacturing,
        row.reaction,
    )
    return float(row.manufacturing), float(row.reaction)


def fetch_system_science_indices(
    system_id: int = AMAMAKE_SYSTEM_ID,
) -> Tuple[float, float]:
    """Return (invention_index, copying_index) for a solar system."""
    row = _cost_index_row(system_id)
    return float(row.invention), float(row.copying)
