"""The star map reads both layouts of the SDE file.

Production's file has the tables of the website's Drizzle schema, where NPC
stations have no name. The file most machines have (Fuzzwork's) stores it.
"""

import re
import sqlite3
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, override_settings

from universe.jump.starmap import star_map, station_name
from universe.tests.jump_sde import (
    GOOD_STATION,
    HOME,
    MIDDLE,
    SIDE,
    write_sde,
)

SCHEMA = (
    Path(settings.BASE_DIR).parent / "frontend/app/src/models/sde/schema.ts"
)


def write_production_sde() -> str:
    """The path of a new file with every table of the website's schema."""
    path = Path(tempfile.mkdtemp()) / "sde-production.sqlite"
    db = sqlite3.connect(path)
    tables = re.findall(
        r'sqliteTable\("(\w+)", \{\n(.*?)\n\}', SCHEMA.read_text(), re.S
    )
    for table, body in tables:
        columns = re.findall(r"^\t(\w+): ", body, re.M)
        db.execute(f"CREATE TABLE {table} ({', '.join(columns)})")
    db.execute(
        "INSERT INTO mapSolarSystems "
        "(solarSystemID, solarSystemName, security, regionID, x, y, z) "
        "VALUES (?, 'Home', 0.3, 1, 0, 0, 0)",
        (HOME,),
    )
    db.execute(
        "INSERT INTO crpNPCCorporations (corporationID, corporationName) "
        "VALUES (7, 'Republic Fleet')"
    )
    db.execute(
        "INSERT INTO staOperations (operationID, operationName) "
        "VALUES (3, 'Logistic Support')"
    )
    db.executemany(
        "INSERT INTO staStations (stationID, typeID, solarSystemID, ownerID, "
        "operationID, celestialIndex, orbitIndex, useOperationName) "
        "VALUES (?, ?, ?, 7, 3, ?, ?, ?)",
        [
            (60000001, GOOD_STATION, HOME, 9, 14, 1),
            (60000002, GOOD_STATION, HOME, 4, None, 0),
        ],
    )
    db.execute(
        "INSERT INTO mapStargates "
        "(stargateID, solarSystemID, destinationSolarSystemID) "
        "VALUES (50000001, ?, ?)",
        (HOME, MIDDLE),
    )
    db.commit()
    db.close()
    return str(path)


class StarMapFileTests(SimpleTestCase):
    def test_production_layout_builds_station_names(self):
        with override_settings(EVE_SDE_SQLITE_PATH=write_production_sde()):
            universe = star_map()
        self.assertEqual(
            [(s.name, s.type_id) for s in universe.stations[HOME]],
            [
                ("Home IV - Republic Fleet", GOOD_STATION),
                (
                    "Home IX - Moon 14 - Republic Fleet Logistic Support",
                    GOOD_STATION,
                ),
            ],
        )
        moon = universe.stations[HOME][1]
        self.assertEqual(moon.short_name, "Republic Fleet Logistic Support")
        self.assertEqual(moon.place, "IX, Moon 14")
        self.assertEqual(universe.station_systems[60000001], HOME)

    def test_layout_with_stored_names_still_reads(self):
        with override_settings(EVE_SDE_SQLITE_PATH=write_sde()):
            universe = star_map()
        self.assertEqual(
            universe.stations[HOME][0].name, "Home IV - Good Warehouse"
        )

    def test_gates_come_from_either_table(self):
        with override_settings(EVE_SDE_SQLITE_PATH=write_production_sde()):
            self.assertEqual(star_map().gates, {HOME: {MIDDLE}})
        with override_settings(EVE_SDE_SQLITE_PATH=write_sde()):
            self.assertEqual(
                star_map().gates, {MIDDLE: {SIDE}, SIDE: {MIDDLE}}
            )

    def test_an_empty_table_is_reported(self):
        path = write_production_sde()
        db = sqlite3.connect(path)
        db.execute("DELETE FROM mapStargates")
        db.commit()
        db.close()
        with override_settings(EVE_SDE_SQLITE_PATH=path):
            with self.assertLogs("universe.jump.starmap", "ERROR") as logs:
                star_map()
        self.assertIn("has no gates", " ".join(logs.output))

    def test_name_without_planet_or_owner(self):
        self.assertEqual(
            station_name("Zarzakh", None, None, "Deathless", None),
            "Zarzakh - Deathless",
        )
        self.assertEqual(
            station_name("Home", 1, None, None, None), "Home I - Station"
        )
