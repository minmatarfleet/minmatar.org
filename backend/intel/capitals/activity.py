"""Whether a pilot still plays: a kill or loss in any ship, by month."""

from __future__ import annotations

from datetime import date

from django.utils import timezone

from intel.capitals.constants import CAPITAL_GROUP_IDS
from intel.capitals.zkill import ZkillUnavailable, fetch
from intel.models import CapitalPilot


def read_activity(pilot: CapitalPilot) -> None:
    path = f"stats/characterID/{pilot.character_id}"
    stats = fetch(path)
    if not isinstance(stats, dict):
        raise ZkillUnavailable(path)
    active = [
        date(row["year"], row["month"], 1)
        for row in (stats.get("months") or {}).values()
        if row.get("shipsDestroyed") or row.get("shipsLost")
    ]
    pilot.activity_month = max(active, default=None)
    pilot.lost_groups = sorted(
        int(group_id)
        for group_id, row in (stats.get("groups") or {}).items()
        if int(group_id) in CAPITAL_GROUP_IDS and row.get("shipsLost")
    )
    pilot.activity_checked_at = timezone.now()
    pilot.save(
        update_fields=[
            "activity_month",
            "lost_groups",
            "activity_checked_at",
        ]
    )
