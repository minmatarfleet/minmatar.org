"""Where a capital can dock in a system."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from freight.models import FreightBlockedStationType
from structures.dock_access import character_can_dock
from structures.locations import visible_locations
from structures.models import EveStructure
from universe.access import visible_structures
from universe.jump.starmap import (
    CAPITAL_INDUSTRIAL,
    JUMP_FREIGHTER,
    Ship,
    StarMap,
)

KEEPSTAR = 35834
FORTIZAR = 35833
SOTIYO = 35827
TATARA = 35836
CAPITAL_STRUCTURES = frozenset({KEEPSTAR, FORTIZAR, SOTIYO})

DOCKS = "docks"
KICKS_OUT = "kicks_out"
HELD = "held"
NOWHERE = "nowhere"


@dataclass(frozen=True)
class Place:
    name: str
    place: str
    lets_in: bool
    is_structure: bool = False


@dataclass
class Dock:
    status: str
    places: list[Place] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status == DOCKS

    @property
    def name(self) -> str:
        return self.places[0].name if self.ok else ""


def structure_lets_in(type_id: int | None, ship: Ship) -> bool:
    """By size alone. A structure of a type nobody noted is only offered to
    jump freighters, which fit in all of them."""
    if ship.is_supercapital:
        return type_id == KEEPSTAR
    if ship.group_id == JUMP_FREIGHTER:
        return True
    if ship.group_id == CAPITAL_INDUSTRIAL and type_id == TATARA:
        return True
    return type_id in CAPITAL_STRUCTURES


def _structure_places(user, character, ship: Ship) -> dict[int, dict]:
    """System -> {structure id: name}: ours, and the ones the structure
    browser lists. Structures pilots only reported are left out: most of
    them belong to someone who would not let us in."""
    found = defaultdict(dict)
    types = {}
    ours = visible_structures(
        user, EveStructure.objects.filter(corporation__isnull=False)
    )
    for row in ours:
        types[row.id] = row.type_id
        if structure_lets_in(row.type_id, ship):
            found[row.system_id][row.id] = row.name
    for row in visible_locations(user).filter(is_structure=True):
        type_id = row.type_id or types.get(row.location_id)
        if not structure_lets_in(type_id, ship) or not character_can_dock(
            row, character
        ):
            found[row.solar_system_id].pop(row.location_id, None)
            continue
        found[row.solar_system_id][row.location_id] = (
            row.short_name or row.location_name
        )
    return found


def _without_system(name: str, system: str) -> str:
    prefix = f"{system} - "
    return name[len(prefix) :] if name.startswith(prefix) else name


class DockFinder:
    """Docking for one ship and pilot, over any number of systems."""

    def __init__(self, universe: StarMap, user, character, ship, closed):
        self.universe = universe
        self.ship = ship
        self.closed = closed
        self._seen: dict[int, Dock] = {}
        self.structures = _structure_places(user, character, ship)
        self.blocked = set(
            FreightBlockedStationType.objects.filter(
                active=True, type_id__isnull=False
            ).values_list("type_id", flat=True)
        )

    def at(self, system_id: int) -> Dock:
        if system_id not in self._seen:
            self._seen[system_id] = self._look(system_id)
        return self._seen[system_id]

    def _look(self, system_id: int) -> Dock:
        # Whoever holds the system closes its stations, not our structures.
        held = system_id in self.closed
        system = self.universe.systems[system_id].name
        places = [
            Place(_without_system(name, system), "", True, True)
            for name in sorted(self.structures.get(system_id, {}).values())
        ]
        if not self.ship.is_supercapital:
            places += [
                Place(
                    station.short_name,
                    station.place,
                    station.type_id not in self.blocked and not held,
                )
                for station in self.universe.stations.get(system_id, ())
            ]
        places.sort(key=lambda place: not place.lets_in)
        if not places:
            return Dock(NOWHERE)
        if held and not places[0].lets_in:
            return Dock(HELD)
        return Dock(DOCKS if places[0].lets_in else KICKS_OUT, places)
