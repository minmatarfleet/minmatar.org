"""One time-boxed pass of the capital pilot job; the next run carries on."""

from __future__ import annotations

import logging
import time
from datetime import date, timedelta

from django.db.models import F, Q
from django.utils import timezone
from django.utils.dateparse import parse_date

from eveonline.client import EsiClient

from intel.capitals.activity import read_activity
from intel.capitals.affiliation import refresh_affiliations
from intel.capitals.constants import (
    ACTIVITY_REFRESH_DAYS,
    HISTORY_START,
    MAX_REJECTIONS_IN_A_ROW,
    MOVED_ON_REFRESH_DAYS,
    RETRY_FAILED_HOURS,
    RUN_BUDGET_SECONDS,
)
from intel.capitals.history import (
    next_month,
    previous_month,
    read_history_step,
    read_month,
    read_pilot_history,
)
from intel.capitals.zkill import (
    ZkillRejected,
    ZkillThrottled,
    ZkillUnavailable,
)
from intel.models import CapitalPilot, CapitalSighting, CapitalTarget

logger = logging.getLogger(__name__)


class OutOfTime(Exception):
    pass


class _Run:
    """Calls zKill steps until the time is up or zKill stops answering."""

    def __init__(self, budget_seconds: int):
        self.deadline = time.monotonic() + budget_seconds
        self.rejections = 0

    def attempt(self, step, *args, **kwargs) -> bool:
        """False when zKill refused or couldn't answer this one item."""
        if time.monotonic() >= self.deadline:
            raise OutOfTime
        try:
            step(*args, **kwargs)
        except (ZkillRejected, ZkillUnavailable) as error:
            logger.warning("zKill failed on %s", error)
            self.rejections += 1
            if self.rejections >= MAX_REJECTIONS_IN_A_ROW:
                raise ZkillUnavailable(str(error)) from error
            return False
        self.rejections = 0
        return True


def _founded(target: CapitalTarget) -> bool:
    """Know how far back to read; False when ESI can't say yet."""
    if target.founded_on:
        return True
    response = EsiClient(None).get_alliance(target.alliance_id)
    if not response.success():
        return False
    founded = str(response.results().get("date_founded") or "")[:10]
    target.founded_on = parse_date(founded) or HISTORY_START
    target.save(update_fields=["founded_on"])
    return True


def _increment(run_: _Run, target: CapitalTarget, today: date) -> bool:
    """Every month since the last sync, oldest first, so a gap is filled.

    Progress is saved month by month: a gap longer than one run's budget
    carries on instead of starting over. A first of the month in
    ``synced_on`` means the month before is done, so a run that stops there
    doesn't read it again instead of this one. A first of this month may
    also be a full run on the 1st, so the month before is read again, after
    this one.
    """
    this_month = today.replace(day=1)
    synced = target.synced_on
    if synced == this_month:
        if not run_.attempt(read_month, target, this_month):
            return False
        target.synced_on = today
        target.save(update_fields=["synced_on"])
        return run_.attempt(read_month, target, previous_month(this_month))
    if synced and synced.day == 1:
        month = synced
    else:
        month = previous_month((synced or today).replace(day=1))
    while month <= this_month:
        if not run_.attempt(read_month, target, month):
            return False
        month = next_month(month)
        target.synced_on = min(month, today)
        target.save(update_fields=["synced_on"])
    return True


def _history(
    run_: _Run, targets, today: date, stats: dict, until: float
) -> None:
    """Walk unfinished histories back, a month at a time, up to ``until``."""
    for target in targets.filter(history_complete=False):
        if not _founded(target):
            continue
        while not target.history_complete and time.monotonic() < until:
            if not run_.attempt(read_history_step, target, today=today):
                break
            stats["months"] += 1


def _pilots(run_: _Run, queryset, step, stats: dict, key: str) -> None:
    retry = timezone.now() - timedelta(hours=RETRY_FAILED_HOURS)
    queryset = queryset.filter(
        Q(failed_at__isnull=True) | Q(failed_at__lt=retry)
    )
    for pilot in queryset.iterator():
        if run_.attempt(step, pilot):
            stats[key] += 1
        else:
            pilot.failed_at = timezone.now()
            pilot.save(update_fields=["failed_at"])


def _activity_due(pilots, days: int):
    stale = timezone.now() - timedelta(days=days)
    return pilots.filter(
        Q(activity_checked_at__isnull=True) | Q(activity_checked_at__lt=stale)
    ).order_by(F("activity_checked_at").asc(nulls_first=True))


def run(
    budget_seconds: int = RUN_BUDGET_SECONDS, *, today: date | None = None
) -> dict:
    today = today or timezone.now().date()
    run_ = _Run(budget_seconds)
    stats = {
        "affiliations": refresh_affiliations(),
        "synced": 0,
        "months": 0,
        "activity": 0,
        "pilot_histories": 0,
        "failed": False,
    }
    targets = CapitalTarget.objects.filter(is_active=True)
    try:
        # What is new, for targets already read in full.
        for target in targets.filter(history_complete=True).filter(
            Q(synced_on__isnull=True) | Q(synced_on__lt=today)
        ):
            stats["synced"] += _increment(run_, target, today)

        # Half of what is left, so a long backfill can't starve the pilots.
        now = time.monotonic()
        _history(run_, targets, today, stats, now + (run_.deadline - now) / 2)

        # Current members first; their alliance must be confirmed, not
        # taken from an old killmail.
        ids = targets.values_list("alliance_id", flat=True)
        checked = CapitalPilot.objects.filter(
            affiliation_checked_at__isnull=False
        )
        members = checked.filter(alliance_id__in=ids)
        _pilots(
            run_,
            _activity_due(members, ACTIVITY_REFRESH_DAYS),
            read_activity,
            stats,
            "activity",
        )
        _pilots(
            run_,
            members.filter(history_read_at__isnull=True).order_by(
                "created_at"
            ),
            read_pilot_history,
            stats,
            "pilot_histories",
        )
        moved_on = checked.exclude(alliance_id__in=ids).filter(
            pk__in=CapitalSighting.objects.filter(alliance_id__in=ids).values(
                "pilot_id"
            )
        )
        _pilots(
            run_,
            _activity_due(moved_on, MOVED_ON_REFRESH_DAYS),
            read_activity,
            stats,
            "activity",
        )
        _history(run_, targets, today, stats, run_.deadline)
    except OutOfTime:
        pass
    except (ZkillThrottled, ZkillUnavailable) as error:
        logger.warning("zKill unavailable gathering capital pilots: %s", error)
        stats["failed"] = True
    return stats
