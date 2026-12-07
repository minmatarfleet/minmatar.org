"""The weekly plan and the three orders a pilot gets each day.

Operators do not write objectives. Each system carries one long arc, set once
from the goal and the dates. Every Thursday the plan proposes a target per
system from that arc and last week's momentum, and the day's orders are then
derived from whatever gap the week still has.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from django.db.models import Count, Sum
from django.utils import timezone

from campaigns.constants import (
    DEFAULT_ORDER_POINTS,
    DEFAULT_STRUCTURES_REPORTED_TARGET,
    DEFENSIVE_PLEX_CONTEST_THRESHOLD,
    MIN_WEEKLY_VP_TARGET,
    MOMENTUM_BEST_WEEK_CAP,
    MOMENTUM_FACTOR,
)
from campaigns.helpers import (
    campaign_clock,
    campaign_day,
    campaign_first_week,
    campaign_has_ended,
    campaign_last_week,
    campaign_week,
    campaign_week_start,
    week_bounds,
    week_start_for,
)
from campaigns.models import (
    Campaign,
    CampaignAdvantageReading,
    CampaignDailyOrder,
    CampaignOrderProgress,
    CampaignParticipantDay,
    CampaignStructure,
    CampaignSystem,
    CampaignSystemSnapshot,
    CampaignWeekTarget,
    SystemGoal,
)
from campaigns.services import advantage
from campaigns.services import fleets as fleet_service
from campaigns.services import stats
from feed.constants import FACTION_AMARR, FACTION_MINMATAR

logger = logging.getLogger(__name__)

# Three from the week's gap, plus the two that are always available.
MAX_SYSTEM_ORDERS_PER_DAY = 3


def propose_week(campaign: Campaign, week_start: date | None = None) -> int:
    """Propose one target per system. An operator accepts or nudges it.
    A paused campaign gets no targets."""
    if campaign.is_paused:
        return 0
    week_start = week_start or campaign_week_start()
    proposed = 0

    for campaign_system in campaign.systems.filter(retired_at__isnull=True):
        arc = getattr(campaign_system, "arc", None)
        wanted: list[tuple[str, float]] = []
        if campaign_system.is_fw_objective:
            if campaign_system.goal == SystemGoal.TAKE:
                wanted.append(
                    (
                        CampaignWeekTarget.Metric.VICTORY_POINTS,
                        _capture_target(campaign_system, week_start),
                    )
                )
            elif campaign_system.goal == SystemGoal.HOLD:
                wanted.append((CampaignWeekTarget.Metric.DAYS_UNDER_LINE, 7.0))
            elif campaign_system.goal == SystemGoal.RECON:
                # Recon theaters: find and report, not plex for VP.
                wanted.append(
                    (
                        CampaignWeekTarget.Metric.STRUCTURES_REPORTED,
                        DEFAULT_STRUCTURES_REPORTED_TARGET,
                    )
                )
            # Advantage is its own job, in one of three shapes the operator
            # picks on the arc: build ours up, knock theirs down, or hold ours.
            # Pressure / Disrupt stay on advantage + kill activity without a
            # VP or ceiling week target unless the arc asks for one.
            advantage_row = _advantage_target(campaign_system, arc)
            if advantage_row:
                wanted.append(advantage_row)
        elif campaign.is_strategic or campaign_system.goal == SystemGoal.RECON:
            # Ops theaters on structure campaigns, or any recon goal: find
            # and report citadels.
            wanted.append(
                (
                    CampaignWeekTarget.Metric.STRUCTURES_REPORTED,
                    DEFAULT_STRUCTURES_REPORTED_TARGET,
                )
            )

        for metric, target in wanted:
            row, created = _propose_target(
                campaign_system, week_start, metric, target
            )
            if created:
                proposed += 1
            # The baseline is where the week opened; a re-proposal later in
            # the week must not move it, or the ramp forgets the ground
            # already covered.
            if metric in CampaignWeekTarget.ADVANTAGE_METRICS and created:
                row.baseline = _advantage_level_now(campaign_system, metric)
                row.save(update_fields=["baseline"])
            if (
                arc
                and arc.due_at
                and metric == CampaignWeekTarget.Metric.VICTORY_POINTS
            ):
                row.projected_arc_date = _project_arc_date(
                    campaign_system, row
                )
                row.save(update_fields=["projected_arc_date"])

    return proposed


ADVANTAGE_METRIC_FOR_TASK = {
    "gain": CampaignWeekTarget.Metric.ADVANTAGE_GAIN,
    "destroy": CampaignWeekTarget.Metric.ADVANTAGE_DESTROY,
    "maintain": CampaignWeekTarget.Metric.ADVANTAGE_MAINTAIN,
}


def _advantage_target(campaign_system, arc) -> tuple[str, float] | None:
    """The advantage row the arc asks for, or None when it asks for none."""
    if not arc or arc.advantage_task not in ADVANTAGE_METRIC_FOR_TASK:
        return None
    return ADVANTAGE_METRIC_FOR_TASK[arc.advantage_task], float(
        arc.advantage_level
    )


def _advantage_level_now(campaign_system, metric) -> float:
    """Ours for gain and maintain, theirs for destroy; 0 when unread."""
    card = advantage.card_for(campaign_system)
    key = (
        "enemy_pct"
        if metric == CampaignWeekTarget.Metric.ADVANTAGE_DESTROY
        else "our_pct"
    )
    value = card.get(key)
    return float(value) if value is not None else 0.0


def _propose_target(campaign_system, week_start, metric, target):
    last_week = _actual_last_week(campaign_system, week_start, metric)

    row, created = CampaignWeekTarget.objects.get_or_create(
        campaign_system=campaign_system,
        week_start=week_start,
        metric=metric,
        defaults={
            "target": target,
            "proposed": True,
            "last_week_actual": last_week,
        },
    )
    if not created and row.proposed:
        row.target = target
        row.last_week_actual = last_week
        row.save(update_fields=["target", "last_week_actual"])
    return row, created


def week_position(campaign: Campaign, week_start: date | None = None) -> dict:
    """Where this week sits in the campaign: week n of N, day d of 7.

    Weeks are campaign weeks (Thursday to Wednesday), so the first one
    is the week the campaign opened in, however far into it that was.
    Once the campaign is over it stays on its last week, complete.
    """
    week_start = week_start or campaign_week(campaign)
    first_week = campaign_first_week(campaign)
    last_week = max(first_week, campaign_last_week(campaign))
    week_count = (last_week - first_week).days // 7 + 1
    week_index = (week_start - first_week).days // 7 + 1
    week_index = min(week_count, max(1, week_index))
    today = campaign_day(campaign_clock(campaign))
    day_index = min(7, max(1, (today - week_start).days + 1))
    return {
        "week_start": week_start,
        "week_end": week_start + timedelta(days=6),
        "week_index": week_index,
        "week_count": week_count,
        "day_index": day_index,
        "ended": campaign_has_ended(campaign),
    }


def flip_outcome(occupier_start, occupier_now) -> str | None:
    """Captured or lost, when the system changed hands since the start.

    A flip resets the contest, so the change across it means nothing; the
    flip itself is the news.
    """
    if (
        not occupier_start
        or not occupier_now
        or occupier_start == occupier_now
    ):
        return None
    if occupier_now == FACTION_MINMATAR:
        return "captured"
    if occupier_now == FACTION_AMARR:
        return "lost"
    return None


def week_system_progress(
    campaign: Campaign, week_start: date | None = None
) -> list[dict]:
    """Where each FW system stood when the week opened, and where it stands now.

    Start is the last contested/VP snapshot before the week opened (Thursday
    11:00 UTC). With no reading from before the week, start is the first
    snapshot inside it — the same fallback victory-point progress uses. Now
    is the latest snapshot (the last one before the end, once the campaign
    is over). ``flipped`` says whether it changed hands since.
    """
    week_start = week_start or campaign_week(campaign)
    window_start = week_bounds(week_start)[0]
    clock = campaign_clock(campaign)
    systems = list(
        campaign.systems.filter(
            retired_at__isnull=True, is_fw_objective=True
        ).order_by("name")
    )
    if not systems:
        return []

    by_system: dict[int, list[CampaignSystemSnapshot]] = {
        system.id: [] for system in systems
    }
    for snapshot in CampaignSystemSnapshot.objects.filter(
        campaign_system__in=systems, captured_at__lte=clock
    ).order_by("campaign_system_id", "-captured_at"):
        by_system[snapshot.campaign_system_id].append(snapshot)

    advantage_by_system: dict[int, list[CampaignAdvantageReading]] = {
        system.id: [] for system in systems
    }
    for reading in CampaignAdvantageReading.objects.filter(
        campaign_system__in=systems,
        status="accepted",
        reported_at__lte=clock,
    ).order_by("campaign_system_id", "-reported_at"):
        advantage_by_system[reading.campaign_system_id].append(reading)

    rows = []
    for system in systems:
        snaps = by_system[system.id]
        latest = snaps[0] if snaps else None
        opening = next(
            (snap for snap in snaps if snap.captured_at < window_start),
            None,
        )
        if opening is None and snaps:
            opening = snaps[-1]
        readings = advantage_by_system[system.id]
        latest_advantage = readings[0] if readings else None
        opening_advantage = next(
            (
                reading
                for reading in readings
                if reading.reported_at < window_start
            ),
            None,
        )
        if opening_advantage is None and readings:
            opening_advantage = readings[-1]
        rows.append(
            {
                "system": system.name,
                "system_id": system.id,
                "contested_start": (
                    round(opening.contested_percent, 2) if opening else None
                ),
                "contested_now": (
                    round(latest.contested_percent, 2) if latest else None
                ),
                "victory_points_start": (
                    opening.victory_points if opening else None
                ),
                "victory_points_now": (
                    latest.victory_points if latest else None
                ),
                "advantage_our_start": (
                    round(opening_advantage.our_pct, 2)
                    if opening_advantage
                    else None
                ),
                "advantage_our_now": (
                    round(latest_advantage.our_pct, 2)
                    if latest_advantage
                    else None
                ),
                "flipped": (
                    flip_outcome(
                        opening.occupier_faction_id,
                        latest.occupier_faction_id,
                    )
                    if opening and latest
                    else None
                ),
            }
        )
    return rows


def _capture_target(
    campaign_system: CampaignSystem, week_start: date
) -> float:
    """Last week's gain times 1.2, floored so it is reachable, capped so a
    good week does not set an impossible bar."""
    history = _weekly_gains(campaign_system, week_start, weeks=6)
    last_gain = history[-1] if history else 0.0
    best = max(history) if history else 0.0

    target = max(last_gain * MOMENTUM_FACTOR, MIN_WEEKLY_VP_TARGET)
    if best:
        target = min(target, best * MOMENTUM_BEST_WEEK_CAP)

    arc = getattr(campaign_system, "arc", None)
    if arc and arc.due_at:
        remaining = _vp_remaining(campaign_system)
        weeks_left = max(
            1,
            ((arc.due_at.date() - week_start).days + 6) // 7,
        )
        needed = remaining / weeks_left
        # If the arc has slipped, raise the ask gently rather than all at once.
        target = max(target, min(needed, target * 1.5))

    return round(target)


def _weekly_gains(
    campaign_system: CampaignSystem, week_start: date, weeks: int = 6
) -> list[float]:
    """Victory points gained in each of the weeks before ``week_start``."""
    gains = []
    for index in range(weeks, 0, -1):
        start = week_start - timedelta(weeks=index)
        window_start, window_end = week_bounds(start)
        first = (
            CampaignSystemSnapshot.objects.filter(
                campaign_system=campaign_system,
                captured_at__gte=window_start,
                captured_at__lt=window_end,
            )
            .order_by("captured_at")
            .first()
        )
        last = (
            CampaignSystemSnapshot.objects.filter(
                campaign_system=campaign_system,
                captured_at__gte=window_start,
                captured_at__lt=window_end,
            )
            .order_by("-captured_at")
            .first()
        )
        if first and last:
            gains.append(max(0.0, last.victory_points - first.victory_points))
    return gains


def _vp_remaining(campaign_system: CampaignSystem) -> float:
    snapshot = (
        CampaignSystemSnapshot.objects.filter(campaign_system=campaign_system)
        .order_by("-captured_at")
        .first()
    )
    if not snapshot or not snapshot.victory_points_threshold:
        return MIN_WEEKLY_VP_TARGET
    return max(
        0.0, snapshot.victory_points_threshold - snapshot.victory_points
    )


def _actual_last_week(campaign_system, week_start, metric) -> float:
    previous = CampaignWeekTarget.objects.filter(
        campaign_system=campaign_system,
        week_start=week_start - timedelta(days=7),
        metric=metric,
    ).first()
    return previous.progress if previous else 0.0


def _project_arc_date(campaign_system, row) -> date | None:
    remaining = _vp_remaining(campaign_system)
    if not row.target:
        return None
    weeks = remaining / row.target
    return campaign_week_start() + timedelta(weeks=max(1, round(weeks)))


def update_week_progress(campaign: Campaign) -> int:
    """Refresh progress and pace so the cards read on pace, behind or ahead."""
    week_start = campaign_week_start()
    window_start, window_end = week_bounds(week_start)
    now = timezone.now()
    elapsed = max(
        0.0, min(1.0, (now - window_start) / (window_end - window_start))
    )

    updated = 0
    for row in CampaignWeekTarget.objects.filter(
        campaign_system__campaign=campaign, week_start=week_start
    ).select_related("campaign_system"):
        if row.metric == CampaignWeekTarget.Metric.VICTORY_POINTS:
            # Baseline is the last reading before the week opened; only when
            # there is none do we fall back to the first reading inside it.
            first = (
                CampaignSystemSnapshot.objects.filter(
                    campaign_system=row.campaign_system,
                    captured_at__lt=window_start,
                )
                .order_by("-captured_at")
                .first()
                or CampaignSystemSnapshot.objects.filter(
                    campaign_system=row.campaign_system,
                    captured_at__gte=window_start,
                )
                .order_by("captured_at")
                .first()
            )
            last = (
                CampaignSystemSnapshot.objects.filter(
                    campaign_system=row.campaign_system,
                    captured_at__gte=window_start,
                )
                .order_by("-captured_at")
                .first()
            )
            row.progress = (
                max(0.0, last.victory_points - first.victory_points)
                if first and last
                else 0.0
            )
        elif row.metric in CampaignWeekTarget.ADVANTAGE_METRICS:
            # Level targets: progress is the level right now. Gain and
            # destroy ramp linearly from where the week opened to the
            # target; maintain expects the whole level from day one.
            row.progress = _advantage_level_now(
                row.campaign_system, row.metric
            )
            if row.metric == CampaignWeekTarget.Metric.ADVANTAGE_MAINTAIN:
                row.pace_expected = row.target
            else:
                row.pace_expected = (
                    row.baseline + (row.target - row.baseline) * elapsed
                )
            row.save(update_fields=["progress", "pace_expected"])
            updated += 1
            continue
        elif row.metric == CampaignWeekTarget.Metric.STRUCTURES_REPORTED:
            row.progress = float(
                CampaignStructure.objects.filter(
                    campaign=campaign,
                    solar_system_id=row.campaign_system.solar_system_id,
                    created_at__gte=window_start,
                    created_at__lt=window_end,
                ).count()
            )
            row.pace_expected = row.target * elapsed
            row.save(update_fields=["progress", "pace_expected"])
            updated += 1
            continue
        else:
            arc = getattr(row.campaign_system, "arc", None)
            ceiling = arc.contest_ceiling if arc else 25.0
            days_under = 0
            for offset in range(7):
                day_start = window_start + timedelta(days=offset)
                if day_start > now:
                    break
                worst = (
                    CampaignSystemSnapshot.objects.filter(
                        campaign_system=row.campaign_system,
                        captured_at__gte=day_start,
                        captured_at__lt=day_start + timedelta(days=1),
                    )
                    .order_by("-contested_percent")
                    .first()
                )
                if worst and worst.contested_percent <= ceiling:
                    days_under += 1
            row.days_under_line = days_under
            row.progress = float(days_under)

        row.pace_expected = row.target * elapsed
        row.save(
            update_fields=["progress", "pace_expected", "days_under_line"]
        )
        updated += 1

    return updated


def generate_orders(campaign: Campaign, day: date | None = None) -> int:
    """Three small orders per pilot, derived from the week's remaining gap.
    A paused campaign gets none."""
    if campaign.is_paused:
        return 0
    day = day or campaign_day()
    if CampaignDailyOrder.objects.filter(campaign=campaign, day=day).exists():
        return 0

    week_start = campaign_week_start()
    targets = list(
        CampaignWeekTarget.objects.filter(
            campaign_system__campaign=campaign, week_start=week_start
        ).select_related("campaign_system")
    )

    days_left = max(1, 7 - (day - week_start).days if day >= week_start else 7)
    active_pilots = max(
        1,
        CampaignParticipantDay.objects.filter(
            campaign=campaign, day__gte=week_start, active=True
        )
        .values("user_id")
        .distinct()
        .count(),
    )

    created = 0
    pool = dict(DEFAULT_ORDER_POINTS)
    pool.update(campaign.order_pool or {})

    # Work on the systems that are furthest behind first, and stop once the
    # day has enough orders: a wall of twelve is not a plan, and the
    # full-set bonus has to stay reachable.
    targets.sort(key=lambda row: row.progress - row.target)

    systems_with_advantage_target = {
        target.campaign_system_id
        for target in targets
        if target.metric in CampaignWeekTarget.ADVANTAGE_METRICS
    }

    for target in targets:
        if created >= MAX_SYSTEM_ORDERS_PER_DAY:
            break
        if target.metric == CampaignWeekTarget.Metric.STRUCTURES_REPORTED:
            # Ops theater recon objective; no daily plex/kill orders from it.
            continue
        gap = max(0.0, target.target - target.progress)
        share = gap / days_left / active_pilots if gap else 0.0
        gap_share_pct = (
            (share / target.target * 100.0) if target.target else 0.0
        )
        system = target.campaign_system

        if target.metric in CampaignWeekTarget.ADVANTAGE_METRICS:
            created += _advantage_orders(
                campaign, day, pool, system, target, gap_share_pct
            )
        elif system.goal == SystemGoal.TAKE:
            created += _make_order(
                campaign,
                day,
                CampaignDailyOrder.Kind.PLEX,
                pool["plex"],
                system,
                {"count": 2, "system": system.name},
                gap_share_pct,
            )
            created += _make_order(
                campaign,
                day,
                CampaignDailyOrder.Kind.KILL,
                pool["kill"],
                system,
                {"count": 1, "system": system.name},
                gap_share_pct / 2,
            )
        else:
            # A system with its own advantage target gets those orders
            # from that row, so this one only asks for defensive plexing.
            if system.id not in systems_with_advantage_target:
                arc = getattr(system, "arc", None)
                floor = arc.advantage_floor if arc else 0.0
                created += _floor_orders(
                    campaign, day, pool, system, floor, gap_share_pct
                )

            snapshot = (
                CampaignSystemSnapshot.objects.filter(campaign_system=system)
                .order_by("-captured_at")
                .first()
            )
            if snapshot and snapshot.contested_percent >= (
                DEFENSIVE_PLEX_CONTEST_THRESHOLD
            ):
                created += _make_order(
                    campaign,
                    day,
                    CampaignDailyOrder.Kind.PLEX,
                    pool["plex"],
                    system,
                    {"count": 1, "system": system.name, "defensive": True},
                    gap_share_pct,
                )

    # One order that spans the week, created on the day the week opens.
    if day == week_start:
        created += _make_order(
            campaign,
            day,
            CampaignDailyOrder.Kind.WEEKLY_ACTIVE,
            pool["weekly_active"],
            None,
            {"count": 5},
            0,
        )

    # Always something to do that does not depend on the plan.
    created += _make_order(
        campaign,
        day,
        CampaignDailyOrder.Kind.STANDING_FLEET,
        pool["standing_fleet"],
        None,
        {"minutes": 30},
        0,
    )
    created += _make_order(
        campaign,
        day,
        CampaignDailyOrder.Kind.GANG,
        pool["gang"],
        None,
        {},
        0,
    )

    return created


def _advantage_orders(campaign, day, pool, system, target, gap_share_pct):
    """Orders for an advantage task row, while it is not yet met.

    Gain and maintain ask for our advantage sites and generation; destroy
    asks for the sites that remove theirs (the same in-game family, so the
    same order kind), until the enemy level is at or under the target.
    """
    level = _advantage_level_now(system, target.metric)
    unmet = (
        level > target.target
        if target.lower_is_better
        else level < target.target
    )
    if not unmet:
        return 0
    created = _make_order(
        campaign,
        day,
        CampaignDailyOrder.Kind.ADVANTAGE_SITE,
        pool["advantage_site"],
        system,
        {"system": system.name, "task": target.metric},
        gap_share_pct,
    )
    if not target.lower_is_better:
        created += _make_order(
            campaign,
            day,
            CampaignDailyOrder.Kind.ADVANTAGE_GENERATED,
            pool["advantage_generated"],
            system,
            {"count": 6, "system": system.name},
            gap_share_pct,
        )
    return created


def _floor_orders(campaign, day, pool, system, floor, gap_share_pct):
    """Run a site when we do not know where we stand; generate when we
    know we are under the floor."""
    net = advantage.card_for(system).get("net_pct")
    created = 0
    if net is None or net < floor:
        created += _make_order(
            campaign,
            day,
            CampaignDailyOrder.Kind.ADVANTAGE_SITE,
            pool["advantage_site"],
            system,
            {"system": system.name},
            gap_share_pct,
        )
    if net is not None and net < floor:
        created += _make_order(
            campaign,
            day,
            CampaignDailyOrder.Kind.ADVANTAGE_GENERATED,
            pool["advantage_generated"],
            system,
            {"count": 6, "system": system.name},
            gap_share_pct,
        )
    return created


def _make_order(campaign, day, kind, points, system, params, gap_share_pct):
    CampaignDailyOrder.objects.create(
        campaign=campaign,
        day=day,
        kind=kind,
        points=points,
        params=params,
        campaign_system=system,
        gap_share_pct=round(gap_share_pct, 2),
        scope="all",
    )
    return 1


def orders_for(
    campaign: Campaign, user, day: date | None = None
) -> list[dict]:
    """Today's orders with this pilot's progress attached."""
    day = day or campaign_day()
    orders = CampaignDailyOrder.objects.filter(
        campaign=campaign, day=day
    ).select_related("campaign_system")

    progress = {
        row.order_id: row
        for row in CampaignOrderProgress.objects.filter(
            order__campaign=campaign, order__day=day, user=user
        )
    }

    result = []
    for order in orders:
        row = progress.get(order.id)
        result.append(
            {
                "id": order.id,
                "kind": order.kind,
                "label": order.get_kind_display(),
                "params": order.params,
                "system": (
                    order.campaign_system.name
                    if order.campaign_system
                    else None
                ),
                "gap_share_pct": order.gap_share_pct,
                "progress": row.progress if row else 0,
                "completed": bool(row and row.completed_at),
            }
        )
    return result


def evaluate_orders(campaign: Campaign, day: date | None = None) -> int:
    """Mark orders done from what we already attributed. Never self-reported."""
    day = day or campaign_day()
    orders = list(
        CampaignDailyOrder.objects.filter(campaign=campaign, day=day)
    )
    # The weekly order is issued on the day the week opens but is judged on
    # every day of that week; otherwise it could only ever reach one day.
    week_start = week_start_for(day)
    if week_start != day:
        orders += list(
            CampaignDailyOrder.objects.filter(
                campaign=campaign,
                day=week_start,
                kind=CampaignDailyOrder.Kind.WEEKLY_ACTIVE,
            )
        )
    if not orders:
        return 0

    # One grouped query for the weekly order instead of one per pilot.
    active_days_by_user = {}
    if any(o.kind == CampaignDailyOrder.Kind.WEEKLY_ACTIVE for o in orders):
        active_days_by_user = dict(
            CampaignParticipantDay.objects.filter(
                campaign=campaign, day__gte=week_start, active=True
            )
            .values("user_id")
            .annotate(days=Count("id"))
            .values_list("user_id", "days")
        )

    gangs_by_user = {}
    if any(o.kind == CampaignDailyOrder.Kind.GANG for o in orders):
        gangs_by_user = {
            user_id: values["gangs"]
            for user_id, values in fleet_service.attendance_for_day(
                campaign, day
            ).items()
        }

    day_rows = list(
        CampaignParticipantDay.objects.filter(campaign=campaign, day=day)
    )
    existing = {
        (row.order_id, row.user_id): row
        for row in CampaignOrderProgress.objects.filter(
            order__in=[order.id for order in orders]
        )
    }

    completed = 0
    to_create = []
    to_update = []
    now = timezone.now()

    for row in day_rows:
        for order in orders:
            # A personal order belongs to one pilot; everyone else is not
            # failing it, they simply do not have it.
            if order.scope == "user" and order.user_id != row.user_id:
                continue

            achieved = _order_progress(
                order, row, gangs_by_user, active_days_by_user
            )
            required = float(order.params.get("count", 1) or 1)
            progress_row = existing.get((order.id, row.user_id))

            if progress_row is None:
                progress_row = CampaignOrderProgress(
                    order=order, user_id=row.user_id
                )
                to_create.append(progress_row)
            else:
                to_update.append(progress_row)

            progress_row.progress = min(achieved, required)
            if achieved >= required and not progress_row.completed_at:
                progress_row.completed_at = now
                completed += 1

    if to_create:
        CampaignOrderProgress.objects.bulk_create(
            to_create, ignore_conflicts=True
        )
    if to_update:
        CampaignOrderProgress.objects.bulk_update(
            to_update, ["progress", "completed_at"]
        )

    return completed


def _order_progress(
    order: CampaignDailyOrder,
    row,
    gangs_by_user: dict | None = None,
    active_days_by_user: dict | None = None,
) -> float:
    if (
        order.kind == CampaignDailyOrder.Kind.WEEKLY_ACTIVE
        and active_days_by_user is not None
    ):
        return float(active_days_by_user.get(row.user_id, 0))
    if order.kind == CampaignDailyOrder.Kind.WEEKLY_ACTIVE:
        # Measured across the week, not the day it was issued on.
        return float(
            CampaignParticipantDay.objects.filter(
                campaign_id=order.campaign_id,
                user_id=row.user_id,
                day__gte=week_start_for(order.day),
                active=True,
            ).count()
        )

    kind = order.kind
    mapping = {
        CampaignDailyOrder.Kind.KILL: row.kills,
        CampaignDailyOrder.Kind.GANG_KILL: row.gang_kills,
        CampaignDailyOrder.Kind.PLEX: row.complexes,
        CampaignDailyOrder.Kind.ADVANTAGE_SITE: row.advantage_sites,
        CampaignDailyOrder.Kind.ADVANTAGE_GENERATED: row.advantage_generated,
        CampaignDailyOrder.Kind.SUPPLY_CACHE: row.supply_caches,
        CampaignDailyOrder.Kind.ADVANTAGE_REPORT: row.advantage_readings,
        CampaignDailyOrder.Kind.FLEET: row.fleets_attended,
        # Gang fleets this pilot formed or joined that day.
        CampaignDailyOrder.Kind.GANG: (gangs_by_user or {}).get(
            row.user_id, 0
        ),
        CampaignDailyOrder.Kind.STANDING_FLEET: (
            1 if row.standing_fleet_day else 0
        ),
        CampaignDailyOrder.Kind.FIRST_KILL: row.kills,
        CampaignDailyOrder.Kind.FIRST_PLEX: row.complexes,
    }
    return float(mapping.get(kind, 0))


def draft_commander_order(campaign: Campaign) -> str:
    """One line above the orders, written from the plan when nobody writes it."""
    week_start = campaign_week_start()
    behind = [
        row
        for row in CampaignWeekTarget.objects.filter(
            campaign_system__campaign=campaign, week_start=week_start
        ).select_related("campaign_system")
        if row.pace == "behind"
    ]
    if behind:
        names = ", ".join(row.campaign_system.name for row in behind[:2])
        return f"We are behind in {names}. Plex there first tonight."

    totals = CampaignParticipantDay.objects.filter(
        campaign=campaign, day__gte=week_start
    ).aggregate(complexes=Sum("complexes"))
    return (
        f"On pace: {stats.week_kills(campaign)} kills and "
        f"{totals['complexes'] or 0} complexes this week. Keep it rolling."
    )
