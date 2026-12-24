"""Who could light a cyno, and where their ships are.

Only characters whose pilot said they can be asked count. Everyone else sees
how many there are, never who or where from.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from django.db.models import F

from discord.models import DiscordUser
from eveonline.models import EveCharacterAsset, EveCharacterSkill
from eveuniverse.models import EveType
from groups.helpers.feature_access import users_with_affiliation
from notifications.models import NotificationChannel, NotificationPreference
from notifications.types.jumps import CYNO_ASK_KEY
from universe.jump.pilot import placed
from universe.jump.starmap import (
    CAPITAL_INDUSTRIAL,
    JUMP_FREIGHTER,
    Ship,
    StarMap,
)
from universe.models import CynoPilot

CYNOSURAL_FIELD_THEORY = 21603
FORCE_RECON = 833
HEAVY_INTERDICTOR = 894
BLACK_OPS = 898
HAULER = 28
DEEP_SPACE_TRANSPORT = 380
BLOCKADE_RUNNER = 1202
# What fits each cyno generator, by the SDE. Best first: the ship a pilot is
# asked for when they have more than one in a system.
CYNO_GROUPS = (FORCE_RECON, BLACK_OPS, HEAVY_INTERDICTOR)
# Only jump freighters and the Rorqual can jump to an industrial cyno.
INDUSTRIAL_CYNO_GROUPS = (BLOCKADE_RUNNER, DEEP_SPACE_TRANSPORT, HAULER)


PLANNER_FEATURE = "structures.view"


@dataclass(frozen=True)
class CynoShip:
    user_id: int
    character_id: int
    character_name: str
    ship_name: str
    system_id: int


def cyno_groups(ship: Ship | None) -> tuple[int, ...]:
    """The ship groups that can light for this ship; all of them without
    one."""
    if ship is None or ship.group_id in (JUMP_FREIGHTER, CAPITAL_INDUSTRIAL):
        return CYNO_GROUPS + INDUSTRIAL_CYNO_GROUPS
    return CYNO_GROUPS


def cyno_ships(characters, ship: Ship | None, universe: StarMap) -> list:
    """The ships these characters (primary keys) can light a cyno with, best
    first. Without the skill, none."""
    groups = cyno_groups(ship)
    trained = set(
        EveCharacterSkill.objects.filter(
            character_id__in=characters,
            skill_id=CYNOSURAL_FIELD_THEORY,
            skill_level__gte=1,
        ).values_list("character_id", flat=True)
    )
    if not trained:
        return []
    types = dict(
        EveType.objects.filter(eve_group_id__in=groups).values_list(
            "id", "eve_group_id"
        )
    )
    assets = (
        EveCharacterAsset.objects.filter(
            character_id__in=trained, type_id__in=list(types)
        )
        .select_related("character")
        .order_by("type_name", "id")
    )
    rows = [
        (
            groups.index(types[asset.type_id]),
            CynoShip(
                user_id=asset.character.user_id,
                character_id=asset.character.character_id,
                character_name=asset.character.character_name,
                ship_name=asset.type_name,
                system_id=system_id,
            ),
        )
        for asset, system_id in placed(assets, universe)
        if system_id is not None
    ]
    return [row for _, row in sorted(rows, key=lambda pair: pair[0])]


def _reachable(user_ids) -> set[int]:
    """The ones who still use the planner and get the message. Someone who
    left the alliance keeps their switch, but must not hear about a move."""
    linked = DiscordUser.objects.filter(user_id__in=user_ids).values_list(
        "user_id", flat=True
    )
    muted = NotificationPreference.objects.filter(
        user_id__in=user_ids,
        notification_type=CYNO_ASK_KEY,
        channel=NotificationChannel.DISCORD,
        enabled=False,
    ).values_list("user_id", flat=True)
    return users_with_affiliation(PLANNER_FEATURE, set(linked) - set(muted))


def willing(asker, ship: Ship, universe: StarMap) -> dict[int, list]:
    """System -> one ship for each person, other than the asker, who can be
    asked to light there."""
    pilots = (
        CynoPilot.objects.filter(user=F("character__user"))
        .exclude(user=asker)
        .values_list("character_id", flat=True)
    )
    ships = cyno_ships(list(pilots), ship, universe)
    if not ships:
        return {}
    allowed = _reachable({row.user_id for row in ships})
    found = defaultdict(dict)
    for row in ships:
        if row.user_id in allowed:
            found[row.system_id].setdefault(row.user_id, row)
    return {
        system_id: list(rows.values()) for system_id, rows in found.items()
    }
