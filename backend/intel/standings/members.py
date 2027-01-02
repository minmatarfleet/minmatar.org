"""Which coalition an alliance is in, and what that means for its standing.

A coalition is an ``IntelEntity`` of its own kind. Its standing and its
agreements count for every alliance in it, so ask ``standing_of`` and
``access.about`` rather than an alliance's own rows: an alliance that joined
keeps its old ``IntelStanding`` until it leaves, and nobody reads it.
Making and changing one is in ``intel.standings.coalitions``.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from intel.models import IntelCoalitionMember, IntelEntity, IntelStanding

COALITION = IntelEntity.Kind.COALITION


def is_coalition(entity: IntelEntity) -> bool:
    return entity.kind == COALITION


def coalition_of(entity: IntelEntity) -> IntelEntity | None:
    """The coalition this alliance is in."""
    if not entity.pk or entity.kind != IntelEntity.Kind.ALLIANCE:
        return None
    member = (
        IntelCoalitionMember.objects.filter(entity=entity)
        .select_related("coalition")
        .first()
    )
    return member.coalition if member else None


def alliances_in(coalition: IntelEntity) -> list[IntelEntity]:
    """Its alliances in order; the first one's logo is its logo."""
    return [
        member.entity
        for member in IntelCoalitionMember.objects.filter(
            coalition=coalition
        ).select_related("entity")
    ]


def every_coalition() -> dict[int, list[IntelEntity]]:
    """coalition pk -> its alliances in order."""
    found: dict[int, list[IntelEntity]] = defaultdict(list)
    for member in IntelCoalitionMember.objects.select_related("entity"):
        found[member.coalition_id].append(member.entity)
    return dict(found)


def standing_of(entity: IntelEntity) -> IntelStanding | None:
    """Where we stand with a group: its coalition's standing always counts."""
    if not entity.pk:
        return None
    return IntelStanding.objects.filter(
        entity=coalition_of(entity) or entity
    ).first()


def logos_of(entities: Iterable[IntelEntity]) -> dict[int, int]:
    """coalition pk -> the alliance whose logo it has."""
    coalitions = {e.pk for e in entities if is_coalition(e)}
    return (
        dict(
            IntelCoalitionMember.objects.filter(
                coalition_id__in=coalitions, position=0
            ).values_list("coalition_id", "entity__eve_id")
        )
        if coalitions
        else {}
    )


def group_refs(
    entities: list[IntelEntity], logos: dict[int, int] | None = None
) -> list[dict]:
    """Groups as the site shows them. Ask ``logos_of`` once for a list of
    these."""
    if logos is None:
        logos = logos_of(entities)
    return [
        {
            "kind": e.kind,
            "id": e.eve_id,
            "name": e.name,
            "logo_id": logos.get(e.pk),
        }
        for e in entities
    ]


def joined_problem(entity: IntelEntity) -> str:
    """Why its standing and agreements can't be set here; empty when they
    can."""
    coalition = coalition_of(entity)
    if coalition is None:
        return ""
    return (
        f"{entity.name} is in {coalition.name}, and what we agreed with "
        f"{coalition.name} counts. Change it there."
    )
