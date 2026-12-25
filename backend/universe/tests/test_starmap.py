"""The star map's file: how it is exported, and the one production flies."""

import sqlite3
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from eveonline.constants import AMARR_FACTION_ID, MINMATAR_FACTION_ID
from feed.models import FeedSystemContestedSnapshot
from freight.models import FreightBlockedStationType
from universe.jump.pilot import JumpSkills
from universe.jump.plan import Planner
from universe.jump.starmap import distance_ly, star_map
from universe.tests.jump_sde import (
    GOAL,
    HOME,
    MIDDLE,
    RHEA,
    SIDE,
    write_sde,
    write_star_map,
)

ARCHON = 23757
ASSAH, AMAMAKE = 30000075, 30002537


class ExportTests(SimpleTestCase):
    def test_the_export_reads_back(self):
        with override_settings(JUMP_STAR_MAP_PATH=write_star_map()):
            universe = star_map()
        systems = universe.systems
        self.assertAlmostEqual(
            distance_ly(systems[HOME], systems[MIDDLE]), 6, places=5
        )
        self.assertEqual(universe.gates, {MIDDLE: {SIDE}, SIDE: {MIDDLE}})
        self.assertEqual(
            [station.name for station in universe.stations[GOAL]],
            ["Goal I - Good Factory", "Goal I - Moon 2 - Kicking Bureau"],
        )
        self.assertEqual(universe.station_systems[60000001], HOME)
        rhea = universe.ships[RHEA]
        self.assertEqual(rhea.base_range, 5)
        self.assertEqual(rhea.fuel_name, "Nitrogen Isotopes")
        self.assertEqual(rhea.fatigue_multiplier, 0.1)

    def test_planets_are_numbered_as_in_game(self):
        path = write_sde()
        with sqlite3.connect(path) as db:
            db.execute(
                "UPDATE staStations SET stationName = "
                "'Home 14 - Moon 3 - Dock' WHERE stationID = 60000001"
            )
        db.close()
        out = f"{path}.json"
        call_command("export_star_map", sde=path, out=out, stdout=StringIO())
        with override_settings(JUMP_STAR_MAP_PATH=out):
            station = star_map().stations[HOME][0]
        self.assertEqual(station.name, "Home XIV - Moon 3 - Dock")

    def test_an_empty_table_stops_the_export(self):
        path = write_sde()
        with sqlite3.connect(path) as db:
            db.execute("DELETE FROM mapSolarSystemJumps")
        db.close()
        with self.assertRaisesMessage(CommandError, "has no gates"):
            call_command("export_star_map", sde=path, out="/nowhere")

    def test_no_file_to_export(self):
        with self.assertRaisesMessage(CommandError, "No SDE database"):
            call_command("export_star_map", sde="/nowhere")


class RealMapTests(TestCase):
    """The file in the repository, with the warzone of 2026-12-24."""

    AMARR = (30002541, 30003063, *range(30003067, 30003073))
    MINMATAR = (AMAMAKE, 30002539, 30002540, 30002542)
    KICK_OUT = (1928, 2496, 2500, 2501, 2502, 3867, 34326)

    def setUp(self):
        super().setUp()
        for systems, faction_id in (
            (self.AMARR, AMARR_FACTION_ID),
            (self.MINMATAR, MINMATAR_FACTION_ID),
        ):
            for system_id in systems:
                FeedSystemContestedSnapshot.objects.create(
                    solar_system_id=system_id,
                    contested_percent=0,
                    occupier_faction_id=faction_id,
                    captured_at=timezone.now(),
                )
        for type_id in self.KICK_OUT:
            FreightBlockedStationType.objects.update_or_create(
                type_id=type_id,
                defaults={"name": str(type_id), "active": True},
            )

    def _stops(self, origin_id, destination_id):
        universe = star_map()
        planner = Planner(
            universe,
            User.objects.create_user("pilot"),
            None,
            universe.ships[ARCHON],
            JumpSkills(),
        )
        route = planner.route(
            universe.systems[origin_id],
            universe.systems[destination_id],
            0,
            [],
            None,
        )
        return [(stop.system.name, stop.dock.status) for stop in route.stops]

    def test_assah_to_amamake_docks_at_every_stop(self):
        self.assertEqual(
            self._stops(ASSAH, AMAMAKE),
            [
                ("Hothomouh", "docks"),
                ("Kourmonen", "docks"),
                ("Amamake", "docks"),
            ],
        )

    def test_and_back(self):
        self.assertEqual(
            [name for name, _ in self._stops(AMAMAKE, ASSAH)],
            ["Kourmonen", "Hothomouh", "Assah"],
        )
