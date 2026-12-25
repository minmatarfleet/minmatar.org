"""One month of the Mining group, per pilot: ore, buyback and fleets.

Feeds the group's Activity tab. Slow (it reads the mining and buyback
ledgers), so only Celery calls ``month_figures``. Mining and buyback count
the characters pilots added to their membership; months are EVE (UTC)
calendar months.
"""

from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone

from django.db.models import Min

from app.cache import CachedRollup
from buyback.helpers.member_activity import member_buyback_m3
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.helpers.corporations.mining_activity import (
    ore_m3,
    ore_types,
    scoped_owners,
)
from eveonline.models import EveCharacter
from eveonline.models.characters import EveCharacterMiningEntry
from fleets.models import EveFleet, EveFleetInstanceMember
from tribes.models import (
    TribeGroup,
    TribeGroupMembership,
    TribeGroupMembershipCharacter,
)

MINING_GROUP_CODE = "supply.mining"
# Warmed every 30 minutes; the cache outlasts one missed run.
MINING_MONTH_CACHE_SECONDS = 3600


def previous_month(month: date) -> date:
    return (month.replace(day=1) - timedelta(days=1)).replace(day=1)


def next_month(month: date) -> date:
    return (month.replace(day=28) + timedelta(days=4)).replace(day=1)


def _start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def _mined_by_day(
    character_pks, start: date, end: date
) -> list[tuple[int, date, float]]:
    """(character pk, day, m³) for ledger rows in ``[start, end)``."""
    entries = list(
        EveCharacterMiningEntry.objects.filter(
            character_id__in=character_pks, date__gte=start, date__lt=end
        ).values_list("character_id", "eve_type_id", "date", "quantity")
    )
    types = ore_types({type_id for _, type_id, _, _ in entries})
    return [
        (pk, day, ore_m3(type_id, quantity, types) or 0.0)
        for pk, type_id, day, quantity in entries
    ]


def total_mined_m3(group: TribeGroup, start: date, end: date) -> float:
    """m³ the group's added characters mined in ``[start, end)``."""
    pks = TribeGroupMembershipCharacter.objects.filter(
        membership__tribe_group=group,
        membership__status=TribeGroupMembership.STATUS_ACTIVE,
    ).values_list("character_id", flat=True)
    return sum(m3 for _, _, m3 in _mined_by_day(list(pks), start, end))


def _group_fleets(group: TribeGroup):
    return EveFleet.objects.filter(host_group=group).exclude(
        status="cancelled"
    )


def _next_fleet(group: TribeGroup, now: datetime, **filters) -> dict | None:
    fleet = (
        _group_fleets(group)
        .filter(start_time__gte=now, **filters)
        .order_by("start_time", "pk")
        .first()
    )
    if fleet is None:
        return None
    mains = primary_characters_for_users([fleet.created_by_id])
    main = mains.get(fleet.created_by_id)
    return {
        "id": fleet.pk,
        "start_time": fleet.start_time.isoformat(),
        "fc_name": main.character_name if main else "",
    }


def month_figures(
    group: TribeGroup,
    month: date,
    today: date,
    now: datetime | None = None,
) -> dict:
    """The month's figures. ``today`` bounds the running month and the
    same-days comparison with the month before; ``now`` separates fleets
    that have started from upcoming ones."""
    month = month.replace(day=1)
    before = previous_month(month)
    length = monthrange(month.year, month.month)[1]
    last_day = min(today, month.replace(day=length))
    days_in = max((last_day - month).days + 1, 0)
    # A finished month compares with the whole month before it.
    same_days_end = (
        month
        if days_in >= length
        else min(before + timedelta(days=days_in), month)
    )
    end = _start(month + timedelta(days=days_in))
    now = now or datetime.now(timezone.utc)
    # A fleet counts once it has started.
    fleets_end = min(end, now)

    memberships = TribeGroupMembership.objects.filter(
        tribe_group=group, status=TribeGroupMembership.STATUS_ACTIVE
    )
    user_ids = list(memberships.values_list("user_id", flat=True))
    added_pks = set(
        TribeGroupMembershipCharacter.objects.filter(
            membership__in=memberships
        ).values_list("character_id", flat=True)
    )
    owned = list(EveCharacter.objects.filter(user_id__in=user_ids))
    added = [c for c in owned if c.pk in added_pks]
    user_by_pk = {c.pk: c.user_id for c in added}
    user_by_character = {c.character_id: c.user_id for c in owned}

    mined = defaultdict(float)
    previous = defaultdict(float)
    previous_same_days = defaultdict(float)
    for pk, day, m3 in _mined_by_day(list(user_by_pk), before, end.date()):
        user_id = user_by_pk[pk]
        if day >= month:
            mined[user_id] += m3
            continue
        previous[user_id] += m3
        if day < same_days_end:
            previous_same_days[user_id] += m3

    sold = defaultdict(float)
    for character_id, m3 in member_buyback_m3(
        [c.character_id for c in added], _start(month), end
    ).items():
        sold[user_by_character[character_id]] += m3

    led = defaultdict(int)
    for user_id in (
        _group_fleets(group)
        .filter(start_time__gte=_start(month), start_time__lt=fleets_end)
        .values_list("created_by_id", flat=True)
    ):
        led[user_id] += 1

    joined = defaultdict(set)
    first_on: dict[int, date] = {}
    attendance = (
        EveFleetInstanceMember.objects.filter(
            eve_fleet_instance__eve_fleet__in=_group_fleets(group),
            eve_fleet_instance__eve_fleet__start_time__lt=fleets_end,
            character_id__in=user_by_character,
        )
        .values("character_id", "eve_fleet_instance__eve_fleet_id")
        .annotate(start=Min("eve_fleet_instance__eve_fleet__start_time"))
    )
    for row in attendance:
        user_id = user_by_character[row["character_id"]]
        day = row["start"].astimezone(timezone.utc).date()
        first_on[user_id] = min(day, first_on.get(user_id, day))
        if day >= month:
            joined[user_id].add(row["eve_fleet_instance__eve_fleet_id"])

    scoped = scoped_owners(added, {c.character_id: c.user_id for c in added})
    with_access = scoped_owners(
        added, {c.character_id: c.character_id for c in added}
    )
    mains = primary_characters_for_users(user_ids)
    pilots = {}
    for user_id in user_ids:
        main = mains.get(user_id)
        theirs = [c for c in owned if c.user_id == user_id]
        uncounted = sorted(
            c.character_name for c in theirs if c.pk not in added_pks
        )
        counted = [c for c in theirs if c.pk in added_pks]
        unreadable = [c for c in counted if c.character_id not in with_access]
        # A pilot with no primary character is still listed by a name.
        named = main or next(iter(counted or theirs), None)
        # The character a token is missing for: an added one, else the main
        # of a pilot who has added none.
        grant = next(iter(unreadable), None if counted else main)
        first = first_on.get(user_id)
        pilots[user_id] = {
            "name": named.character_name if named else "",
            "character_id": named.character_id if named else None,
            "grant_character_id": grant.character_id if grant else None,
            "mined_m3": round(mined[user_id]),
            "previous_m3": round(previous[user_id]),
            "previous_same_days_m3": round(previous_same_days[user_id]),
            "buyback_m3": round(sold[user_id]),
            "fleets_led": led[user_id],
            "fleets_joined": len(joined[user_id]),
            "first_fleet_on": (
                first.isoformat() if first and first >= month else None
            ),
            "has_mining_access": user_id in scoped,
            "characters_counted": len(counted) - len(unreadable),
            "characters_total": len(theirs),
            "uncounted_names": uncounted,
        }

    return {
        "month": f"{month:%Y-%m}",
        "as_of": last_day.isoformat(),
        "total_m3": round(sum(mined.values())),
        "same_days_previous_m3": round(sum(previous_same_days.values())),
        "pilots": pilots,
        "next_fleet": _next_fleet(group, now),
        "next_open_fleet": _next_fleet(group, now, open_to_alliance=True),
    }


def _ranked(pilots: dict, value, *, reverse: bool = True) -> list[dict]:
    rows = [
        {
            "user_id": user_id,
            "name": pilot["name"],
            "character_id": pilot["character_id"],
            "value": value(pilot),
        }
        for user_id, pilot in pilots.items()
    ]
    rows = [row for row in rows if row["value"]]
    rows.sort(key=lambda row: row["name"].lower())
    rows.sort(key=lambda row: row["value"], reverse=reverse)
    return rows


def _gain(pilot: dict) -> int:
    before = pilot["previous_same_days_m3"]
    if not before or not pilot["has_mining_access"]:
        return 0
    return max(pilot["mined_m3"] - before, 0)


def top_lists(pilots: dict) -> dict[str, list[dict]]:
    """Every ranked pilot per list, best first; callers cut them."""
    return {
        "mined": _ranked(
            pilots,
            lambda p: p["mined_m3"] if p["has_mining_access"] else 0,
        ),
        "buyback": _ranked(pilots, lambda p: p["buyback_m3"]),
        "fleets_led": _ranked(pilots, lambda p: p["fleets_led"]),
        "improved": _ranked(pilots, _gain),
        "first_fleet": _ranked(pilots, lambda p: p["first_fleet_on"] or ""),
    }


def _queue_refresh(group_id: int, month: str) -> None:
    # Imported here: the task module imports this helper.
    from tribes.tasks import (  # pylint: disable=import-outside-toplevel
        refresh_tribe_mining_month,
    )

    refresh_tribe_mining_month.apply_async(args=[group_id, month])


MINING_MONTH = CachedRollup(
    key="tribes:mining_month:v1:{group_id}:{month}",
    ttl=MINING_MONTH_CACHE_SECONDS,
    lock_key="tribes:mining_month:refreshing:{group_id}:{month}",
    lock_ttl=600,
    enqueue=_queue_refresh,
)


def refresh_mining_month(group: TribeGroup, month: date) -> dict:
    """Recompute and cache one month (Celery)."""
    figures = month_figures(group, month, datetime.now(timezone.utc).date())
    MINING_MONTH.store(figures, group_id=group.pk, month=figures["month"])
    return figures
