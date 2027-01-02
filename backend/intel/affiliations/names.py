"""Real names for alliance, corporation and character ids.

Unlike ``feed.helpers.eve_names``, an id ESI can't name is left out rather
than given a placeholder, so a placeholder is never saved as a name.
"""

from __future__ import annotations

from typing import Iterable

from eveonline.client import EsiClient
from intel.models import IntelEntity
from intel.services.local import ENTITY_NAME_TTL, _cached_lookup, _esi_names


def esi_names(ids: Iterable[int]) -> dict[int, str]:
    """The intel name cache (a day), then one bulk ESI call."""
    ids = {int(i) for i in ids if i}
    if not ids:
        return {}
    found = _cached_lookup(ids, "intel:entity:", _esi_names, ENTITY_NAME_TTL)
    return {k: v for k, v in (found or {}).items() if v}


def _esi_groups(ids: list[int]) -> dict[int, str] | None:
    response = EsiClient(None).resolve_universe_names(ids)
    if not response.success():
        return None
    return {
        int(row["id"]): f"{row['category']} {row['name']}"
        for row in response.results() or []
    }


def group_name(kind: str, eve_id: int) -> str:
    """The name of this alliance or corporation, kept for a day.

    Empty when EVE has nothing with that id, or it is something else.
    """
    found = _cached_lookup(
        [eve_id], "intel:group:", _esi_groups, ENTITY_NAME_TTL
    )
    category, _, name = (found or {}).get(eve_id, "").partition(" ")
    return name if category == kind else ""


def know_groups(kind: str, ids: Iterable[int]) -> None:
    """Ask EVE in one call for those we have no name of yet, so that
    ``group_name`` has them all."""
    ids = set(ids)
    unknown = ids - set(
        IntelEntity.objects.filter(kind=kind, eve_id__in=ids)
        .exclude(name="")
        .values_list("eve_id", flat=True)
    )
    if len(unknown) > 1:
        _cached_lookup(
            sorted(unknown), "intel:group:", _esi_groups, ENTITY_NAME_TTL
        )


def names_for(ids: Iterable[int]) -> dict[int, str]:
    """The names we keep first, then ``esi_names``."""
    ids = {int(i) for i in ids if i}
    names = dict(
        IntelEntity.objects.filter(eve_id__in=ids)
        .exclude(name="")
        .exclude(kind=IntelEntity.Kind.COALITION)
        .values_list("eve_id", "name")
    )
    names.update(esi_names(ids - names.keys()))
    return names
