"""Solar system names, as pilots type them."""

from __future__ import annotations

from eveuniverse.models import EveSolarSystem

from intel.services.fixtures import load_map, system_ids_by_name


def resolve_system(name: str) -> tuple[int, str] | None:
    """``(system id, proper name)`` for a system name, or None."""
    name = " ".join((name or "").split())
    if not name:
        return None
    system_id = system_ids_by_name().get(name.lower())
    if system_id:
        return system_id, load_map()["systems"][str(system_id)]
    row = (
        EveSolarSystem.objects.filter(name__iexact=name)
        .values_list("id", "name")
        .first()
    )
    return (int(row[0]), row[1]) if row else None
