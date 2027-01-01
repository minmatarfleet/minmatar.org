"""Shared by the capital intel endpoints: the gate and the pilot rows."""

from __future__ import annotations

from groups.helpers.feature_access import can_use_feature
from intel.capitals.status import hulls, status
from intel.models import CapitalPilot

FEATURE = "intel.capitals"
FORBIDDEN = "Only fleet commanders and intel scouts can see capital intel."


def can_view(user) -> bool:
    return can_use_feature(user, FEATURE)


def is_partial(pilots: list[CapitalPilot]) -> bool:
    return any(
        p.activity_checked_at is None or p.history_read_at is None
        for p in pilots
    )


def pilot_rows(pilots: list[CapitalPilot]) -> list[dict]:
    rows = [
        {
            "character_id": p.character_id,
            "name": p.name or f"Character {p.character_id}",
            "corporation_name": p.corporation_name or None,
            "alliance_id": p.alliance_id,
            "alliance_name": p.alliance_name or None,
            "hulls": hulls(p),
            "status": status(p),
            "last_active_month": p.activity_month,
            "last_capital_at": p.last_capital_at,
            "time_zone": p.time_zone or None,
        }
        for p in pilots
    ]
    rows.sort(key=lambda row: row["name"].lower())
    return rows
