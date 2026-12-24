"""Fleets flown in each role, and fleets led.

Both count the same fleets: ``fleets.helpers.metrics.led_fleets``, the
site's one rule for "fleets led". A pilot counts once for each role in a
fleet, however many characters they brought.
"""

from __future__ import annotations

from collections import defaultdict

from django.utils import timezone

from achievements.constants import (
    NON_COMBAT_GROUP_IDS,
    ROLE_BY_SHIP,
    ROLE_DAMAGE,
    SHIP_CATEGORY_ID,
)
from eveonline.helpers.characters.identity import owner_user_ids
from eveuniverse.models import EveType
from fleets.helpers.metrics import led_fleets
from fleets.models import (
    EveFleetInstanceMember,
    EveFleetInstanceMemberShipSnapshot,
)

CHUNK = 5000


def role_by_ship() -> dict[int, str]:
    """Every combat ship's role: its guide's, else Damage."""
    roles = dict.fromkeys(
        EveType.objects.filter(eve_group__eve_category_id=SHIP_CATEGORY_ID)
        .exclude(eve_group_id__in=NON_COMBAT_GROUP_IDS)
        .values_list("id", flat=True),
        ROLE_DAMAGE,
    )
    return {**roles, **ROLE_BY_SHIP}


def _earlier_ships(member_ids: list[int], roles: dict[int, str]) -> dict:
    """Member id -> the last role ship they were seen in, for pilots whose
    fleet ended in a capsule or a shuttle."""
    found = {}
    for offset in range(0, len(member_ids), CHUNK):
        for member_id, ship_id in (
            EveFleetInstanceMemberShipSnapshot.objects.filter(
                member_id__in=member_ids[offset : offset + CHUNK]
            )
            .order_by("created_at", "id")
            .values_list("member_id", "ship_type_id")
        ):
            if ship_id in roles:
                found[member_id] = ship_id
    return found


def role_fleets(fleets) -> dict[int, dict[str, set[int]]]:
    """``{user_id: {role: {fleet_id, ...}}}`` for these fleets."""
    roles = role_by_ship()
    members = list(
        EveFleetInstanceMember.objects.filter(
            eve_fleet_instance__eve_fleet__in=fleets
        ).values_list(
            "id",
            "character_id",
            "ship_type_id",
            "eve_fleet_instance__eve_fleet_id",
        )
    )
    earlier = _earlier_ships(
        [row[0] for row in members if row[2] not in roles], roles
    )
    owners = owner_user_ids({row[1] for row in members})
    flown: dict[int, dict[str, set[int]]] = defaultdict(
        lambda: defaultdict(set)
    )
    for member_id, character_id, ship_id, fleet_id in members:
        role = roles.get(ship_id) or roles.get(earlier.get(member_id))
        if role and character_id in owners:
            flown[owners[character_id]][role].add(fleet_id)
    return flown


def fleets_so_far():
    return led_fleets(end=timezone.now())
