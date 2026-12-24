"""Telling a pilot that their capital can leave its station again."""

from __future__ import annotations

from urllib.parse import urlencode

from notifications.service import notify_user
from notifications.types.jumps import UNDOCK
from universe.jump.pilot import owned_ships
from universe.jump.starmap import star_map
from universe.jump.warzone import closed_to_us, holders
from universe.models import UndockWatch


def is_stuck(user, ship_type_id, character_id, system_id) -> bool:
    """Whether the pilot has this ship in a station they can't leave."""
    universe = star_map()
    return system_id in closed_to_us(holders(), universe.gates) and any(
        row.in_station
        for row in owned_ships(user, universe)
        if row.ship.type_id == ship_type_id
        and row.character_id == character_id
        and row.system_id == system_id
    )


def tell_watchers() -> int:
    """Message the pilots whose system opened, once each."""
    held = holders()
    watches = list(UndockWatch.objects.select_related("user"))
    if not held or not watches:
        # No reading of the warzone says nothing about it.
        return 0
    universe = star_map()
    closed = closed_to_us(held, universe.gates)
    told = 0
    for watch in watches:
        if watch.system_id in closed:
            continue
        still_there = any(
            row.ship.type_id == watch.ship_type_id
            and row.character_id == watch.character_id
            and row.system_id == watch.system_id
            for row in owned_ships(watch.user, universe)
        )
        if still_there:
            query = {
                "ship": watch.ship_type_id,
                "pilot": watch.character_id,
                "from": watch.system_id,
            }
            notify_user(
                watch.user,
                UNDOCK.key,
                {
                    "ship": watch.ship_name,
                    "system": watch.system_name,
                    "query": urlencode(query),
                },
                idempotency_key=f"undock:{watch.pk}",
            )
            told += 1
        watch.delete()
    return told
