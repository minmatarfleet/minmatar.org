"""The six weekly tops, across the whole alliance.

A week opens on Thursday at 11:00 EVE, like a campaign's. Each top goes to one
pilot; a tie goes to whoever has more kills that week. Kills are ships with a
pilot in them: capsules, structures and our own don't count.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from achievements.constants import (
    OUR_ALLIANCE_IDS,
    ROLE_DAMAGE,
    WEEKLY_TOPS,
    WEEKLY_TOPS_DELAY_HOURS,
    WEEKLY_TOPS_START,
)
from achievements.helpers.roles import role_fleets
from achievements.models import WeeklyTop
from campaigns.helpers import campaign_week_start, week_bounds
from eveonline.helpers.characters.identity import owner_user_ids
from eveonline.killmail_classes import (
    CAPSULE_TYPE_IDS,
    SMALL_GANG_MAX_ATTACKERS,
    SOLO_MAX_ATTACKERS,
)
from eveonline.models import EveCharacterKillmailAttacker
from eveuniverse.models import EveType
from feed.constants import CAPITAL_SHIP_GROUPS
from fleets.helpers.metrics import fleets_led_by_user, led_fleets


def _count_kills(start, end, counts: dict[str, Counter]) -> Counter:
    capitals = set(
        EveType.objects.filter(
            eve_group__name__in=CAPITAL_SHIP_GROUPS
        ).values_list("id", flat=True)
    )
    attackers = defaultdict(list)
    for killmail_id, character_id, alliance_id, ship_id in (
        EveCharacterKillmailAttacker.objects.filter(
            killmail__killmail_time__gte=start,
            killmail__killmail_time__lt=end,
            killmail__victim_character_id__isnull=False,
        )
        .exclude(killmail__ship_type_id__in=CAPSULE_TYPE_IDS)
        .exclude(killmail__victim_alliance_id__in=OUR_ALLIANCE_IDS)
        .values_list(
            "killmail_id", "character_id", "alliance_id", "ship_type_id"
        )
    ):
        attackers[killmail_id].append((character_id, alliance_id, ship_id))

    owners = owner_user_ids(
        {
            character_id
            for rows in attackers.values()
            for character_id, alliance_id, _ in rows
            if character_id and alliance_id in OUR_ALLIANCE_IDS
        }
    )
    total: Counter = Counter()
    for rows in attackers.values():
        ours = [
            (owners[character_id], ship_id)
            for character_id, alliance_id, ship_id in rows
            if alliance_id in OUR_ALLIANCE_IDS and character_id in owners
        ]
        pilots = {user_id for user_id, _ in ours}
        total.update(pilots)
        if len(rows) <= SOLO_MAX_ATTACKERS:
            counts["solo"].update(pilots)
        elif len(rows) <= SMALL_GANG_MAX_ATTACKERS:
            counts["small-gang"].update(pilots)
        counts["capital"].update(
            {user_id for user_id, ship_id in ours if ship_id in capitals}
        )
    return total


def _count_fleets(start, end, counts: dict[str, Counter]) -> None:
    fleets = led_fleets(start, end)
    for user_id, roles in role_fleets(fleets).items():
        counts["fleet"][user_id] = len(set().union(*roles.values()))
        support = [ids for role, ids in roles.items() if role != ROLE_DAMAGE]
        if support:
            counts["support"][user_id] = len(set().union(*support))
    for row in fleets_led_by_user(fleets):
        counts["fc"][row["created_by_id"]] = row["fleet_count"]


def close_week(week_start: date) -> int:
    """Decide one week's tops. A top already given is left alone."""
    start, end = week_bounds(week_start)
    counts: dict[str, Counter] = {code: Counter() for code in WEEKLY_TOPS}
    kills = _count_kills(start, end, counts)
    _count_fleets(start, end, counts)
    active = set(
        User.objects.filter(is_active=True).values_list("id", flat=True)
    )
    given = 0
    # All six or none: the next run starts at the week after the newest row.
    with transaction.atomic():
        for code, counter in counts.items():
            ranked = [row for row in counter.items() if row[0] in active]
            if not ranked:
                continue
            user_id, value = min(
                ranked, key=lambda row: (-row[1], -kills[row[0]], row[0])
            )
            _, created = WeeklyTop.objects.get_or_create(
                code=code,
                week_start=week_start,
                defaults={"user_id": user_id, "value": value},
            )
            given += created
    return given


def close_finished_weeks() -> int:
    """Every finished week since the last one decided. The first run decides
    them all, back to when killmails begin."""
    settled = timezone.now() - timedelta(hours=WEEKLY_TOPS_DELAY_HOURS)
    last_finished = campaign_week_start(settled) - timedelta(days=7)
    newest = (
        WeeklyTop.objects.order_by("-week_start")
        .values_list("week_start", flat=True)
        .first()
    )
    week = newest + timedelta(days=7) if newest else WEEKLY_TOPS_START
    given = 0
    while week <= last_finished:
        given += close_week(week)
        week += timedelta(days=7)
    return given
