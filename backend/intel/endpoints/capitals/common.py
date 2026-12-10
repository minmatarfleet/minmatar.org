"""Shared by the capital intel endpoints: the gate and the pilot rows."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta

from django.utils import timezone

from groups.helpers.feature_access import can_use_feature
from intel.affiliations.names import names_for
from intel.capitals.constants import ACTIVE_DAYS
from intel.models import CapitalPilot, CapitalSighting

FEATURE = "intel.capitals"
FORBIDDEN = "Only fleet commanders can see capital intel."

ACTIVE = "active"
INACTIVE = "inactive"
PENDING = "pending"


def can_view(user) -> bool:
    return can_use_feature(user, FEATURE)


def status(pilot: CapitalPilot) -> str:
    if pilot.activity_checked_at is None:
        return PENDING
    since = (timezone.now().date() - timedelta(days=ACTIVE_DAYS)).replace(
        day=1
    )
    if pilot.activity_month and pilot.activity_month >= since:
        return ACTIVE
    return INACTIVE


def time_zone(hour: int) -> str:
    if 15 <= hour <= 22:
        return "EU"
    if 7 <= hour <= 14:
        return "AU"
    return "US"


def is_partial(pilots: list[CapitalPilot]) -> bool:
    return any(
        p.activity_checked_at is None or p.history_read_at is None
        for p in pilots
    )


def pilot_rows(pilots: list[CapitalPilot]) -> list[dict]:
    hulls = defaultdict(set)
    zones = defaultdict(Counter)
    last = {}
    for pilot_id, group_id, killed_at in CapitalSighting.objects.filter(
        pilot__in=pilots
    ).values_list("pilot_id", "group_id", "killed_at"):
        hulls[pilot_id].add(group_id)
        zones[pilot_id][time_zone(killed_at.hour)] += 1
        last[pilot_id] = max(killed_at, last.get(pilot_id, killed_at))
    names = names_for(
        [p.corporation_id for p in pilots] + [p.alliance_id for p in pilots]
    )
    rows = [
        {
            "character_id": p.character_id,
            "name": p.name or f"Character {p.character_id}",
            "corporation_name": names.get(p.corporation_id),
            "alliance_id": p.alliance_id,
            "alliance_name": names.get(p.alliance_id),
            "hulls": sorted(hulls[p.pk] | set(p.lost_groups or [])),
            "status": status(p),
            "last_active_month": p.activity_month,
            "last_capital_at": last.get(p.pk),
            "time_zone": (
                zones[p.pk].most_common(1)[0][0] if zones[p.pk] else None
            ),
        }
        for p in pilots
    ]
    rows.sort(key=lambda row: row["name"].lower())
    return rows
