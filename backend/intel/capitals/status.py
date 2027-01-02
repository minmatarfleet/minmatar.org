"""Whether a capital pilot still plays, and in what."""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from intel.capitals.constants import ACTIVE_DAYS
from intel.models import CapitalPilot

ACTIVE = "active"
INACTIVE = "inactive"
PENDING = "pending"


def status(pilot: CapitalPilot) -> str:
    if pilot.activity_checked_at is None:
        return PENDING
    since = (timezone.now().date() - timedelta(days=ACTIVE_DAYS)).replace(
        day=1
    )
    if pilot.activity_month and pilot.activity_month >= since:
        return ACTIVE
    return INACTIVE


def hulls(pilot: CapitalPilot) -> list[int]:
    """The capital ship groups they were seen in, or lost."""
    return sorted(set(pilot.hull_groups) | set(pilot.lost_groups))
