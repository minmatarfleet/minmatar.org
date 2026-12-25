"""The jump planner: timers, routing, docking, losses and its endpoints."""

from datetime import datetime, timedelta
from datetime import timezone as dt_timezone
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.db.models import signals
from django.test import SimpleTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.cache import cache_set
from app.test import TestCase
from app.testing import auth_headers
from eveonline.client import NO_VALID_ESI_TOKEN, EsiResponse
from eveonline.constants import AMARR_FACTION_ID, MINMATAR_FACTION_ID
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterAsset,
    EveCharacterSkill,
    EveCorporation,
    EveLocation,
)
from feed.models import FeedKillmail, FeedSystemContestedSnapshot
from freight.models import FreightBlockedStationType
from structures.models import EveStructure
from universe.jump import timers
from universe.jump.docking import FORTIZAR, KEEPSTAR
from universe.jump.pilot import JumpSkills
from universe.jump.plan import Planner, departure
from universe.jump.starmap import (
    LY_IN_METRES,
    Ship,
    StarMap,
    Station,
    System,
)
from universe.jump.warzone import closed_to_us
from universe.tests.jump_sde import (
    BAD_STATION,
    FAR,
    GOAL,
    GOOD_STATION,
    HEL,
    HIGH,
    HOME,
    MIDDLE,
    NAGLFAR,
    NEAR,
    POCHVEN,
    RHEA,
    SIDE,
    write_star_map,
)

ALLOW = "universe.endpoints.jump_planner.{}.can_use_feature"
FATIGUE = "universe.jump.pilot.EsiClient.get_character_fatigue"
# The route of the approved design.
LEGS = [5.8, 6.4, 2.1]


class TimerTests(SimpleTestCase):
    def _plans(self, legs, fatigue=0.0, **options):
        return {p.key: p for p in timers.plans(legs, fatigue, **options)}

    def test_straight_through(self):
        plan = self._plans(LEGS)["straight"]
        reds = [round(stop.red, 2) for stop in plan.stops]
        self.assertEqual(reds, [6.8, 7.4, 29.26])
        self.assertEqual(plan.takes, 15)
        self.assertEqual(plan.fatigue, 300)
        self.assertIsNone(plan.stops[-1].jump)

    def test_rest_until_ten_minutes_are_left(self):
        plans = self._plans(LEGS)
        self.assertEqual(list(plans), ["straight", "rest_one", "rest_all"])
        once = plans["rest_one"]
        self.assertEqual(once.rest_index, 0)
        self.assertAlmostEqual(once.stops[0].jump, 58)
        self.assertEqual(round(once.last_red, 2), 6.66)
        both = plans["rest_all"]
        self.assertEqual(both.takes, 122)
        self.assertAlmostEqual(both.last_red, 3.1)
        self.assertAlmostEqual(both.fatigue, 31)

    def test_old_fatigue_offers_leaving_later(self):
        plans = self._plans(LEGS, 40)
        self.assertEqual(
            list(plans), ["straight", "leave_later", "rest_first"]
        )
        self.assertEqual(round(plans["straight"].stops[1].red, 2), 26.52)
        self.assertEqual(plans["leave_later"].starts, 30)
        self.assertAlmostEqual(plans["rest_first"].fatigue, 31)

    def test_little_to_gain_offers_no_rest(self):
        self.assertEqual(list(self._plans([0.58, 0.82])), ["straight"])
        self.assertEqual(list(self._plans([6.0])), ["straight"])
        self.assertEqual(list(self._plans(LEGS, can_rest=False)), ["straight"])
        self.assertEqual(
            list(self._plans([6.0], 40)), ["straight", "leave_later"]
        )

    def test_caps(self):
        self.assertEqual(timers.red_timer(6, 300), 30)
        self.assertEqual(timers.new_fatigue(6, 200), 300)


class DepartureTests(SimpleTestCase):
    NOW = datetime(2026, 12, 23, 19, 12, 30, tzinfo=dt_timezone.utc)

    def _at(self, text, now=NOW):
        return departure(text, now).strftime("%d %H:%M")

    def test_the_next_time_the_clock_says_so(self):
        self.assertEqual(self._at("19:20"), "23 19:20")
        self.assertEqual(self._at("19:00"), "23 19:00")
        self.assertEqual(self._at("08:00"), "24 08:00")

    def test_without_a_time_the_coming_five_minutes(self):
        self.assertEqual(self._at(None), "23 19:15")
        self.assertEqual(self._at("soon"), "23 19:15")

    def test_just_before_midnight_seen_just_after(self):
        now = datetime(2026, 12, 24, 0, 5, tzinfo=dt_timezone.utc)
        self.assertEqual(self._at("23:50", now), "23 23:50")


class StationNameTests(SimpleTestCase):
    def test_name_and_place(self):
        station = Station(1, "Amamake VI - Moon 3 - Expert Warehouse", 1)
        self.assertEqual(station.short_name, "Expert Warehouse")
        self.assertEqual(station.place, "VI, Moon 3")
        self.assertEqual(Station(1, "New Caldari I - A", 1).place, "I")
        self.assertEqual(Station(1, "Odd", 1).place, "")


class WarzoneTests(SimpleTestCase):
    def test_amarr_held_behind_the_front_is_closed(self):
        gates = {1: {2}, 2: {1, 3}, 3: {2}}
        held = {
            1: AMARR_FACTION_ID,
            2: AMARR_FACTION_ID,
            3: MINMATAR_FACTION_ID,
        }
        self.assertEqual(closed_to_us(held, gates), {1})


class StopChoiceTests(TestCase):
    """Two systems 8 light years apart, with two that could be the stop."""

    def _stop(self, *stations):
        near = System(2, "Near", 0.1, 1, 4 * LY_IN_METRES, 0, 0)
        detour = System(
            3, "Detour", 0.1, 1, 4 * LY_IN_METRES, 5 * LY_IN_METRES, 0
        )
        universe = StarMap(
            systems={
                1: System(1, "From", 0.1, 1, 0, 0, 0),
                2: near,
                3: detour,
                4: System(4, "To", 0.1, 1, 8 * LY_IN_METRES, 0, 0),
            },
            gates={},
            stations={
                system_id: [Station(system_id, "X I - Dock", GOOD_STATION)]
                for system_id in stations
            },
            station_systems={},
            ships={},
        )
        ship = Ship(NAGLFAR, "Naglfar", 485, 3.5, 3000, 17889, "", 1.0)
        user = User.objects.create_user("chooser")
        planner = Planner(universe, user, None, ship, JumpSkills())
        route = planner.route(
            universe.systems[1], universe.systems[4], 0, [], None
        )
        self.assertEqual(len(route.stops), 2)
        return route.stops[0].system.name

    def test_a_dock_is_worth_any_detour_with_as_many_jumps(self):
        self.assertEqual(self._stop(3), "Detour")

    def test_the_shortest_when_both_dock(self):
        self.assertEqual(self._stop(2, 3), "Near")

    def test_the_shortest_when_no_stop_docks(self):
        self.assertEqual(self._stop(), "Near")


class JumpPlannerTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.star_map = override_settings(JUMP_STAR_MAP_PATH=write_star_map())
        cls.star_map.enable()
        cls.addClassCleanup(cls.star_map.disable)

    def setUp(self):
        super().setUp()
        cache.clear()
        for name in ("get_jump_ships", "get_jump_route"):
            allow = patch(ALLOW.format(name), return_value=True)
            allow.start()
            self.addCleanup(allow.stop)
        fatigue = patch(FATIGUE, return_value=EsiResponse(NO_VALID_ESI_TOKEN))
        self.fatigue = fatigue.start()
        self.addCleanup(fatigue.stop)
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        self.user = User.objects.create_user("pilot")
        self.character = EveCharacter.objects.create(
            character_id=9001, character_name="Kael", user=self.user
        )
        self.dread = self._asset(NAGLFAR, "Naglfar", 60000001)
        FreightBlockedStationType.objects.update_or_create(
            type_id=BAD_STATION, defaults={"name": "Bad", "active": True}
        )

    def _asset(self, type_id, name, location_id, location_name="Home - X"):
        return EveCharacterAsset.objects.create(
            type_id=type_id,
            type_name=name,
            location_id=location_id,
            location_name=location_name,
            character=self.character,
        )

    def _get(self, path, user=None, **params):
        return self.client.get(
            f"/api/universe/jump-planner/{path}",
            params,
            **auth_headers(user or self.user),
        )

    def _route(self, **params):
        params.setdefault("ship_type_id", NAGLFAR)
        params.setdefault("character_id", 9001)
        params.setdefault("to_system_id", GOAL)
        response = self._get("route", **params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def _hold(self, **systems):
        for system_id, faction_id in systems.values():
            FeedSystemContestedSnapshot.objects.create(
                solar_system_id=system_id,
                contested_percent=0,
                occupier_faction_id=faction_id,
                captured_at=timezone.now(),
            )

    def _kill(self, type_id, system_id, attackers, hour=16):
        when = (timezone.now() - timedelta(days=2)).replace(hour=hour)
        number = FeedKillmail.objects.count() + 1
        FeedKillmail.objects.create(
            killmail_id=number,
            hash=str(number),
            killmail_time=when,
            solar_system_id=system_id,
            victim_ship_type_id=type_id,
            attacker_summary=attackers,
            raw_killmail={},
        )

    def _ship_types(self):
        category = EveCategory.objects.create(
            id=6, name="Ship", published=True
        )
        for type_id, group_id in ((NAGLFAR, 485), (11969, 833)):
            group = EveGroup.objects.create(
                id=group_id,
                name=str(group_id),
                eve_category=category,
                published=True,
            )
            EveType.objects.create(
                id=type_id, name=str(type_id), eve_group=group, published=True
            )


class JumpShipsTests(JumpPlannerTestCase):
    def test_capitals_with_where_they_are(self):
        self._asset(NAGLFAR, "Naglfar", 60000001)  # the same again
        self._asset(HEL, "Hel", 1_000_000_000_001, "Goal - Our Keepstar")
        self._asset(RHEA, "Rhea", 1_000_000_000_002, "Unknown Location - 2")
        self._asset(587, "Rifter", 60000001)
        body = self._get("ships").json()
        found = [
            (row["type_name"], (row["system"] or {}).get("system_name"))
            for row in body["owned"]
        ]
        self.assertEqual(
            found, [("Hel", "Goal"), ("Naglfar", "Home"), ("Rhea", None)]
        )
        self.assertEqual(
            [row["type_name"] for row in body["others"]],
            ["Hel", "Naglfar", "Rhea"],
        )

    def test_a_ship_behind_the_front_cannot_undock(self):
        self._hold(home=(HOME, AMARR_FACTION_ID))
        body = self._get("ships").json()
        self.assertFalse(body["owned"][0]["can_undock"])

    def test_only_with_the_feature(self):
        with patch(ALLOW.format("get_jump_ships"), return_value=False):
            self.assertEqual(self._get("ships").status_code, 403)

    def test_without_the_star_map(self):
        with override_settings(JUMP_STAR_MAP_PATH="/nowhere"):
            self.assertEqual(self._get("ships").status_code, 503)


class JumpRouteTests(JumpPlannerTestCase):
    def test_the_route_from_where_the_ship_is(self):
        body = self._route(leaving="19:20")
        self.assertEqual(body["origin"]["system_name"], "Home")
        self.assertEqual(
            [stop["system_name"] for stop in body["stops"]],
            ["Middle", "Goal"],
        )
        self.assertEqual(body["total_ly"], 12)
        self.assertTrue(body["assumed_skills"])
        self.assertEqual(body["fuel"], 18000)
        self.assertEqual(body["fuel_name"], "Hydrogen Isotopes")
        first = body["plans"][0]["timings"][0]
        self.assertEqual(first["red_seconds"], 420)
        self.assertIn("T19:20:00", first["arrive"])
        self.assertIn("T19:27:00", first["jump"])
        # High is in highsec and Pochven closed: neither can be the stop.
        self.assertEqual(
            [row["system_name"] for row in body["stops"][0]["others"]],
            ["Side"],
        )

    def test_docking(self):
        middle, goal = self._route()["stops"]
        self.assertEqual(middle["dock"], "kicks_out")
        self.assertEqual(goal["dock"], "docks")
        self.assertEqual(goal["dock_name"], "Good Factory")
        self.assertEqual(
            [row["lets_in"] for row in goal["stations"]], [True, False]
        )

    def test_supercarriers_need_a_keepstar(self):
        self._asset(HEL, "Hel", 60000001)
        body = self._route(ship_type_id=HEL)
        self.assertEqual(body["stops"][1]["dock"], "nowhere")
        self.assertTrue(body["needs_keepstar"])
        self.assertEqual([plan["key"] for plan in body["plans"]], ["straight"])
        EveLocation.objects.create(
            location_id=1_000_000_000_010,
            location_name="Goal - Our Keepstar",
            solar_system_id=GOAL,
            solar_system_name="Goal",
            short_name="Goal - Our Keepstar",
            is_structure=True,
            type_id=KEEPSTAR,
            audience=EveLocation.AUDIENCE_PUBLIC,
        )
        goal = self._route(ship_type_id=HEL)["stops"][1]
        self.assertEqual(goal["dock_name"], "Our Keepstar")

    def test_reported_structures_are_never_offered(self):
        EveStructure.objects.create(
            id=1_000_000_000_011,
            system_id=MIDDLE,
            system_name="Middle",
            type_id=FORTIZAR,
            type_name="Fortizar",
            name="Middle - Theirs",
            visibility=EveStructure.VISIBILITY_ALLIANCE,
        )
        self.assertEqual(self._route()["stops"][0]["dock"], "kicks_out")

    def test_a_structure_kept_to_another_corporation(self):
        location = EveLocation.objects.create(
            location_id=1_000_000_000_012,
            location_name="Middle - Fort",
            solar_system_id=MIDDLE,
            solar_system_name="Middle",
            short_name="Fort",
            is_structure=True,
            type_id=FORTIZAR,
            audience=EveLocation.AUDIENCE_PUBLIC,
        )
        self.assertEqual(self._route()["stops"][0]["dock_name"], "Fort")
        location.dock_access = [{"kind": "corporation", "id": 5}]
        location.save()
        self.assertEqual(self._route()["stops"][0]["dock"], "kicks_out")

    def test_amarr_held_is_avoided_and_marked(self):
        self._hold(
            middle=(MIDDLE, AMARR_FACTION_ID), side=(SIDE, AMARR_FACTION_ID)
        )
        middle = self._route(stops=str(MIDDLE))["stops"][0]
        self.assertEqual(middle["dock"], "held")
        self.assertTrue(middle["closed"])
        self.assertEqual(middle["held_by"], "amarr")

    def test_structures_stay_open_behind_the_front(self):
        self._hold(
            home=(HOME, AMARR_FACTION_ID),
            near=(NEAR, AMARR_FACTION_ID),
            middle=(MIDDLE, AMARR_FACTION_ID),
            side=(SIDE, AMARR_FACTION_ID),
        )
        EveLocation.objects.create(
            location_id=1_000_000_000_012,
            location_name="Middle - Fort",
            solar_system_id=MIDDLE,
            solar_system_name="Middle",
            short_name="Fort",
            is_structure=True,
            type_id=FORTIZAR,
            audience=EveLocation.AUDIENCE_PUBLIC,
        )
        self.dread.location_id = 1_000_000_000_013
        self.dread.save()
        self.assertTrue(self._get("ships").json()["owned"][0]["can_undock"])
        body = self._route(stops=str(MIDDLE))
        self.assertFalse(body["stuck"])
        middle = body["stops"][0]
        self.assertEqual(
            (middle["dock"], middle["dock_name"], middle["closed"]),
            ("docks", "Fort", True),
        )
        # The stations next to it stay shut.
        self.assertEqual(
            {
                station["lets_in"]
                for station in middle["stations"]
                if not station["is_structure"]
            },
            {False},
        )

    def test_frontline_systems_are_open(self):
        self._hold(
            middle=(MIDDLE, AMARR_FACTION_ID),
            side=(SIDE, MINMATAR_FACTION_ID),
        )
        middle = self._route()["stops"][0]
        self.assertFalse(middle["closed"])
        self.assertEqual(middle["dock"], "kicks_out")

    def test_a_ship_that_cannot_undock_has_no_route(self):
        self._hold(home=(HOME, AMARR_FACTION_ID))
        body = self._route()
        self.assertTrue(body["stuck"])
        self.assertEqual(body["stops"], [])
        # From somewhere else it is only a plan.
        self.assertFalse(self._route(from_system_id=NEAR)["stuck"])

    def test_picking_another_stop(self):
        body = self._route(stops=str(SIDE))
        self.assertEqual(body["stops"][0]["system_name"], "Side")
        self.assertEqual(
            [row["system_name"] for row in body["stops"][0]["others"]],
            ["Middle"],
        )

    def test_stops_that_do_not_fit_are_picked_again(self):
        for stops in (str(FAR), str(HIGH), "junk,7", f"{MIDDLE},{MIDDLE}"):
            with self.subTest(stops):
                body = self._route(stops=stops)
                self.assertEqual(body["stops"][0]["system_name"], "Middle")

    def test_problems(self):
        for system_id, problem in (
            (HOME, "same_system"),
            (HIGH, "highsec"),
            (POCHVEN, "closed"),
            (FAR, "no_route"),
        ):
            with self.subTest(problem):
                body = self._route(to_system_id=system_id)
                self.assertEqual(body["problem"], problem)
                self.assertEqual(body["plans"], [])

    def test_the_pilots_own_skills(self):
        for skill_id, level in ((21611, 4), (21610, 3)):
            EveCharacterSkill.objects.create(
                character=self.character,
                skill_id=skill_id,
                skill_name="",
                skill_points=0,
                skill_level=level,
            )
        body = self._route()
        self.assertFalse(body["assumed_skills"])
        self.assertEqual(body["range_ly"], 6.3)
        self.assertEqual(body["fuel"], 25200)

    def test_jump_freighters_count_a_tenth(self):
        body = self._route(ship_type_id=RHEA, from_system_id=HOME)
        self.assertEqual(body["range_ly"], 10)
        self.assertEqual(body["plans"][0]["timings"][0]["red_seconds"], 96)

    def test_a_chosen_plan_moves_the_times(self):
        body = self._route(plan="rest_one", leaving="19:20")
        self.assertEqual(body["plan"], "rest_one")
        rest = next(p for p in body["plans"] if p["key"] == "rest_one")
        self.assertEqual(rest["rest_system_name"], "Middle")
        self.assertTrue(rest["timings"][0]["rests"])
        self.assertEqual(self._route(plan="nonsense")["plan"], "straight")

    def test_fatigue_from_eve_typed_and_unknown(self):
        self.assertEqual(self._route()["fatigue"]["source"], "unknown")
        self.assertEqual(
            self._route(fatigue=40)["fatigue"],
            {"minutes": 40, "source": "typed"},
        )
        self.assertEqual(self._route(fatigue=9999)["fatigue"]["minutes"], 300)
        cache.clear()
        ends = timezone.now() + timedelta(minutes=90, seconds=5)
        self.fatigue.return_value = EsiResponse(
            0, data={"jump_fatigue_expire_date": ends.isoformat()}
        )
        body = self._route()
        self.assertEqual(body["fatigue"], {"minutes": 90, "source": "eve"})
        self.assertEqual(body["plans"][1]["key"], "leave_later")

    def test_fatigue_runs_out_before_leaving(self):
        now = timezone.now()
        later = (now + timedelta(hours=2)).strftime("%H:%M")
        body = self._route(fatigue=60, leaving=later)
        self.assertNotIn(
            "leave_later", [plan["key"] for plan in body["plans"]]
        )

    def test_losses(self):
        self._ship_types()
        EveAlliance.objects.create(alliance_id=99, name="Hunters", ticker="H")
        EveCorporation.objects.create(corporation_id=77, name="Lone Wolves")
        hunters = [
            {"character_id": 1, "corporation_id": 5, "alliance_id": 99},
            {"character_id": 2, "corporation_id": 5, "alliance_id": 99},
            {"character_id": 3, "corporation_id": 77, "alliance_id": None},
        ]
        self._kill(NAGLFAR, MIDDLE, hunters)
        self._kill(NAGLFAR, MIDDLE, hunters)
        self._kill(11969, MIDDLE, hunters[2:], hour=21)
        self._kill(NAGLFAR, SIDE, [{"character_id": None}])
        self._kill(587, MIDDLE, hunters)
        middle, _ = self._route()["stops"]
        self.assertEqual(middle["capitals_lost"], 2)
        self.assertEqual(middle["cyno_ships_lost"], [0, 0, 0, 0, 0, 1])
        self.assertEqual(middle["killer_count"], 2)
        self.assertEqual(
            [
                (k["name"], k["capitals"], k["force_recons"])
                for k in middle["killers"]
            ],
            [("Hunters", 2, 0), ("Lone Wolves", 0, 1)],
        )
        self.assertEqual(middle["others"][0]["capitals_lost"], 1)

    def test_queries_do_not_grow_with_ships_and_kills(self):
        self._ship_types()
        attackers = [{"character_id": 1, "alliance_id": 99}]
        cache_set("universe:jump:entity-name:v1:99", "Killers", 60)

        def count():
            with CaptureQueriesContext(connection) as queries:
                self._route()
                self._get("ships")
            return len(queries)

        self._kill(NAGLFAR, MIDDLE, attackers)
        count()  # warms the feature and settings caches
        before = count()
        for number in range(5):
            self._asset(RHEA, "Rhea", 1_000_000_000_100 + number)
            self._kill(NAGLFAR, MIDDLE, attackers)
            self._kill(11969, SIDE, attackers)
        self.assertEqual(count(), before)

    def test_someone_elses_character(self):
        other = User.objects.create_user("other")
        response = self._get(
            "route", user=other, ship_type_id=NAGLFAR, character_id=9001
        )
        self.assertEqual(response.status_code, 404)

    def test_trying_a_ship_on(self):
        response = self._get(
            "route",
            ship_type_id=NAGLFAR,
            from_system_id=NEAR,
            to_system_id=GOAL,
        )
        body = response.json()
        self.assertEqual(body["origin"]["system_name"], "Near")
        self.assertFalse(body["stuck"])
        self.assertTrue(body["stops"])

    def test_before_a_destination_is_picked(self):
        response = self._get("route", ship_type_id=NAGLFAR, character_id=9001)
        body = response.json()
        self.assertEqual(body["stops"], [])
        self.assertIsNone(body["problem"])
        self.assertTrue(body["map"])

    def test_unknown_ship_or_system(self):
        self.assertEqual(self._get("route", ship_type_id=587).status_code, 404)
        self.assertEqual(
            self._get(
                "route", ship_type_id=NAGLFAR, to_system_id=1
            ).status_code,
            404,
        )
