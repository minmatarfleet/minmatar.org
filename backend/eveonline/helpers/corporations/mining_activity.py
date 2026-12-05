"""Per-person mining activity for a corporation's Members tab (#3266).

From the personal mining ledger the site already syncs
(``EveCharacterMiningEntry``, kept beyond ESI's 30 days) and fleets that
track mining. Alts fold into one person, like ``about.member_facts``; every
character carries its person's values. Amounts are m³: units × the raw
ore's volume, a ``Compressed X`` counting as units × ``X``'s volume.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timedelta

from django.db.models import Max
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.character_sync import SCOPE_MINING
from eveonline.helpers.corporations.about import (
    WEEKS,
    iso_or_none,
    person_owners,
)
from eveonline.helpers.corporations.kills import ACTIVITY_DAYS
from eveonline.models import EveCharacter, EveCharacterMiningEntry
from fleets.helpers.private_visibility import private_hidden_q
from fleets.models import EveFleetInstanceMember
from industry.helpers.compressed_ore import base_ore_name

logger = logging.getLogger(__name__)

_FLEET = "eve_fleet_instance__eve_fleet__"


def ore_types(type_ids: set[int]) -> dict[int, EveType]:
    """The types, plus the base type of every ``Compressed *`` one (by name)."""
    types = {t.id: t for t in EveType.objects.filter(id__in=type_ids)}
    base_names = {
        base_ore_name(t.name)
        for t in types.values()
        if t.name.startswith("Compressed ")
    }
    for base in EveType.objects.filter(name__in=base_names):
        types[base.id] = base
    return types


def ore_m3(
    type_id: int, quantity: int, types: dict[int, EveType]
) -> float | None:
    """Raw-equivalent m³, or None when the volume (or a compressed type's
    base) is unknown."""
    eve_type = types.get(type_id)
    if eve_type is None:
        return None
    if eve_type.name.startswith("Compressed "):
        base_name = base_ore_name(eve_type.name)
        eve_type = next(
            (t for t in types.values() if t.name == base_name), None
        )
        if eve_type is None:
            logger.debug("No base ore type for %s", base_name)
            return None
    if not eve_type.volume:
        return None
    return quantity * float(eve_type.volume)


def _scoped_owners(characters, owners) -> set[int]:
    scoped = set(
        EveCharacter.objects.filter(
            character_id__in=[c.character_id for c in characters],
            token__scopes__name=SCOPE_MINING[0],
            esi_deleted=False,
            esi_suspended=False,
        ).values_list("character_id", flat=True)
    )
    return {owners[cid] for cid in scoped}


def mining_facts(
    characters: list[EveCharacter], now: datetime | None = None
) -> dict[int, dict]:
    """character_id -> its person's mining facts over the last 90 days and
    13 weeks (oldest first, like ``weekly_fleets``)."""
    now = now or timezone.now()
    today = now.date()
    ids = [c.character_id for c in characters]
    owners = person_owners(characters)
    by_pk = {c.pk: c.character_id for c in characters}
    week_start = today - timedelta(weeks=WEEKS)
    cutoff = today - timedelta(days=ACTIVITY_DAYS)
    entries = list(
        EveCharacterMiningEntry.objects.filter(
            character_id__in=by_pk.keys(),
            date__gte=min(week_start, cutoff),
        ).values_list("character_id", "eve_type_id", "date", "quantity")
    )
    types = ore_types({type_id for _, type_id, _, _ in entries})
    total: dict[int, float] = defaultdict(float)
    weeks: dict[int, list[float]] = defaultdict(lambda: [0.0] * WEEKS)
    days: dict[int, set] = defaultdict(set)
    for pk, type_id, day, quantity in entries:
        owner = owners[by_pk[pk]]
        m3 = ore_m3(type_id, quantity, types) or 0.0
        if day >= cutoff:
            total[owner] += m3
            days[owner].add(day)
        if day >= week_start:
            age = (today - day).days // 7
            weeks[owner][max(0, WEEKS - 1 - age)] += m3
    last_mined = defaultdict(lambda: None)
    for pk, day in (
        EveCharacterMiningEntry.objects.filter(character_id__in=by_pk.keys())
        .values("character_id")
        .annotate(last=Max("date"))
        .values_list("character_id", "last")
    ):
        owner = owners[by_pk[pk]]
        if last_mined[owner] is None or day > last_mined[owner]:
            last_mined[owner] = day

    fleets: dict[int, set] = defaultdict(set)
    last_fleet: dict[int, datetime] = {}
    rows = (
        EveFleetInstanceMember.objects.filter(
            character_id__in=ids,
            eve_fleet_instance__eve_fleet__track_mining=True,
        )
        .exclude(private_hidden_q(_FLEET))
        .values_list("character_id", "join_time", "eve_fleet_instance_id")
    )
    cutoff_at = now - timedelta(days=ACTIVITY_DAYS)
    for character_id, join_time, instance_id in rows:
        if join_time is None:
            continue
        owner = owners[character_id]
        if join_time >= cutoff_at:
            fleets[owner].add(instance_id)
        if owner not in last_fleet or join_time > last_fleet[owner]:
            last_fleet[owner] = join_time

    scoped = _scoped_owners(characters, owners)
    facts = {}
    for character_id in ids:
        owner = owners[character_id]
        facts[character_id] = {
            "last_mined_at": iso_or_none(last_mined[owner]),
            "mined_m3_90d": round(total.get(owner, 0.0), 1),
            "weekly_mined_m3": (
                [round(v, 1) for v in weeks[owner]]
                if owner in weeks
                else [0.0] * WEEKS
            ),
            "mining_days_90d": len(days.get(owner, ())),
            "mining_fleets_90d": len(fleets.get(owner, ())),
            "last_mining_fleet_at": iso_or_none(last_fleet.get(owner)),
            "mining_scope": owner in scoped,
        }
    return facts
