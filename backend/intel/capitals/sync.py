"""One time-boxed pass of the capital pilot job; the next run carries on."""

from __future__ import annotations

import logging
import time
from datetime import date, timedelta

from django.db.models import F, Q
from django.utils import timezone

from intel.capitals.activity import read_activity
from intel.capitals.affiliation import refresh_affiliations
from intel.capitals.constants import (
    ACTIVITY_REFRESH_DAYS,
    RUN_BUDGET_SECONDS,
)
from intel.capitals.history import (
    previous_month,
    read_history_step,
    read_month,
    read_pilot_history,
)
from intel.capitals.zkill import ZkillUnavailable
from intel.models import CapitalPilot, CapitalTarget

logger = logging.getLogger(__name__)


def run(
    budget_seconds: int = RUN_BUDGET_SECONDS, *, today: date | None = None
) -> dict:
    today = today or timezone.now().date()
    deadline = time.monotonic() + budget_seconds
    stats = {
        "affiliations": refresh_affiliations(),
        "synced": 0,
        "months": 0,
        "activity": 0,
        "pilot_histories": 0,
        "failed": False,
    }

    def out_of_time() -> bool:
        return time.monotonic() >= deadline

    targets = CapitalTarget.objects.filter(is_active=True)
    try:
        # What is new since yesterday, for targets already read in full.
        for target in targets.filter(history_complete=True).filter(
            Q(synced_on__isnull=True) | Q(synced_on__lt=today)
        ):
            if out_of_time():
                return stats
            this_month = today.replace(day=1)
            read_month(target, this_month)
            read_month(target, previous_month(this_month))
            target.synced_on = today
            target.save(update_fields=["synced_on"])
            stats["synced"] += 1

        for target in targets.filter(history_complete=False):
            while not out_of_time() and read_history_step(target, today=today):
                stats["months"] += 1

        stale = timezone.now() - timedelta(days=ACTIVITY_REFRESH_DAYS)
        due = CapitalPilot.objects.filter(
            Q(activity_checked_at__isnull=True)
            | Q(activity_checked_at__lt=stale)
        ).order_by(F("activity_checked_at").asc(nulls_first=True))
        for pilot in due.iterator():
            if out_of_time():
                return stats
            read_activity(pilot)
            stats["activity"] += 1

        unread = CapitalPilot.objects.filter(
            history_read_at__isnull=True
        ).order_by("created_at")
        for pilot in unread.iterator():
            if out_of_time():
                return stats
            read_pilot_history(pilot)
            stats["pilot_histories"] += 1
    except ZkillUnavailable as error:
        logger.warning("zKill unavailable gathering capital pilots: %s", error)
        stats["failed"] = True
    return stats
