"""Shared by the capital intel endpoints: the gate and the pilot rows."""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from groups.helpers.feature_access import can_use_feature
from intel.affiliations.names import names_for
from intel.capitals.constants import ACTIVE_DAYS
from intel.models import CapitalPilot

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


def is_partial(pilots: list[CapitalPilot]) -> bool:
    return any(
        p.activity_checked_at is None or p.history_read_at is None
        for p in pilots
    )


def pilot_rows(pilots: list[CapitalPilot]) -> list[dict]:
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
            "hulls": sorted(set(p.hull_groups) | set(p.lost_groups)),
            "status": status(p),
            "last_active_month": p.activity_month,
            "last_capital_at": p.last_capital_at,
            "time_zone": p.time_zone or None,
        }
        for p in pilots
    ]
    rows.sort(key=lambda row: row["name"].lower())
    return rows
