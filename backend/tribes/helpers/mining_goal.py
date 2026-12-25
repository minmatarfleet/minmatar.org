"""The Mining group's monthly goal: the site proposes it, a chief sets it."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from statistics import median

from django.db import transaction
from django.utils import timezone

from tribes.helpers.config_log import log_change
from tribes.helpers.mining_month import (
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
