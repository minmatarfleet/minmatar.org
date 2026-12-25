"""Static data the planner runs on, from ``universe/fixtures/star_map.json``.

Systems with their positions and gates, NPC stations, and the ships that
have a jump drive. ``manage.py export_star_map`` writes the file from the
SDE. It is in the repository, so production flies the map the tests check
and not whatever SDE file a host has. Read once per process.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from django.conf import settings

LY_IN_METRES = 9_460_730_472_580_800

DREADNOUGHT = 485
LANCER_DREADNOUGHT = 4594
CARRIER = 547
FORCE_AUXILIARY = 1538
SUPERCARRIER = 659
TITAN = 30
CAPITAL_INDUSTRIAL = 883
JUMP_FREIGHTER = 902
CAPITAL_GROUPS = (
    DREADNOUGHT,
    LANCER_DREADNOUGHT,
    CARRIER,
    FORCE_AUXILIARY,
    SUPERCARRIER,
    TITAN,
    CAPITAL_INDUSTRIAL,
    JUMP_FREIGHTER,
)
SUPERCAPITAL_GROUPS = (SUPERCARRIER, TITAN)

ZARZAKH = 30_100_000
# No cyno can be lit there: Pochven, and the regions nobody can enter.
CLOSED_REGIONS = frozenset({10000070, 10000004, 10000017, 10000019, 10001000})


class StarMapMissing(Exception):
    """The star map's file isn't there, or can't be read."""


@dataclass(frozen=True)
class Station:
    station_id: int
    name: str
    type_id: int

    # "Amamake VI - Moon 3 - Expert Distribution Warehouse"
    @property
    def short_name(self) -> str:
        """The name without the system, planet and moon."""
        return self.name.rsplit(" - ", 1)[-1]

    @property
    def place(self) -> str:
        """Where in the system: ``VI, Moon 3``."""
        parts = self.name.split(" - ")[:-1]
        if not parts:
            return ""
        return ", ".join([parts[0].rsplit(" ", 1)[-1], *parts[1:]])


@dataclass(frozen=True)
class System:
    system_id: int
    name: str
    security: float
    region_id: int
    x: float
    y: float
    z: float

    @property
    def is_highsec(self) -> bool:
        # EVE shows one decimal: 0.45 and up is highsec.
        return self.security >= 0.45

    @property
    def takes_cyno(self) -> bool:
        return (
            not self.is_highsec
            and self.system_id != ZARZAKH
            and self.region_id not in CLOSED_REGIONS
        )


@dataclass(frozen=True)
class Ship:
    type_id: int
    name: str
    group_id: int
    base_range: float
    fuel_per_ly: float
    fuel_type_id: int
    fuel_name: str
    # Jump freighters and the Rorqual count a tenth of the distance.
    fatigue_multiplier: float

    @property
    def is_supercapital(self) -> bool:
        return self.group_id in SUPERCAPITAL_GROUPS


@dataclass
class StarMap:
    systems: dict[int, System]
    gates: dict[int, set[int]]
    stations: dict[int, list[Station]]
    station_systems: dict[int, int]
    ships: dict[int, Ship]
    names: dict[str, int] = field(default_factory=dict)
    _cells: dict[tuple, list[System]] = field(default_factory=dict)

    # Every range is at most this, so the cells around a system hold all of
    # what a ship can reach from it.
    CELL_LY = 10.0

    def __post_init__(self):
        self.names = {
            system.name.lower(): system_id
            for system_id, system in self.systems.items()
        }
        cells = defaultdict(list)
        for system in self.systems.values():
            if system.takes_cyno:
                cells[self._cell(system)].append(system)
        self._cells = dict(cells)

    def _cell(self, system: System) -> tuple:
        size = self.CELL_LY * LY_IN_METRES
        return (
            math.floor(system.x / size),
            math.floor(system.y / size),
            math.floor(system.z / size),
        )

    def in_range(self, origin: System, reach: float) -> dict[int, float]:
        """Systems a cyno can be lit in, within ``reach`` light years."""
        x, y, z = self._cell(origin)
        steps = range(-1, 2) if reach <= self.CELL_LY else range(-2, 3)
        found = {}
        for i in steps:
            for j in steps:
                for k in steps:
                    for other in self._cells.get((x + i, y + j, z + k), ()):
                        ly = distance_ly(origin, other)
                        if ly <= reach and other is not origin:
                            found[other.system_id] = ly
        return found


def distance_ly(a: System, b: System) -> float:
    return math.dist((a.x, a.y, a.z), (b.x, b.y, b.z)) / LY_IN_METRES


def star_map() -> StarMap:
    return _load(str(settings.JUMP_STAR_MAP_PATH))


@lru_cache(maxsize=1)
def _load(path: str) -> StarMap:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise StarMapMissing(str(error)) from error
    gates = defaultdict(set)
    for start, end in data["gates"]:
        gates[start].add(end)
        gates[end].add(start)
    stations = defaultdict(list)
    station_systems = {}
    for system_id, *station in data["stations"]:
        stations[system_id].append(Station(*station))
        station_systems[station[0]] = system_id
    return StarMap(
        systems={
            row[0]: System(*row[:4], *(ly * LY_IN_METRES for ly in row[4:]))
            for row in data["systems"]
        },
        gates=dict(gates),
        stations=dict(stations),
        station_systems=station_systems,
        ships={row[0]: Ship(*row) for row in data["ships"]},
    )
