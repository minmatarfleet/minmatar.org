"""Every structure we know a group owns.

Two sources: what was saved on Affiliations (``IntelRecord``) and what
pilots reported to the structure list (``EveStructure``), whose owner is a
typed name. Both are filtered for the viewer before anything is counted.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from django.db.models import Q
from django.utils import timezone

from groups.helpers.feature_access import can_use_feature
from intel.models import IntelEntity, IntelRecord
from intel.standings.access import Viewer, visible_records
from structures.models import EveStructure, EveStructureTimer
from structures.reported import REPORTABLE_TYPES
from universe.access import visible_structures

# What can be saved here: the reportable hulls, and what the structure list
# doesn't take.
CUSTOMS_OFFICE = 2233
SKYHOOK = 81080
MERCENARY_DEN = 85230
STRUCTURE_TYPES = {
    **REPORTABLE_TYPES,
    CUSTOMS_OFFICE: "Customs Office",
    SKYHOOK: "Orbital Skyhook",
    MERCENARY_DEN: "Mercenary Den",
}


def _name(value: str) -> str:
    return " ".join((value or "").split()).lower()


def _reported(user):
    return visible_structures(
        user, EveStructure.objects.filter(source=EveStructure.SOURCE_REPORTED)
    )


def _last_seen(structure: EveStructure):
    seen = [
        structure.reported_at,
        structure.last_confirmed_at,
        structure.condition_at,
    ]
    return max((at for at in seen if at), default=None)


def _timers(user, structures: list[EveStructure]) -> dict[int, dict]:
    """The next timer of each structure, for pilots who can see timers."""
    if not structures or not can_use_feature(user, "structures.timers.view"):
        return {}
    by_name = {(s.system_name, _name(s.name)): s.id for s in structures}
    ids = {s.id for s in structures}
    rows = EveStructureTimer.objects.filter(
        Q(structure_id__in=ids)
        | Q(system_name__in={s.system_name for s in structures}),
        timer__gte=timezone.now(),
    ).order_by("timer")
    found: dict[int, dict] = {}
    for timer in rows:
        structure_id = timer.structure_id or by_name.get(
            (timer.system_name, _name(timer.name))
        )
        if structure_id in ids:
            found.setdefault(
                structure_id, {"state": timer.state, "at": timer.timer}
            )
    return found


def _covered(record: IntelRecord, reported: list[EveStructure]) -> bool:
    """A saved row with no place of its own, that was also reported."""
    return not record.place and any(
        s.type_id == record.type_id and s.system_id == record.solar_system_id
        for s in reported
    )


def _owners(entities: list[IntelEntity]) -> Q:
    """Reported structures of any of them, by their typed owner."""
    owner = Q(pk__in=[])
    for entity in entities:
        if not entity.name:
            continue
        if entity.kind == IntelEntity.Kind.ALLIANCE:
            owner |= Q(owner_alliance_name__iexact=entity.name)
        elif entity.kind == IntelEntity.Kind.CORPORATION:
            # One we track is linked, and its typed name left out.
            owner |= Q(owner_corporation_name__iexact=entity.name) | Q(
                corporation__corporation_id=entity.eve_id
            )
    return owner


def _owned_by(entity: IntelEntity, reported: list[EveStructure]):
    """A coalition has alliances only: one other group is all there is."""
    if entity.kind != IntelEntity.Kind.ALLIANCE:
        return reported
    name = _name(entity.name)
    return [s for s in reported if _name(s.owner_alliance_name) == name]


def structures_of(
    user, viewer: Viewer, entities: list[IntelEntity]
) -> list[dict]:
    """Those of one group, or of a coalition and its alliances."""
    reported = list(_reported(user).filter(_owners(entities)))
    timers = _timers(user, reported)
    rows = [
        {
            "record_id": None,
            "type_id": s.type_id,
            "type_name": s.type_name,
            "system_name": s.system_name,
            "place": s.name,
            "state": (
                timers[s.id]["state"] if s.id in timers else s.condition or ""
            ),
            "timer": timers[s.id]["at"] if s.id in timers else None,
            "last_seen": _last_seen(s),
            "audience": IntelRecord.Audience.ALLIANCE,
            "owner": s.owner_alliance_name or s.owner_corporation_name,
        }
        for s in reported
    ]
    saved = (
        visible_records(viewer)
        .filter(
            entity__in=[e for e in entities if e.pk],
            kind=IntelRecord.Kind.STRUCTURE,
        )
        .select_related("entity")
    )
    rows += [
        {
            "record_id": record.id,
            "type_id": record.type_id,
            "type_name": STRUCTURE_TYPES.get(record.type_id, "Structure"),
            "system_name": record.system_name,
            "place": record.place,
            "state": "",
            "timer": None,
            "last_seen": record.updated_at,
            "audience": record.audience,
            "owner": record.entity.name,
        }
        for record in saved
        if not _covered(record, _owned_by(record.entity, reported))
    ]
    rows.sort(
        key=lambda r: r["last_seen"].timestamp() if r["last_seen"] else 0,
        reverse=True,
    )
    return rows


def structure_counts(
    user, records: list[IntelRecord], entities: list[IntelEntity]
) -> dict[int, int]:
    """entity pk -> how many structures the viewer would find on its page."""
    by_owner: dict[tuple[str, str], list[EveStructure]] = defaultdict(list)
    tracked: dict[int, list[EveStructure]] = defaultdict(list)
    for s in (
        _reported(user)
        .select_related("corporation")
        .only(
            "type_id",
            "system_id",
            "owner_alliance_name",
            "owner_corporation_name",
            "corporation__corporation_id",
        )
    ):
        by_owner[("alliance", _name(s.owner_alliance_name))].append(s)
        if s.corporation:
            tracked[s.corporation.corporation_id].append(s)
        else:
            by_owner[("corporation", _name(s.owner_corporation_name))].append(
                s
            )
    counts: Counter = Counter()
    owned = {}
    for entity in entities:
        name = _name(entity.name)
        # A list of its own: by_owner is shared between entities.
        owned[entity.pk] = (
            list(by_owner.get((entity.kind, name), [])) if name else []
        )
        if entity.kind == IntelEntity.Kind.CORPORATION:
            owned[entity.pk] += tracked.get(entity.eve_id, [])
        counts[entity.pk] = len(owned[entity.pk])
    for record in records:
        if record.kind != IntelRecord.Kind.STRUCTURE:
            continue
        if not _covered(record, owned.get(record.entity_id, [])):
            counts[record.entity_id] += 1
    return dict(counts)
