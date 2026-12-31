"""How likely a pilot is to come to a fleet they are invited to.

Worked out from our own past invites: for each one, count the fleets the
pilot flew within two hours of the same time of day in the 60 days before,
and see whether they joined the fleet they were invited to, in any ship. The
share of each group that came is that group's chance. A scheduled task keeps
the groups in the cache; a page only counts the fleets of the pilots it lists.
See docs/fleets/private-fleets.md, "Likely to come".
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Iterable

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from app.cache import CachedRollup
from eveonline.models import EveCharacter
from fleets.helpers.visibility import alliance_fleets_q
from fleets.models import EveFleet, EveFleetInstanceMember, EveFleetInvite

LOOK_BACK = timedelta(days=60)
SAME_TIME = timedelta(hours=2)
# Older invites say little about who comes now.
INVITES_SINCE = timedelta(days=365)
# Fewest fleets a pilot flew at that time of day, for each group.
GROUPS_FROM = (15, 10, 6, 3, 1, 0)
# A group with fewer past invites than this takes its neighbour's chance.
MIN_INVITES = 10

_DAY = 24 * 60 * 60


def _queue_refresh() -> None:
    from fleets.tasks import (  # pylint: disable=import-outside-toplevel
        refresh_invite_chances,
    )

    refresh_invite_chances.delay()


CHANCES = CachedRollup(
    key="fleets:invite_chances:v1",
    ttl=3 * _DAY,
    lock_key="fleets:invite_chances:computing",
    lock_ttl=10 * 60,
    enqueue=_queue_refresh,
)


def same_time_of_day(one: datetime, other: datetime) -> bool:
    """Within two hours on the clock, also across midnight."""
    apart = abs((one - other).total_seconds()) % _DAY
    return min(apart, _DAY - apart) <= SAME_TIME.total_seconds()


def _tracked_fleets(query: Q) -> dict[int, datetime]:
    """Fleet -> start, of those where we saw who joined."""
    return dict(
        EveFleet.objects.filter(
            query,
            Exists(
                EveFleetInstanceMember.objects.filter(
                    eve_fleet_instance__eve_fleet_id=OuterRef("id")
                )
            ),
        ).values_list("id", "start_time")
    )


def _joined(fleet_ids: Iterable[int], user_ids) -> set[tuple[int, int]]:
    """(pilot, fleet) for every fleet one of their characters joined."""
    owners = dict(
        EveCharacter.objects.filter(user_id__in=list(user_ids)).values_list(
            "character_id", "user_id"
        )
    )
    return {
        (owners[character_id], fleet_id)
        for character_id, fleet_id in EveFleetInstanceMember.objects.filter(
            eve_fleet_instance__eve_fleet_id__in=list(fleet_ids),
            character_id__in=list(owners),
        )
        .order_by()
        .values_list("character_id", "eve_fleet_instance__eve_fleet_id")
        .distinct()
    }


def fleets_flown(
    user_ids, start: datetime, now: datetime | None = None
) -> tuple[int, dict[int, int]]:
    """How many fleets there were around ``start``'s time of day in the 60
    days before it, and how many of them each pilot flew."""
    now = now or timezone.now()
    fleets = [
        fleet_id
        for fleet_id, at in _tracked_fleets(
            alliance_fleets_q()
            & Q(
                start_time__gte=start - LOOK_BACK,
                start_time__lt=min(start, now),
            )
        ).items()
        if same_time_of_day(at, start)
    ]
    counts: dict[int, int] = defaultdict(int)
    if fleets:
        for user_id, _ in _joined(fleets, user_ids):
            counts[user_id] += 1
    return len(fleets), dict(counts)


def group_from(flown: int) -> int:
    """The group a pilot with this many fleets is in, by its lowest count."""
    return next(low for low in GROUPS_FROM if flown >= low)


def _shares(invites: dict[int, int], came: dict[int, int]) -> dict[int, float]:
    """Group -> the share that came. A group with too few invites takes the
    chance of the group below it, or else the one above. Empty when no group
    has enough."""
    known = {
        low: came[low] / invites[low]
        for low in GROUPS_FROM
        if invites[low] >= MIN_INVITES
    }
    if not known:
        return {}
    out = {}
    for low in GROUPS_FROM:
        below = [other for other in known if other <= low]
        out[low] = known[max(below) if below else min(known)]
    return out


def compute_chances(now: datetime | None = None) -> dict[int, float]:
    """Group -> how likely its pilots are to come, from past invites."""
    now = now or timezone.now()
    rows = list(
        EveFleetInvite.objects.filter(
            eve_fleet__status="complete",
            eve_fleet__start_time__gte=now - INVITES_SINCE,
            eve_fleet__start_time__lt=now,
        )
        # The invite never reached them.
        .exclude(dm_delivered=False).values_list(
            "user_id", "eve_fleet_id", "eve_fleet__start_time"
        )
    )
    invited_to = {fleet_id: start for _, fleet_id, start in rows}
    if not rows:
        return {}
    user_ids = {user_id for user_id, _, _ in rows}
    tracked = _tracked_fleets(Q(id__in=list(invited_to)))
    counted = _tracked_fleets(
        alliance_fleets_q()
        & Q(
            start_time__gte=min(invited_to.values()) - LOOK_BACK,
            start_time__lt=now,
        )
    )
    joined = _joined({*tracked, *counted}, user_ids)
    before = {
        fleet_id: {
            other
            for other, at in counted.items()
            if start - LOOK_BACK <= at < start and same_time_of_day(at, start)
        }
        for fleet_id, start in tracked.items()
    }
    flown_by: dict[int, set[int]] = defaultdict(set)
    for user_id, fleet_id in joined:
        flown_by[user_id].add(fleet_id)
    invites: dict[int, int] = defaultdict(int)
    came: dict[int, int] = defaultdict(int)
    for user_id, fleet_id, _ in rows:
        # Nobody was seen joining it, so it says nothing about who came.
        if fleet_id not in tracked:
            continue
        low = group_from(len(flown_by[user_id] & before[fleet_id]))
        invites[low] += 1
        came[low] += fleet_id in flown_by[user_id]
    return _shares(invites, came)


def refresh_chances() -> int:
    """Work the chances out again and keep them. Returns how many groups
    have one."""
    chances = compute_chances()
    CHANCES.store(chances)
    return len(chances)


def in_ten(chance: float) -> int:
    """As shown: "7 in 10". Never none and never all."""
    return min(max(round(chance * 10), 1), 9)
