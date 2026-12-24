"""Capitals and cyno ships that died lately, from the killmail feed.

The feed only watches some systems, so nothing here means "nothing seen",
not "nothing lost".
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Iterable

from django.db.models import Count
from django.utils import timezone
from eveuniverse.models import EveType

from app.cache import cache_get, cache_set
from eveonline.models import EveAlliance, EveCorporation
from feed.helpers.eve_names import resolve_entity_names
from feed.models import FeedKillmail
from universe.jump.starmap import CAPITAL_GROUPS

DAYS = 30
FORCE_RECON = 833
BLACK_OPS = 898
CYNO_GROUPS = (FORCE_RECON, BLACK_OPS)
BUCKET_HOURS = 4
TOP_KILLERS = 2
NAME_TTL = 7 * 24 * 3600


@dataclass
class Killer:
    entity_id: int
    kind: str
    capitals: int = 0
    force_recons: int = 0
    black_ops: int = 0
    name: str = ""

    @property
    def total(self) -> int:
        return self.capitals + self.force_recons + self.black_ops


@dataclass
class SystemLosses:
    capitals: int = 0
    # Cyno ships lost, by four hours of EVE time from midnight.
    cyno_hours: list[int] = field(
        default_factory=lambda: [0] * (24 // BUCKET_HOURS)
    )
    killers: list[Killer] = field(default_factory=list)
    killer_count: int = 0


def _type_groups(groups: Iterable[int]) -> dict[int, int]:
    return dict(
        EveType.objects.filter(eve_group_id__in=groups).values_list(
            "id", "eve_group_id"
        )
    )


def _recent():
    return FeedKillmail.objects.filter(
        killmail_time__gte=timezone.now() - timedelta(days=DAYS)
    )


def capitals_lost() -> dict[int, int]:
    """System -> capitals lost there in 30 days, for every watched system."""
    rows = (
        _recent()
        .filter(victim_ship_type_id__in=list(_type_groups(CAPITAL_GROUPS)))
        .order_by()
        .values("solar_system_id")
        .annotate(lost=Count("id"))
    )
    return {row["solar_system_id"]: row["lost"] for row in rows}


def _killer(attackers) -> tuple[str, int] | None:
    """The group with the most pilots on a kill: alliance, or corporation
    for pilots without one."""
    groups = Counter()
    for row in attackers or ():
        if not row.get("character_id"):
            continue
        if row.get("alliance_id"):
            groups[("alliance", int(row["alliance_id"]))] += 1
        elif row.get("corporation_id"):
            groups[("corporation", int(row["corporation_id"]))] += 1
    return groups.most_common(1)[0][0] if groups else None


def losses_in(system_ids: Iterable[int]) -> dict[int, SystemLosses]:
    """What died in these systems, when, and to whom."""
    groups = _type_groups((*CAPITAL_GROUPS, *CYNO_GROUPS))
    out = defaultdict(SystemLosses)
    killers = defaultdict(dict)
    rows = (
        _recent()
        .filter(
            solar_system_id__in=set(system_ids),
            victim_ship_type_id__in=list(groups),
        )
        .values_list(
            "solar_system_id",
            "victim_ship_type_id",
            "killmail_time",
            "attacker_summary",
        )
    )
    for system_id, type_id, killed_at, attackers in rows:
        losses = out[system_id]
        group_id = groups[type_id]
        if group_id in CYNO_GROUPS:
            losses.cyno_hours[killed_at.hour // BUCKET_HOURS] += 1
        else:
            losses.capitals += 1
        key = _killer(attackers)
        if key is None:
            continue
        killer = killers[system_id].setdefault(
            key, Killer(entity_id=key[1], kind=key[0])
        )
        if group_id == FORCE_RECON:
            killer.force_recons += 1
        elif group_id == BLACK_OPS:
            killer.black_ops += 1
        else:
            killer.capitals += 1
    for system_id, found in killers.items():
        ranked = sorted(
            found.values(),
            key=lambda row: (-row.capitals, -row.total, row.entity_id),
        )
        out[system_id].killer_count = len(ranked)
        out[system_id].killers = ranked[:TOP_KILLERS]
    _name([k for losses in out.values() for k in losses.killers])
    return out


def _name(killers: list[Killer]) -> None:
    ids = {killer.entity_id for killer in killers}
    names = dict(
        EveAlliance.objects.filter(alliance_id__in=ids).values_list(
            "alliance_id", "name"
        )
    )
    names.update(
        EveCorporation.objects.filter(corporation_id__in=ids).values_list(
            "corporation_id", "name"
        )
    )
    missing = set()
    for entity_id in ids - names.keys():
        name = cache_get(_name_key(entity_id))
        if name:
            names[entity_id] = name
        else:
            missing.add(entity_id)
    # One public ESI call for all of them, then a week from the cache. An
    # unanswered one comes back as "Entity 123" and is asked again.
    for entity_id, name in resolve_entity_names(missing).items():
        names[entity_id] = name
        if name != f"Entity {entity_id}":
            cache_set(_name_key(entity_id), name, NAME_TTL)
    for killer in killers:
        killer.name = names.get(killer.entity_id) or ""


def _name_key(entity_id: int) -> str:
    return f"universe:jump:entity-name:v1:{entity_id}"
