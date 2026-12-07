"""Leave pauses the trial clock (#3512).

A pilot put on leave from trial and later taken off leave comes back on
trial; the days on leave don't count toward the trial. Each period runs from
a trial → on_leave move to the next move off leave (or now, while still on
leave). Leave from active doesn't touch any trial.

One query for a whole list of pilots, so the hourly health snapshot doesn't
look history up per row.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Optional

from django.db.models import Q

from groups.models import UserCommunityStatus, UserCommunityStatusHistory

Period = tuple[datetime, datetime]

_TRIAL = UserCommunityStatus.STATUS_TRIAL
_ON_LEAVE = UserCommunityStatus.STATUS_ON_LEAVE


def trial_leave_periods(
    user_ids: Optional[Iterable[int]], now: datetime
) -> dict[int, list[Period]]:
    """Each pilot's leave periods taken from trial, oldest first. ``None``
    for ``user_ids`` reads every pilot's (the rows are few)."""
    rows = UserCommunityStatusHistory.objects.filter(
        Q(from_status=_TRIAL, to_status=_ON_LEAVE) | Q(from_status=_ON_LEAVE)
    )
    if user_ids is not None:
        rows = rows.filter(user_id__in=list(user_ids))
    periods: dict[int, list[Period]] = defaultdict(list)
    opened: dict[int, datetime] = {}
    for uid, from_status, to_status, changed_at in rows.order_by(
        "user_id", "changed_at", "pk"
    ).values_list("user_id", "from_status", "to_status", "changed_at"):
        if changed_at is None:
            continue
        if from_status == _TRIAL and to_status == _ON_LEAVE:
            opened.setdefault(uid, changed_at)
        elif from_status == _ON_LEAVE and uid in opened:
            periods[uid].append((opened.pop(uid), changed_at))
    for uid, start in opened.items():
        periods[uid].append((start, now))
    return dict(periods)


def paused(periods: Iterable[Period], since: datetime, until: datetime):
    """Time on leave between ``since`` and ``until``."""
    total = timedelta(0)
    for start, end in periods:
        overlap = min(end, until) - max(start, since)
        if overlap > timedelta(0):
            total += overlap
    return total


def since_trial(
    periods: Iterable[Period], trial_started: Optional[datetime]
) -> list[Period]:
    """The periods inside the current trial (from ``trial_started`` on);
    all of them when the start isn't known."""
    if trial_started is None:
        return list(periods)
    return [
        (max(start, trial_started), end)
        for start, end in periods
        if end > trial_started
    ]


def trial_days(
    since: datetime, now: datetime, periods: Iterable[Period] = ()
) -> int:
    """Whole days on trial since ``since``, leave left out."""
    return max(0, ((now - since) - paused(periods, since, now)).days)
