"""A small star map in the SDE's own tables, for the jump planner's tests.

Systems sit on a line, so light years are easy to read::

    Home 0 -- Middle 6 -- Side 6.5 -- Goal 12 -- Far 40
"""

import sqlite3
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command

from universe.jump.starmap import LY_IN_METRES

HOME, MIDDLE, SIDE, GOAL, FAR, HIGH, POCHVEN, NEAR = range(30000001, 30000009)
SYSTEMS = (
    # id, name, security, region, x, y in light years
    (HOME, "Home", 0.3, 1, 0, 0),
    (MIDDLE, "Middle", 0.2, 1, 6, 0),
    (SIDE, "Side", 0.1, 1, 6.5, 1),
    (GOAL, "Goal", -0.4, 1, 12, 0),
    (FAR, "Far", 0.1, 1, 40, 0),
    (HIGH, "High", 0.9, 1, 5, 1),
    (POCHVEN, "Pochven", -1.0, 10000070, 5, 2),
    (NEAR, "Near", 0.2, 1, 0, 1),
)
GOOD_STATION, BAD_STATION = 1531, 2502
STATIONS = (
    (60000001, "Home IV - Good Warehouse", GOOD_STATION, HOME),
    (60000002, "Middle VI - Moon 3 - Kicking Bureau", BAD_STATION, MIDDLE),
    (60000003, "Goal I - Good Factory", GOOD_STATION, GOAL),
    (60000004, "Goal I - Moon 2 - Kicking Bureau", BAD_STATION, GOAL),
)
NAGLFAR, HEL, RHEA = 19722, 22852, 28844
SHIPS = (
    # id, name, group, range, fuel a light year, isotope, fatigue multiplier
    (NAGLFAR, "Naglfar", 485, 3.5, 3000, 17889, None),
    (HEL, "Hel", 659, 3.5, 3000, 17889, None),
    (RHEA, "Rhea", 902, 5, 10000, 17888, 0.1),
)


def write_sde() -> str:
    """The path of a new file with the tables the export reads."""
    path = Path(tempfile.mkdtemp()) / "sde-test.sqlite"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE mapSolarSystems (regionID, solarSystemID,
            solarSystemName, x, y, z, security);
        CREATE TABLE mapSolarSystemJumps (fromSolarSystemID, toSolarSystemID);
        CREATE TABLE staStations (stationID, stationName, stationTypeID,
            solarSystemID);
        CREATE TABLE invTypes (typeID, typeName, groupID, published);
        CREATE TABLE dgmTypeAttributes (typeID, attributeID, valueInt,
            valueFloat);
        """)
    db.executemany(
        "INSERT INTO mapSolarSystems VALUES (?, ?, ?, ?, 0, ?, ?)",
        [
            (region, id_, name, x * LY_IN_METRES, y * LY_IN_METRES, security)
            for id_, name, security, region, x, y in SYSTEMS
        ],
    )
    # Middle's gate leads to Side only: whoever holds Side decides whether
    # Middle is frontline.
    db.executemany(
        "INSERT INTO mapSolarSystemJumps VALUES (?, ?)",
        [(MIDDLE, SIDE), (SIDE, MIDDLE)],
    )
    db.executemany("INSERT INTO staStations VALUES (?, ?, ?, ?)", STATIONS)
    db.executemany(
        "INSERT INTO invTypes VALUES (?, ?, 423, 1)",
        [(17888, "Nitrogen Isotopes"), (17889, "Hydrogen Isotopes")],
    )
    for id_, name, group, reach, fuel, isotope, fatigue in SHIPS:
        db.execute(
            "INSERT INTO invTypes VALUES (?, ?, ?, 1)", (id_, name, group)
        )
        rows = [(867, reach), (868, fuel), (866, isotope)]
        if fatigue:
            rows.append((1971, fatigue))
        db.executemany(
            "INSERT INTO dgmTypeAttributes VALUES (?, ?, NULL, ?)",
            [(id_, attribute, value) for attribute, value in rows],
        )
    db.commit()
    db.close()
    return str(path)


def write_star_map() -> str:
    """The path of the small map, exported the way the real one is."""
    path = Path(tempfile.mkdtemp()) / "star_map.json"
    call_command(
        "export_star_map", sde=write_sde(), out=str(path), stdout=StringIO()
    )
    return str(path)
