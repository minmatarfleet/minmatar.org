"""Static data the planner runs on, from the SDE file the website ships.

Systems with their positions and gates, NPC stations, and the ships that
have a jump drive. Read once per process (about 5,000 systems), again only
when another file takes its place.
"""

from __future__ import annotations

import logging
import math
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache

from campaigns.services.areas import sde_sqlite_path

logger = logging.getLogger(__name__)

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

ATTRIBUTE_FUEL_TYPE = 866
ATTRIBUTE_RANGE = 867
ATTRIBUTE_FUEL_PER_LY = 868
ATTRIBUTE_FATIGUE_MULTIPLIER = 1971

WORMHOLES_START = 31_000_000
ZARZAKH = 30_100_000
# No cyno can be lit there: Pochven, and the regions nobody can enter.
CLOSED_REGIONS = frozenset({10000070, 10000004, 10000017, 10000019, 10001000})


class StarMapMissing(Exception):
    """There is no SDE file to read, or it can't be read."""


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
    path = sde_sqlite_path()
    if path is None:
        raise StarMapMissing("No SDE file")
    try:
        return _load(str(path))
    except sqlite3.Error as error:
        raise StarMapMissing(str(error)) from error


@lru_cache(maxsize=1)
def _load(path: str) -> StarMap:
    connection = sqlite3.connect(path)
    try:
        universe = StarMap(
            systems=_systems(connection),
            gates=_gates(connection),
            **_stations(connection),
            ships=_ships(connection),
        )
    finally:
        connection.close()
    # An empty table fails nothing, it only makes every route worse: without
    # gates no Amarr-held system is frontline, so none lets us dock.
    for part in ("systems", "gates", "stations", "ships"):
        if not getattr(universe, part):
            logger.error("The SDE file %s has no %s", path, part)
    return universe


def _systems(connection) -> dict[int, System]:
    rows = connection.execute(
        "SELECT solarSystemID, solarSystemName, security, regionID, x, y, z "
        "FROM mapSolarSystems WHERE solarSystemID < ?",
        (WORMHOLES_START,),
    )
    return {int(row[0]): System(int(row[0]), *row[1:]) for row in rows}


def _gates(connection) -> dict[int, set[int]]:
    """System -> the systems its stargates lead to.

    ``mapSolarSystemJumps`` is a table converters add, and can be empty.
    CCP's own data has the gates themselves (``mapStargates``).
    """
    gates = defaultdict(set)
    for table, origin, destination in (
        ("mapSolarSystemJumps", "fromSolarSystemID", "toSolarSystemID"),
        ("mapStargates", "solarSystemID", "destinationSolarSystemID"),
    ):
        columns = _columns(connection, table)
        if not {origin.lower(), destination.lower()} <= columns:
            continue
        for start, end in connection.execute(
            f"SELECT {origin}, {destination} FROM {table} "
            f"WHERE {origin} IS NOT NULL AND {destination} IS NOT NULL"
        ):
            gates[int(start)].add(int(end))
    return dict(gates)


def _columns(connection, table: str) -> set[str]:
    """A table's columns in lower case (SQL ignores case, and the layouts
    differ in it); none when the file has no such table."""
    return {
        row[1].lower()
        for row in connection.execute(f"PRAGMA table_info({table})")
    }


def _stations(connection) -> dict:
    stations = defaultdict(list)
    systems = {}
    for station_id, name, type_id, system_id in sorted(
        _station_rows(connection), key=lambda row: row[1]
    ):
        stations[int(system_id)].append(
            Station(int(station_id), name, int(type_id))
        )
        systems[int(station_id)] = int(system_id)
    return {"stations": dict(stations), "station_systems": systems}


def _station_rows(connection) -> list[tuple]:
    """Id, name, type and system of each NPC station.

    Older SDE files store the name. CCP's own data, which production's file
    follows, leaves it out: the client puts it together from the orbit, the
    owner and the operation, so we do too.
    """
    if "stationname" in _columns(connection, "staStations"):
        return connection.execute(
            "SELECT stationID, stationName, stationTypeID, solarSystemID "
            "FROM staStations"
        ).fetchall()
    rows = connection.execute(
        "SELECT s.stationID, s.typeID, s.solarSystemID, y.solarSystemName, "
        "s.celestialIndex, s.orbitIndex, c.corporationName, "
        "CASE WHEN s.useOperationName THEN o.operationName END "
        "FROM staStations s "
        "JOIN mapSolarSystems y ON y.solarSystemID = s.solarSystemID "
        "LEFT JOIN crpNPCCorporations c ON c.corporationID = s.ownerID "
        "LEFT JOIN staOperations o ON o.operationID = s.operationID"
    )
    return [
        (station_id, station_name(*parts), type_id, system_id)
        for station_id, type_id, system_id, *parts in rows
    ]


def station_name(system, planet, moon, owner, operation) -> str:
    """``Amamake VI - Moon 3 - Expert Distribution Warehouse``."""
    orbit = f"{system} {_roman(int(planet))}" if planet else system
    parts = [orbit]
    if moon:
        parts.append(f"Moon {int(moon)}")
    parts.append(" ".join(filter(None, (owner, operation))) or "Station")
    return " - ".join(parts)


def _roman(number: int) -> str:
    numeral = ""
    for value, mark in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        numeral += mark * (number // value)
        number %= value
    return numeral


def _ships(connection) -> dict[int, Ship]:
    marks = ",".join("?" * len(CAPITAL_GROUPS))
    attributes = defaultdict(dict)
    for type_id, attribute_id, value in connection.execute(
        "SELECT a.typeID, a.attributeID, COALESCE(a.valueFloat, a.valueInt) "
        "FROM dgmTypeAttributes a JOIN invTypes t ON t.typeID = a.typeID "
        f"WHERE t.groupID IN ({marks}) AND a.attributeID IN (?, ?, ?, ?)",
        (
            *CAPITAL_GROUPS,
            ATTRIBUTE_FUEL_TYPE,
            ATTRIBUTE_RANGE,
            ATTRIBUTE_FUEL_PER_LY,
            ATTRIBUTE_FATIGUE_MULTIPLIER,
        ),
    ):
        attributes[int(type_id)][int(attribute_id)] = float(value)
    rows = connection.execute(
        "SELECT typeID, typeName, groupID FROM invTypes "
        f"WHERE published = 1 AND groupID IN ({marks})",
        CAPITAL_GROUPS,
    ).fetchall()
    fuels = dict(
        connection.execute(
            "SELECT typeID, typeName FROM invTypes "
            "WHERE typeID IN (16274, 17887, 17888, 17889)"
        ).fetchall()
    )
    ships = {}
    for type_id, name, group_id in rows:
        values = attributes[int(type_id)]
        if ATTRIBUTE_RANGE not in values:
            continue
        fuel_type = int(values.get(ATTRIBUTE_FUEL_TYPE, 0))
        ships[int(type_id)] = Ship(
            type_id=int(type_id),
            name=name,
            group_id=int(group_id),
            base_range=values[ATTRIBUTE_RANGE],
            fuel_per_ly=values.get(ATTRIBUTE_FUEL_PER_LY, 0),
            fuel_type_id=fuel_type,
            fuel_name=fuels.get(fuel_type, ""),
            fatigue_multiplier=values.get(ATTRIBUTE_FATIGUE_MULTIPLIER, 1.0),
        )
    return ships
