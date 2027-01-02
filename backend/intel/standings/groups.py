"""Finding a group: by id, by name, and in the kill history queue."""

from __future__ import annotations

from django.utils import timezone

from eveonline.client import EsiClient
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from intel.affiliations.constants import MANUAL_PRIORITY
from intel.affiliations.names import group_name
from intel.models import IntelEntity

GROUP_KINDS = (
    IntelEntity.Kind.ALLIANCE.value,
    IntelEntity.Kind.CORPORATION.value,
)
# What can have a page: those, and the coalitions we made.
PAGE_KINDS = (*GROUP_KINDS, IntelEntity.Kind.COALITION.value)
ESI_KEYS = {"alliances": "alliance", "corporations": "corporation"}


class EsiUnavailable(Exception):
    """ESI didn't answer a name lookup."""


def is_us(kind: str, eve_id: int) -> bool:
    return kind == "alliance" and eve_id == MINMATAR_FLEET_ALLIANCE_ID


def groups_named(name: str) -> list[dict]:
    """Alliances and corporations with exactly this name, from ESI."""
    response = EsiClient(None).resolve_universe_ids([name])
    if not response.success():
        raise EsiUnavailable()
    found = response.results() or {}
    return [
        {"kind": kind, "id": int(row["id"]), "name": row["name"]}
        for key, kind in ESI_KEYS.items()
        for row in found.get(key) or []
    ]


def alliance_named(name: str, *, save: bool = True) -> IntelEntity | None:
    """The alliance with this name, one we know or one ESI does. With
    ``save`` off, one we have no row for doesn't get one."""
    known = IntelEntity.objects.filter(kind="alliance", name__iexact=name)
    if entity := known.first():
        return entity
    for row in groups_named(name):
        if row["kind"] == "alliance":
            return entity_for("alliance", row["id"], save=save)
    return None


def entity_for(
    kind: str, eve_id: int, *, save: bool = True
) -> IntelEntity | None:
    """The group's row, or None when EVE has no such group.

    A group we have no row for gets one, unless ``save`` is off: a pilot
    who only looks doesn't fill the table. A coalition is ours alone.
    """
    if kind == IntelEntity.Kind.COALITION:
        return IntelEntity.objects.filter(kind=kind, eve_id=eve_id).first()
    if kind not in GROUP_KINDS or is_us(kind, eve_id):
        return None
    entity = IntelEntity.objects.filter(kind=kind, eve_id=eve_id).first()
    if entity is not None and entity.name:
        return entity
    name = group_name(kind, eve_id)
    if not name:
        return entity
    if entity is None:
        entity = IntelEntity(kind=kind, eve_id=eve_id, name=name)
        if save:
            entity, _ = IntelEntity.objects.get_or_create(
                kind=kind, eve_id=eve_id, defaults={"name": name}
            )
    elif save:
        entity.name = name
        entity.save(update_fields=["name", "updated_at"])
    return entity


def is_waiting(entity: IntelEntity) -> bool:
    """Is its kill history waiting to be read, or being read now?"""
    return entity.status in (
        IntelEntity.Status.QUEUED,
        IntelEntity.Status.INVESTIGATING,
    )


def read_history(entity: IntelEntity, *, again: bool = False) -> bool:
    """Put the group first in the kill history queue.

    Without ``again`` only a group nobody has read yet is queued. True when
    it is waiting or being read now.
    """
    if entity.status == IntelEntity.Status.INVESTIGATING:
        return True
    if (
        not again
        and entity.investigated_at is not None
        and not is_waiting(entity)
    ):
        return False
    if entity.status == IntelEntity.Status.QUEUED and (
        entity.priority >= MANUAL_PRIORITY
    ):
        return True
    entity.status = IntelEntity.Status.QUEUED
    entity.queued_at = timezone.now()
    entity.priority = max(entity.priority, MANUAL_PRIORITY)
    entity.save(
        update_fields=["status", "queued_at", "priority", "updated_at"]
    )
    return True


def saved_group(kind: str, eve_id: int) -> IntelEntity | None:
    """A group whose kills were read; nothing is looked up or saved."""
    return IntelEntity.objects.filter(
        kind=kind, eve_id=eve_id, group_read__isnull=False
    ).first()
