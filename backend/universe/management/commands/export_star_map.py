"""Write the jump planner's star map from the SDE.

Run it once after an EVE expansion that moves systems, gates, stations or
jump ranges, on Fuzzwork's SQLite download (docs/universe/jump-planner.md)::

    python manage.py export_star_map --sde latest-sqlite.db
"""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from universe.jump.starmap import CAPITAL_GROUPS, LY_IN_METRES

ATTRIBUTE_FUEL_TYPE = 866
ATTRIBUTE_RANGE = 867
ATTRIBUTE_FUEL_PER_LY = 868
ATTRIBUTE_FATIGUE_MULTIPLIER = 1971

WORMHOLES_START = 31_000_000


def _systems(connection) -> list[list]:
    """Id, name, security, region, then where it is in light years."""
    rows = connection.execute(
        "SELECT solarSystemID, solarSystemName, security, regionID, x, y, z "
        "FROM mapSolarSystems WHERE solarSystemID < ? ORDER BY 1",
        (WORMHOLES_START,),
    )
    return [
        [*row[:4], *(round(metres / LY_IN_METRES, 6) for metres in row[4:])]
        for row in rows
    ]


def _gates(connection) -> list[list]:
    """Each pair of systems with a gate between them, once."""
    pairs = {
        (min(row), max(row))
        for row in connection.execute(
            "SELECT fromSolarSystemID, toSolarSystemID "
            "FROM mapSolarSystemJumps"
        )
    }
    return [list(pair) for pair in sorted(pairs)]


def _stations(connection) -> list[list]:
    """System, id, name and type of each NPC station, by name."""
    return [
        [system_id, station_id, _as_in_game(name), type_id]
        for system_id, station_id, name, type_id in connection.execute(
            "SELECT solarSystemID, stationID, stationName, stationTypeID "
            "FROM staStations ORDER BY 1, 3"
        )
    ]


def _as_in_game(name: str) -> str:
    """``Amamake VI - Moon 3 - ...`` for the SDE's ``Amamake 6 - ...``."""
    orbit, dash, rest = name.partition(" - ")
    system, _, planet = orbit.rpartition(" ")
    if not (system and planet.isdigit()):
        return name
    return f"{system} {_roman(int(planet))}{dash}{rest}"


def _roman(number: int) -> str:
    numeral = ""
    for value, mark in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        numeral += mark * (number // value)
        number %= value
    return numeral


def _ships(connection) -> list[list]:
    """The fields of ``starmap.Ship``, for ships with a jump drive."""
    marks = ",".join("?" * len(CAPITAL_GROUPS))
    attributes = defaultdict(dict)
    for type_id, attribute_id, value in connection.execute(
        "SELECT a.typeID, a.attributeID, COALESCE(a.valueFloat, a.valueInt) "
        "FROM dgmTypeAttributes a JOIN invTypes t ON t.typeID = a.typeID "
        f"WHERE t.groupID IN ({marks})",
        CAPITAL_GROUPS,
    ):
        attributes[type_id][attribute_id] = value
    names = dict(connection.execute("SELECT typeID, typeName FROM invTypes"))
    ships = []
    for type_id, name, group_id in connection.execute(
        "SELECT typeID, typeName, groupID FROM invTypes "
        f"WHERE published = 1 AND groupID IN ({marks}) ORDER BY 1",
        CAPITAL_GROUPS,
    ):
        values = attributes[type_id]
        if ATTRIBUTE_RANGE not in values:
            continue
        fuel_type = int(values[ATTRIBUTE_FUEL_TYPE])
        ships.append(
            [
                type_id,
                name,
                group_id,
                values[ATTRIBUTE_RANGE],
                values[ATTRIBUTE_FUEL_PER_LY],
                fuel_type,
                names[fuel_type],
                values.get(ATTRIBUTE_FATIGUE_MULTIPLIER, 1.0),
            ]
        )
    return ships


def _text(data: dict[str, list]) -> str:
    """JSON with a line for each row, so a diff shows what moved."""
    parts = [
        f'"{name}": [\n'
        + ",\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
        + "\n]"
        for name, rows in data.items()
    ]
    return "{\n" + ",\n".join(parts) + "\n}\n"


class Command(BaseCommand):
    help = "Write the jump planner's star map from the EVE SDE sqlite."

    def add_arguments(self, parser):
        parser.add_argument(
            "--sde", required=True, help="Path to Fuzzwork's SDE sqlite."
        )
        parser.add_argument("--out", default=str(settings.JUMP_STAR_MAP_PATH))

    def handle(self, *args, **options):
        path = Path(options["sde"]).expanduser()
        if not path.exists():
            raise CommandError(f"No SDE database at {path}")
        connection = sqlite3.connect(path)
        try:
            data = {
                "systems": _systems(connection),
                "gates": _gates(connection),
                "stations": _stations(connection),
                "ships": _ships(connection),
            }
        finally:
            connection.close()
        for name, rows in data.items():
            if not rows:
                raise CommandError(f"{path} has no {name}")
        Path(options["out"]).write_text(_text(data), encoding="utf-8")
        counts = ", ".join(
            f"{len(rows)} {name}" for name, rows in data.items()
        )
        self.stdout.write(self.style.SUCCESS(f"Wrote {counts}"))
