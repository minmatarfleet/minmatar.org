"""How a pilot compares with active alliance pilots, and how long trials run.

Built inside the hourly health snapshot (which already has every member's
30-day fleets, kills and voice) and read back by the Trial tab and the corp
Members row. Pilots see a tier, never the numbers behind it.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Optional

from alliance.helpers.hygiene import MIN_APPROVE_DAYS
from alliance.helpers.trial_pause import trial_days, trial_leave_periods
from groups.models import UserCommunityStatus, UserCommunityStatusHistory

SIGNALS = ("fleets", "kills", "voice")
# Upper percentile bound of each tier: Well below, Below average, Average,
# Above average, Well above.
TIER_BOUNDS = (20, 40, 60, 80)
TIER_KEYS = ("well_below", "below", "average", "above", "well_above")
TRIAL_LENGTH_DAYS = 365
# A corp average needs a few finished trials; fewer falls back to the
# alliance average.
MIN_TRIALS_FOR_AVERAGE = 3


def build_peers(
    *,
    active_user_ids: set[int],
    member_user_ids: set[int],
    fleets_30d: dict[int, int],
    kills_30d: dict[int, int],
    voice_hours_30d: dict[int, float],
    fleets_90d: Optional[dict[int, int]] = None,
    kills_90d: Optional[dict[int, int]] = None,
    voice_hours_90d: Optional[dict[int, float]] = None,
    primary_corp: Optional[dict[int, int]] = None,
) -> dict[str, Any]:
    """Sorted 30-day values of active pilots, plus each member's own.

    Also each member's 90-day values, corp and whether they are a full
    member, for comparing a pilot with their own corp (compare_in_corp).

    JSON keys are strings, so users are keyed by str(user_id).
    """

    def values(uid: int) -> list:
        return [
            int(fleets_30d.get(uid, 0)),
            int(kills_30d.get(uid, 0)),
            float(voice_hours_30d.get(uid, 0.0)),
        ]

    rows = {uid: values(uid) for uid in member_user_ids}
    active = [rows[uid] for uid in active_user_ids if uid in rows]
    return {
        "baseline": {
            signal: sorted(row[i] for row in active)
            for i, signal in enumerate(SIGNALS)
        },
        "users": {str(uid): row for uid, row in rows.items()},
        # For compare_in_corp: 90-day values, each member's corp, and who
        # is a full member.
        "corp_90d": {
            "users": {
                str(uid): [
                    int((fleets_90d or {}).get(uid, 0)),
                    int((kills_90d or {}).get(uid, 0)),
                    float((voice_hours_90d or {}).get(uid, 0.0)),
                ]
                for uid in member_user_ids
            },
            "corp": {
                str(uid): (primary_corp or {}).get(uid)
                for uid in member_user_ids
            },
            "active": {
                str(uid): True for uid in active_user_ids if uid in rows
            },
        },
    }


def build_trial_lengths(
    *, now: datetime, primary_corp: dict[int, int]
) -> dict[str, Any]:
    """Average days from trial to active over the last year, per corporation.

    Each trial → active change is measured from the user's latest move to
    trial before it (coming back from leave isn't a new trial), less the
    days on leave in between. The corp is the user's main corp today. Trials that ended
    before review opens (MIN_APPROVE_DAYS) predate today's rule and would drag
    the average below the day a pilot can first finish, so they are left out.
    """
    since = now - timedelta(days=TRIAL_LENGTH_DAYS)
    history = defaultdict(list)
    for user_id, from_status, to_status, changed_at in (
        UserCommunityStatusHistory.objects.filter(
            to_status__in=[
                UserCommunityStatus.STATUS_TRIAL,
                UserCommunityStatus.STATUS_ACTIVE,
            ]
        )
        .order_by("changed_at")
        .values_list("user_id", "from_status", "to_status", "changed_at")
    ):
        history[user_id].append((from_status, to_status, changed_at))

    # Days on leave during a trial don't count toward it (#3512).
    leave_periods = trial_leave_periods(None, now)
    by_corp: dict[int, list[int]] = defaultdict(list)
    every: list[int] = []
    for user_id, changes in history.items():
        started = None
        for from_status, to_status, changed_at in changes:
            if to_status == UserCommunityStatus.STATUS_TRIAL:
                # Back from leave is the same trial, not a new one.
                if from_status != UserCommunityStatus.STATUS_ON_LEAVE:
                    started = changed_at
                continue
            if (
                from_status != UserCommunityStatus.STATUS_TRIAL
                or started is None
                or changed_at < since
            ):
                continue
            days = trial_days(
                started, changed_at, leave_periods.get(user_id, [])
            )
            started = None
            if days < MIN_APPROVE_DAYS:
                continue
            every.append(days)
            corp_id = primary_corp.get(user_id)
            if corp_id:
                by_corp[corp_id].append(days)

    def average(days: list[int]) -> dict[str, int]:
        return {"days": round(sum(days) / len(days)), "count": len(days)}

    return {
        "by_corp": {
            str(corp_id): average(days) for corp_id, days in by_corp.items()
        },
        "alliance": average(every) if every else None,
    }


def percentile(value: float, ordered: list) -> Optional[int]:
    """Mid-rank percentile of `value` among `ordered` (ties split evenly)."""
    if not ordered:
        return None
    below = bisect_left(ordered, value)
    equal = bisect_right(ordered, value) - below
    return round(100 * (below + equal / 2) / len(ordered))


def tier_index(pct: int) -> int:
    for index, bound in enumerate(TIER_BOUNDS):
        if pct < bound:
            return index
    return len(TIER_BOUNDS)


def compare_user(payload: dict | None, user_id: int) -> list[dict] | None:
    """30-day fleets, kills and voice tiers for one user, or None without data."""
    peers = ((payload or {}).get("hygiene") or {}).get("peers") or {}
    row = (peers.get("users") or {}).get(str(user_id))
    baseline = peers.get("baseline") or {}
    if row is None or not baseline:
        return None
    return _signal_tiers(
        row, [baseline.get(signal) or [] for signal in SIGNALS]
    )


def compare_user_90d(payload: dict | None, user_id: int) -> list[dict] | None:
    """compare_user over 90 days, like every other number on the corp
    Members tab: against the alliance's active pilots, whatever their corp."""
    peers = ((payload or {}).get("hygiene") or {}).get("peers") or {}
    peers = peers.get("corp_90d") or {}
    rows = peers.get("users") or {}
    row = rows.get(str(user_id))
    active = [rows[uid] for uid in peers.get("active") or {} if uid in rows]
    if row is None or not active:
        return None
    return _signal_tiers(row, _sorted_by_signal(active))


def _sorted_by_signal(rows: list[list]) -> list[list]:
    return [
        sorted(row[index] for row in rows) for index in range(len(SIGNALS))
    ]


def _signal_tiers(row: list, pools: list[list]) -> list[dict]:
    """The tier of each value in ``row`` among its sorted pool."""
    result = []
    for signal, value, pool in zip(SIGNALS, row, pools):
        pct = percentile(value, pool)
        result.append(
            {
                "signal": signal,
                "tier": None if pct is None else TIER_KEYS[tier_index(pct)],
                "percentile": pct,
            }
        )
    return result


# Fewer full members than this in the corp compares with the alliance.
MIN_CORP_PEERS = 5


def compare_in_corp(
    payload: dict | None, user_id: int
) -> Optional[dict[str, Any]]:
    """Fleets, kills and voice tiers over 90 days against the full members
    of the pilot's own corp, or of the alliance when the corp has too few.

    {"scope": "corporation" | "alliance", "corporation_id", "signals":
    [{"signal", "tier", "percentile"}]}, or None without data.
    """
    peers = ((payload or {}).get("hygiene") or {}).get("peers") or {}
    peers = peers.get("corp_90d") or {}
    rows = peers.get("users") or {}
    row = rows.get(str(user_id))
    if row is None:
        return None
    corps = peers.get("corp") or {}
    corp_id = corps.get(str(user_id))
    active = list(peers.get("active") or {})
    same_corp = [
        rows[uid]
        for uid in active
        if uid in rows and corp_id and corps.get(uid) == corp_id
    ]
    scope = "corporation"
    pool = same_corp
    if len(same_corp) < MIN_CORP_PEERS:
        scope = "alliance"
        pool = [rows[uid] for uid in active if uid in rows]
    if not pool:
        return None
    return {
        "scope": scope,
        "corporation_id": corp_id,
        "signals": _signal_tiers(row, _sorted_by_signal(pool)),
    }


def corp_trial_length(
    payload: dict | None, corporation_id: Optional[int]
) -> Optional[dict]:
    """{"days", "count", "scope": "corporation" | "alliance"} or None."""
    lengths = ((payload or {}).get("hygiene") or {}).get("trial_lengths") or {}
    corp = (lengths.get("by_corp") or {}).get(str(corporation_id))
    if corp and corp.get("count", 0) >= MIN_TRIALS_FOR_AVERAGE:
        return {**corp, "scope": "corporation"}
    alliance = lengths.get("alliance")
    if alliance:
        return {**alliance, "scope": "alliance"}
    return None


# Trial decisions that mean the pilot already clears the approval bar
# (too_early: clears it but has not reached day 60).
ON_PACE_DECISIONS = frozenset({"approve", "too_early"})


def trial_row(payload: dict | None, user_id: int) -> Optional[dict]:
    """The user's row in the snapshot's trial review, if they are on trial."""
    trial = ((payload or {}).get("hygiene") or {}).get("trial") or {}
    for rows in (trial.get("buckets") or {}).values():
        for row in rows or []:
            if row.get("user_id") == user_id:
                return row
    return None
