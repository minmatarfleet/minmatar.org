"""Who holds the Amarr and Minmatar warzone, and where we can't dock."""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from eveonline.constants import AMARR_FACTION_ID, MINMATAR_FACTION_ID
from feed.models import FeedSystemContestedSnapshot

# Readings are hourly. A few missed ones still say who holds a system.
READ_BACK = timedelta(hours=6)


def holders() -> dict[int, int]:
    """Warzone system -> faction holding it, from the newest reading."""
    rows = (
        FeedSystemContestedSnapshot.objects.filter(
            captured_at__gte=timezone.now() - READ_BACK
        )
        .order_by("captured_at")
        .values_list("solar_system_id", "occupier_faction_id")
    )
    return {
        int(system_id): int(faction_id)
        for system_id, faction_id in rows
        if faction_id in (AMARR_FACTION_ID, MINMATAR_FACTION_ID)
    }


def frontlines(held: dict[int, int], gates: dict[int, set[int]]) -> set[int]:
    """Systems with a stargate to one the other side holds. ESI doesn't say
    which ones are frontline, so this works it out the way EVE does."""
    return {
        system_id
        for system_id, faction_id in held.items()
        if any(
            held.get(other, faction_id) != faction_id
            for other in gates.get(system_id, ())
        )
    }


def closed_to_us(held: dict[int, int], gates: dict[int, set[int]]) -> set[int]:
    """Amarr-held and not frontline: no docking, tethering or undocking."""
    front = frontlines(held, gates)
    return {
        system_id
        for system_id, faction_id in held.items()
        if faction_id == AMARR_FACTION_ID and system_id not in front
    }
