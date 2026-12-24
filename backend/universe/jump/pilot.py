"""What the planner knows about the pilot: capitals, skills and fatigue."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from app.cache import cache_get, cache_set
from eveonline.client import (
    CHAR_ESI_SUSPENDED,
    NO_VALID_ACCESS_TOKEN,
    NO_VALID_ESI_TOKEN,
    EsiClient,
)
from eveonline.esi_budget import pause_remaining
from eveonline.models import (
    EveCharacterAsset,
    EveCharacterSkill,
    EveLocation,
)
from structures.models import EveStructure
from universe.jump.starmap import JUMP_FREIGHTER, Ship, StarMap

JUMP_DRIVE_CALIBRATION = 21611
JUMP_FUEL_CONSERVATION = 21610
JUMP_FREIGHTERS = 29029
SKILLS = (JUMP_DRIVE_CALIBRATION, JUMP_FUEL_CONSERVATION, JUMP_FREIGHTERS)
MAX_LEVEL = 5
NPC_STATIONS = range(60_000_000, 70_000_000)

# As long as ESI keeps its own answer.
FATIGUE_TTL_SECONDS = 300
CANT_READ = (
    NO_VALID_ESI_TOKEN,
    NO_VALID_ACCESS_TOKEN,
    CHAR_ESI_SUSPENDED,
)


@dataclass(frozen=True)
class OwnedShip:
    ship: Ship
    character_id: int
    character_name: str
    # None when the asset sits somewhere we can't place.
    system_id: int | None
    # Docked in an NPC station, which an enemy that holds the system closes.
    # Players' structures stay open to whoever they let in.
    in_station: bool = False


@dataclass(frozen=True)
class JumpSkills:
    calibration: int = MAX_LEVEL
    conservation: int = MAX_LEVEL
    freighters: int = MAX_LEVEL
    # Nobody's skills: a ship the pilot doesn't own, or skills never read.
    assumed: bool = True

    def reach(self, ship: Ship) -> float:
        return ship.base_range * (1 + 0.2 * self.calibration)

    def fuel_per_ly(self, ship: Ship) -> float:
        fuel = ship.fuel_per_ly * (1 - 0.1 * self.conservation)
        if ship.group_id == JUMP_FREIGHTER:
            fuel *= 1 - 0.1 * self.freighters
        return fuel


def _system_of(asset, universe, locations, structures) -> int | None:
    location_id = asset.location_id
    if location_id in universe.systems:
        return location_id
    system_id = (
        universe.station_systems.get(location_id)
        or locations.get(location_id)
        or structures.get(location_id)
    )
    if system_id in universe.systems:
        return system_id
    # "Amamake - 5 times nearly AT winners": players' structures start with
    # their system.
    return universe.names.get(asset.location_name.split(" - ")[0].lower())


def placed(assets, universe: StarMap) -> list[tuple]:
    """(asset, system id or None) for each asset."""
    assets = list(assets)
    ids = {asset.location_id for asset in assets}
    locations = dict(
        EveLocation.objects.filter(location_id__in=ids).values_list(
            "location_id", "solar_system_id"
        )
    )
    structures = dict(
        EveStructure.objects.filter(id__in=ids).values_list("id", "system_id")
    )
    return [
        (asset, _system_of(asset, universe, locations, structures))
        for asset in assets
    ]


def owned_ships(user, universe: StarMap) -> list[OwnedShip]:
    """The user's capitals, one row for the same ship, pilot and system."""
    assets = (
        EveCharacterAsset.objects.filter(
            character__user=user, type_id__in=list(universe.ships)
        )
        .select_related("character")
        .order_by("character__character_name", "type_name", "id")
    )
    rows = {}
    for asset, system_id in placed(assets, universe):
        owned = OwnedShip(
            ship=universe.ships[asset.type_id],
            character_id=asset.character.character_id,
            character_name=asset.character.character_name,
            system_id=system_id,
            in_station=asset.location_id in NPC_STATIONS,
        )
        key = (
            owned.character_id,
            asset.type_id,
            owned.system_id,
            owned.in_station,
        )
        rows.setdefault(key, owned)
    return list(rows.values())


def jump_skills(character) -> JumpSkills:
    """The pilot's levels. Level V for everything when the pilot or their
    skills aren't known."""
    if character is None:
        return JumpSkills()
    skills = EveCharacterSkill.objects.filter(character=character)
    if not skills.exists():
        return JumpSkills()
    levels = dict(
        skills.filter(skill_id__in=SKILLS).values_list(
            "skill_id", "skill_level"
        )
    )
    return JumpSkills(
        calibration=levels.get(JUMP_DRIVE_CALIBRATION, 0),
        conservation=levels.get(JUMP_FUEL_CONSERVATION, 0),
        freighters=levels.get(JUMP_FREIGHTERS, 0),
        assumed=False,
    )


def fatigue_ends(character) -> tuple[bool, datetime | None]:
    """(we could read it, when the fatigue is gone), from ESI, cached for five
    minutes. A pilot without the Desktop scopes, or an ESI failure, can't be
    read and types it in."""
    key = f"universe:jump:fatigue:v1:{character.character_id}"
    cached = cache_get(key)
    if cached is None:
        if pause_remaining():
            return False, None
        response = EsiClient(character).get_character_fatigue()
        if response.response_code in CANT_READ:
            cached = {"known": False}
        elif response.success() and isinstance(response.data, dict):
            cached = {
                "known": True,
                "ends": response.data.get("jump_fatigue_expire_date"),
            }
        else:
            return False, None
        cache_set(key, cached, FATIGUE_TTL_SECONDS)
    ends = cached.get("ends")
    if isinstance(ends, str):
        ends = parse_datetime(ends)
    return cached["known"], ends


def fatigue_now(character) -> int | None:
    """Minutes of fatigue left, or None when we can't read it."""
    known, ends = fatigue_ends(character)
    if not known:
        return None
    if ends is None:
        return 0
    left = (ends - timezone.now()).total_seconds() / 60
    return max(0, round(left))
