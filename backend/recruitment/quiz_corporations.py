"""What the corporation quiz knows about each corporation it can end on."""

from __future__ import annotations

from django.db.models import Q

from app.cache import CachedRollup
from applications.l3arn import is_l3arn_corporation
from applications.models import CorporationRequirement as Rule
from eveonline.constants import (
    HOLDING_CORPORATION_TICKER,
    MINMATAR_FLEET_ALLIANCE_ID,
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)
from eveonline.helpers.corporations.prime_timezones import (
    prime_timezones,
    timezone_pilots,
)
from eveonline.helpers.corporations.stats_cache import corporation_stats
from eveonline.helpers.corporations.summary import (
    KILL_FLEET,
    KILL_SMALL_GANG,
)
from eveonline.models import EveCorporation
from recruitment.quiz import (
    BIG_FLEETS,
    NEED_KILLS,
    NEED_SHIPS,
    NEED_SKILL_POINTS,
    SMALL_GANGS,
    Candidate,
    Need,
)

# Anyone can ask, and every answer needs the same corporations.
CANDIDATES = CachedRollup(
    key="corporation_quiz_candidates:v3",
    ttl=5 * 60,
    lock_key="corporation_quiz_candidates:refreshing",
    lock_ttl=30,
)

# In this order: the first one a corporation requires is the one shown.
_NEEDS = {
    Rule.KIND_KILLS: NEED_KILLS,
    Rule.KIND_SKILL_POINTS: NEED_SKILL_POINTS,
    Rule.KIND_SHIPS: NEED_SHIPS,
}


def _recruiting() -> list[EveCorporation]:
    """Recruiting corporations that list when they play: ours, and the
    associates that mine. One without timezones never fits an answer about
    when."""
    ours = Q(alliance__alliance_id=MINMATAR_FLEET_ALLIANCE_ID)
    miners = Q(
        alliance__alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
        activity_focus__in=[
            EveCorporation.ActivityFocus.MINING,
            EveCorporation.ActivityFocus.BOTH,
        ],
    )
    return list(
        EveCorporation.objects.filter(ours | miners, recruitment_active=True)
        .exclude(timezones="")
        .exclude(ticker=HOLDING_CORPORATION_TICKER)
        .order_by("name")
    )


def _needs(corporations: list[EveCorporation]) -> dict[int, Need]:
    """Corporation pk -> the rule that a pilot new to PvP won't meet."""
    needs: dict[int, Need] = {}
    rules = Rule.objects.filter(
        corporation__in=corporations,
        importance=Rule.IMPORTANCE_REQUIRED,
        kind__in=list(_NEEDS),
    )
    order = list(_NEEDS)
    for rule in sorted(rules, key=lambda r: (order.index(r.kind), r.id)):
        needs.setdefault(
            rule.corporation_id,
            Need(_NEEDS[rule.kind], (rule.params or {}).get("minimum")),
        )
    return needs


def _kill_shares(stats: dict) -> dict[str, int]:
    kills = (stats.get("public_summary") or {}).get("kills") or {}
    total = kills.get("killmails") or 0
    if not total:
        return {}
    counts = {row["key"]: row["count"] for row in kills.get("slices", [])}
    return {
        SMALL_GANGS: round(100 * counts.get(KILL_SMALL_GANG, 0) / total),
        BIG_FLEETS: round(100 * counts.get(KILL_FLEET, 0) / total),
    }


def _kill_hours(stats: dict) -> list[int]:
    """The corporation page's kills by EVE weekday and hour, in one row."""
    heatmap = (stats.get("about") or {}).get("heatmap") or []
    return [kills for day in heatmap for kills in day]


def quiz_candidates() -> list[Candidate]:
    """Who the quiz can end on, at most five minutes old."""
    return CANDIDATES.get_or_compute(_compute_candidates)


def _compute_candidates() -> list[Candidate]:
    """Fight sizes, kill times and pilot counts come from the cached corporation stats;
    a corporation whose stats aren't there yet doesn't fit on size, and is
    matched on the timezones it lists."""
    corporations = _recruiting()
    regions = prime_timezones(corporations)
    pilots = timezone_pilots()
    needs = _needs(corporations)
    candidates = []
    for corporation in corporations:
        corporation_id = corporation.corporation_id
        if not regions[corporation_id]:
            continue
        stats = corporation_stats(corporation_id) or {}
        candidates.append(
            Candidate(
                corporation_id=corporation_id,
                name=corporation.name,
                academy=is_l3arn_corporation(corporation),
                mines=corporation.activity_focus
                == EveCorporation.ActivityFocus.MINING,
                pilots=stats.get("human_count"),
                kill_shares=_kill_shares(stats),
                activity_pilots=stats.get("activity_pilots") or {},
                regions=regions[corporation_id],
                kill_hours=_kill_hours(stats),
                region_pilots=pilots.get(corporation_id, {}),
                need=needs.get(corporation.pk),
                new_pilots=corporation.new_pilots_line,
            )
        )
    return candidates
