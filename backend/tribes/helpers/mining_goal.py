"""The Mining group's monthly goal: the site proposes it, a chief sets it."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from statistics import median

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from notifications.service import notify_users
from notifications.types.tribes import TRIBE_GOAL_PROPOSED_KEY
from tribes.helpers.chiefs import ChiefResolver, group_chief_ids
from tribes.helpers.config_log import log_change
from tribes.helpers.invitations import group_page_url
from tribes.helpers.mining_month import (
    MINING_GROUP_CODE,
    next_month,
    previous_month,
    total_mined_m3,
)
from tribes.helpers.permissions import user_can_manage_group
from tribes.helpers.structure import StructureError
from tribes.models import TribeGroup, TribeGroupGoal

STRETCH = 1.05
ROUND_TO = 5_000_000
MAX_GOAL_M3 = 10**12
PROPOSE_DAYS_AHEAD = 7


def _millions(m3: float) -> str:
    return f"{int(m3 / 1_000_000 + 0.5)}M"


def propose(
    group: TribeGroup, month: date, today: date
) -> tuple[int, str] | None:
    """(m³, why) for ``month``: the middle of the three months before it,
    plus 5%. A month still running is scaled to its full length. None
    without two finished months of mining to go on."""
    before = previous_month(month)
    second = previous_month(before)
    months = [previous_month(second), second, before]
    values, parts, finished = [], [], 0
    for start in months:
        end = next_month(start)
        running = start <= today < end
        if start > today:
            continue
        m3 = total_mined_m3(group, start, min(end, today + timedelta(days=1)))
        if not m3:
            continue
        name = calendar.month_name[start.month]
        if running:
            m3 *= calendar.monthrange(start.year, start.month)[1] / today.day
            parts.append(f"{name} on track for {_millions(m3)}")
        else:
            finished += 1
            parts.append(f"{name} {_millions(m3)}")
        values.append(m3)
    if finished < 2:
        return None
    middle = median(values)
    goal = int(middle * STRETCH / ROUND_TO + 0.5) * ROUND_TO
    label = "Middle month" if len(values) == 3 else "Average"
    if not goal:
        return None
    return goal, (
        f"{', '.join(parts)}. {label} {_millions(middle)}, "
        f"plus 5% = {_millions(goal)}."
    )


def effective_goal(goal: TribeGroupGoal, today: date) -> int | None:
    """The goal in force: a chief's number, else the proposal once its month
    has started."""
    if goal.goal_m3 is not None:
        return goal.goal_m3
    if today >= goal.month:
        return goal.proposed_m3
    return None


def set_goal(
    by, group: TribeGroup, month: date, m3: int, *, today: date | None = None
) -> TribeGroupGoal:
    """A chief sets this month's or next month's goal."""
    if not user_can_manage_group(by, group):
        raise StructureError(
            "Only the group's chiefs can set its goal.", status_code=403
        )
    today = today or timezone.now().date()
    current = today.replace(day=1)
    if month not in (current, next_month(current)):
        raise StructureError("Set the goal for this month or next month.")
    if not 1 <= m3 <= MAX_GOAL_M3:
        raise StructureError("The goal is 1 m³ to 1,000,000M m³.")
    with transaction.atomic():
        goal, _ = TribeGroupGoal.objects.select_for_update().get_or_create(
            tribe_group=group, month=month
        )
        before = goal.goal_m3
        goal.goal_m3 = m3
        goal.confirmed_by = by
        goal.confirmed_at = timezone.now()
        goal.save(update_fields=["goal_m3", "confirmed_by", "confirmed_at"])
        log_change(
            by,
            "goal",
            f"Set the {month:%B %Y} goal of {group.tribe.name} / "
            f"{group.name} to {m3:,} m³",
            group=group,
            before={"goal_m3": before},
            after={"goal_m3": m3},
        )
    return goal


def _tell_chiefs(group: TribeGroup, goal: TribeGroupGoal) -> None:
    """Ask the tribe chief and group chiefs to confirm. Safe to repeat: the
    idempotency key allows one message each per month."""
    ids = group_chief_ids(group) | {group.tribe.chief_id}
    ids.discard(None)
    if not ids:
        # Nobody leads: the interim chief may set the goal, so tell them.
        ids = {user.pk for user in ChiefResolver().for_group(group).users}
    if not ids:
        return
    notify_users(
        User.objects.filter(pk__in=ids),
        TRIBE_GOAL_PROPOSED_KEY,
        {
            "group_name": group.name,
            "month": calendar.month_name[goal.month.month],
            "goal": _millions(goal.proposed_m3),
            "reasoning": goal.reasoning,
            "url": f"{group_page_url(group)}?section=goal#chiefs",
        },
        idempotency_key=f"mining-goal:{group.pk}:{goal.month:%Y-%m}:",
    )


def _propose_month(group: TribeGroup, month: date, today: date) -> None:
    goal = TribeGroupGoal.objects.filter(
        tribe_group=group, month=month
    ).first()
    if goal is None:
        proposal = propose(group, month, today)
        if proposal is None:
            return
        goal, _ = TribeGroupGoal.objects.get_or_create(
            tribe_group=group,
            month=month,
            defaults={
                "proposed_m3": proposal[0],
                "reasoning": proposal[1],
                "proposed_at": timezone.now(),
            },
        )
    # Also on later runs, for a chief appointed since; anyone already told
    # is skipped, even if their message failed.
    if goal.proposed_m3 and goal.goal_m3 is None:
        _tell_chiefs(group, goal)


def propose_due_goals(today: date) -> None:
    """Propose this month's goal when it has none, and next month's from
    seven days before it starts."""
    current = today.replace(day=1)
    months = [current]
    upcoming = next_month(current)
    if (upcoming - today).days <= PROPOSE_DAYS_AHEAD:
        months.append(upcoming)
    for group in TribeGroup.objects.filter(
        is_active=True, code=MINING_GROUP_CODE
    ).select_related("tribe"):
        for month in months:
            _propose_month(group, month, today)
