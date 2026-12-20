"""Each system's reading at a point in time, without scanning its history.

Snapshots (every 30 minutes) and advantage readings (every 10 minutes from
the frontlines poll) are never pruned, so a campaign's tables grow all
season. Asking "the latest row at or before T" once per system with a
correlated subquery, or loading every row and picking in Python, gets
slower every week (Sentry MINMATAR-REST-API-PT, #3348).

These helpers read a short window just before (or after) T for every
system in one range query on the ``(campaign_system, time)`` index. A
system with no row in that window, such as a new system or one only
pilots report on, falls back to one indexed ``LIMIT 1`` lookup of its own.
The answer is the same as a scan of the whole history.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterable

from django.db.models import QuerySet

# Wide enough that a system polled on schedule always has a row inside it.
NEAR = timedelta(hours=2)


def latest_by_system(
    queryset: QuerySet,
    field: str,
    system_ids: Iterable[int],
    cut: datetime,
    *,
    strict: bool = False,
) -> dict[int, object]:
    """Each system's newest row at or before ``cut`` (before it if
    ``strict``), keyed by campaign system id. Systems with none are absent."""
    system_ids = list(system_ids)
    if not system_ids:
        return {}
    before = {f"{field}__{'lt' if strict else 'lte'}": cut}
    found: dict[int, object] = {}
    for row in queryset.filter(
        campaign_system_id__in=system_ids,
        **before,
        **{f"{field}__gte": cut - NEAR},
    ).order_by("campaign_system_id", f"-{field}"):
        found.setdefault(row.campaign_system_id, row)
    for system_id in system_ids:
        if system_id in found:
            continue
        row = (
            queryset.filter(campaign_system_id=system_id, **before)
            .order_by(f"-{field}")
            .first()
        )
        if row is not None:
            found[system_id] = row
    return found


def first_by_system(
    queryset: QuerySet,
    field: str,
    system_ids: Iterable[int],
    start: datetime,
    end: datetime,
) -> dict[int, object]:
    """Each system's oldest row from ``start`` to ``end`` inclusive, keyed by
    campaign system id. Systems with none are absent."""
    system_ids = list(system_ids)
    if not system_ids or end < start:
        return {}
    found: dict[int, object] = {}
    for row in queryset.filter(
        campaign_system_id__in=system_ids,
        **{f"{field}__gte": start, f"{field}__lte": min(start + NEAR, end)},
    ).order_by("campaign_system_id", field):
        found.setdefault(row.campaign_system_id, row)
    for system_id in system_ids:
        if system_id in found:
            continue
        row = (
            queryset.filter(
                campaign_system_id=system_id,
                **{f"{field}__gte": start, f"{field}__lte": end},
            )
            .order_by(field)
            .first()
        )
        if row is not None:
            found[system_id] = row
    return found


def opening_by_system(
    queryset: QuerySet,
    field: str,
    system_ids: Iterable[int],
    opens_at: datetime,
    clock: datetime,
) -> dict[int, object]:
    """Where each system stood when a window opened: its last row before
    ``opens_at`` or, with none, its first row from then up to ``clock``."""
    system_ids = list(system_ids)
    if opens_at > clock:
        # Nothing after the clock counts; the window hasn't opened yet.
        return latest_by_system(queryset, field, system_ids, clock)
    found = latest_by_system(
        queryset, field, system_ids, opens_at, strict=True
    )
    missing = [system_id for system_id in system_ids if system_id not in found]
    found.update(first_by_system(queryset, field, missing, opens_at, clock))
    return found
