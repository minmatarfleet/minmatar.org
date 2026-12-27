"""What the timerboards (Universe > Timers and a campaign's Timers tab) share:
the order of the rows and whose structure each timer is on.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import NamedTuple

from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.models import EveAlliance, EveCorporation
from intel.models import IntelEntity


class TimerOwner(NamedTuple):
    """Ids for the owner's logo, None when we don't know them, and whether
    the structure is ours to defend."""

    alliance_id: int | None = None
    corporation_id: int | None = None
    ours: bool = False


def timer_owners(timers: Iterable) -> dict[int, TimerOwner]:
    """Timer id -> its owner. A timer holds only the names a pilot typed or
    pasted, so the ids come from the groups the site already knows; a name
    it has never seen has none. Never calls ESI."""
    timers = list(timers)
    alliances = _ids(
        {_name(timer.alliance_name) for timer in timers},
        EveAlliance.objects.values_list("name", "alliance_id"),
        IntelEntity.Kind.ALLIANCE,
    )
    corporations = _ids(
        {_name(timer.corporation_name) for timer in timers},
        EveCorporation.objects.values_list("name", "corporation_id"),
        IntelEntity.Kind.CORPORATION,
    )
    corporation_alliances = dict(
        EveCorporation.objects.filter(
            corporation_id__in=corporations.values(), alliance__isnull=False
        ).values_list("corporation_id", "alliance__alliance_id")
    )
    owners = {}
    for timer in timers:
        corporation_id = corporations.get(_key(timer.corporation_name))
        corporation_alliance = corporation_alliances.get(corporation_id)
        alliance_id = alliances.get(_key(timer.alliance_name))
        if not _name(timer.alliance_name):
            alliance_id = corporation_alliance
        owners[timer.id] = TimerOwner(
            alliance_id=alliance_id,
            corporation_id=corporation_id,
            ours=is_ours(alliance_id) or is_ours(corporation_alliance),
        )
    return owners


def is_ours(alliance_id: int | None) -> bool:
    return alliance_id in FL33T_MEMBER_ALLIANCE_IDS


def board_order(rows: Iterable[dict], now: datetime) -> list[dict]:
    """Sets ``done`` on each row and sorts them: active now, soonest to
    repair first; still to come, soonest first; then done, newest first. A
    timer is active, not done, from when it comes out until the structure
    repairs."""
    active, upcoming, done = [], [], []
    for row in rows:
        row["done"] = row["at"] <= now and row["repair_ends"] <= now
        if row["done"]:
            done.append(row)
        elif row["at"] <= now:
            active.append(row)
        else:
            upcoming.append(row)
    return [
        *sorted(active, key=lambda row: row["repair_ends"]),
        *sorted(upcoming, key=lambda row: row["at"]),
        *sorted(done, key=lambda row: row["at"], reverse=True),
    ]


def _name(name: str | None) -> str:
    return (name or "").strip()


def _key(name: str | None) -> str:
    return _name(name).lower()


def _ids(names: set[str], known, kind: str) -> dict[str, int]:
    """Lowercase name -> id, from our own table first, then the groups the
    affiliation database has met."""
    names = names - {""}
    if not names:
        return {}
    # name__in ignores case in production (MySQL's collation).
    entities = IntelEntity.objects.filter(kind=kind, name__in=names)
    ids = {
        _key(name): eve_id
        for name, eve_id in entities.values_list("name", "eve_id")
    }
    ids.update(
        (_key(name), eve_id) for name, eve_id in known.filter(name__in=names)
    )
    return ids
