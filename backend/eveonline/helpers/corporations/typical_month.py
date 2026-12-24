"""What a normal month is like for one pilot of a corporation.

The median active pilot in each of the last full EVE months, then the
average of those months. The median, because a few very active pilots pull a
mean far above what most pilots do.

* A person counts once, however many characters they have here.
* Only Active pilots: Trial, On Leave and Alumni are left out.
* An Active pilot who did nothing counts as zero.
* A person counts from the month after they joined, so a corporation that
  is growing doesn't look quieter than it is.

Hours in voice are not here: the site records minutes in Discord but not in
Mumble, so the figure would fall as fleets move to Mumble.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from statistics import median

from django.contrib.auth.models import User

from app.eve_time import month_key
from eveonline.helpers.corporations.kills import RecentKills, full_months
from fleets.helpers.private_visibility import private_hidden_q
from fleets.models import EveFleetInstanceMember
from groups.models import UserCommunityStatus

FULL_MONTHS = 3
# Below this a median says more about one person than about the corporation.
MIN_PILOTS = 5


def typical_month(
    owners: dict[int, int],
    stints: dict[int, datetime],
    kills: RecentKills,
    now: datetime,
) -> dict | None:
    """``{fleets, kills, months: [{month, fleets, kills}]}``, or None when
    a month has too few pilots or nobody typically flies.

    ``owners`` maps character to user id (negative when unlinked) and
    ``stints`` character to when they joined, as in ``about``.
    """
    starts = full_months(now, FULL_MONTHS)
    pilots = _active_users({owner for owner in owners.values() if owner > 0})
    characters = {cid: o for cid, o in owners.items() if o in pilots}
    joined = _joined(characters, stints)
    fleets = _fleets(characters, starts)
    killmails = _killmails(characters, kills)
    months = []
    for start in starts[:-1]:
        members = [
            pilot
            for pilot in pilots
            if joined.get(pilot) is None or joined[pilot] < start
        ]
        if len(members) < MIN_PILOTS:
            return None
        key = month_key(start)
        months.append(
            {
                "month": key,
                "fleets": _median(fleets, members, key),
                "kills": _median(killmails, members, key),
            }
        )
    result = {
        metric: round(sum(month[metric] for month in months) / len(months))
        for metric in ("fleets", "kills")
    }
    if not any(result.values()):
        return None
    return {**result, "months": months}


def _median(counts, members, key) -> int:
    return round(median(len(counts.get((p, key), ())) for p in members))


def _active_users(user_ids: set[int]) -> set[int]:
    return set(
        User.objects.filter(
            id__in=user_ids,
            community_status__status=UserCommunityStatus.STATUS_ACTIVE,
        ).values_list("id", flat=True)
    )


def _joined(characters, stints) -> dict[int, datetime]:
    """When each person's first character here joined."""
    joined: dict[int, datetime] = {}
    for character_id, owner in characters.items():
        start = stints.get(character_id)
        if start and (owner not in joined or start < joined[owner]):
            joined[owner] = start
    return joined


def _fleets(characters, starts) -> dict[tuple[int, str], set[int]]:
    rows = (
        EveFleetInstanceMember.objects.filter(
            character_id__in=list(characters),
            join_time__gte=starts[0],
            join_time__lt=starts[-1],
        )
        # This is on a public page: private fleets stay out.
        .exclude(
            private_hidden_q("eve_fleet_instance__eve_fleet__")
        ).values_list("character_id", "join_time", "eve_fleet_instance_id")
    )
    found = defaultdict(set)
    for character_id, join_time, instance_id in rows:
        found[(characters[character_id], month_key(join_time))].add(
            instance_id
        )
    return found


def _killmails(characters, kills) -> dict[tuple[int, str], set[int]]:
    found = defaultdict(set)
    for character_id, owner in characters.items():
        for killmail_id, when in kills.history(character_id):
            found[(owner, month_key(when))].add(killmail_id)
    return found
