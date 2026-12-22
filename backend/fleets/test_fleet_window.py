"""The desktop fleet window: FC summary, member view, roster privacy, caching."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from app.testing import make_token
from capabilities.services import current_sde
from capabilities.tests.helpers import fixture_eft, store_fixture_snapshot
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting
from fleets.helpers import fleet_window
from fleets.models import (
    EveFleetFitting,
    EveFleetInstance,
    EveFleetInstanceMember,
    EveFleetShipVolunteer,
)
from fleets.test_fleet_roles import (
    DAMNATION_EFT,
    DAMNATION_ID,
    DEVOTER_EFT,
    DEVOTER_ID,
    GUARDIAN_EFT,
    GUARDIAN_ID,
)
from fleets.tests import (
    BASE_URL,
    disconnect_fleet_signals,
    make_test_fleet,
    setup_fleet_reference_data,
)
from eveuniverse.models import EveCategory, EveGroup, EveType
from groups.helpers.feature_access import clear_feature_cache
from srp.models import (
    EveFleetShipReimbursement,
    ShipReimbursementProgram,
    ShipReimbursementProgramAmount,
)
from users.helpers import add_user_permission

RIFTER_ID = 587
NAPOC_ID = 17726
# A warm read of the FC Weapon Timer's weapons: the fleet, the FC check,
# the static data build and the composition (to stamp the fits).
WARM_WEAPONS_QUERIES = 11
BIFROST_ID = 37480
PUNISHER_ID = 597
CAPSULE_ID = 670
AMAMAKE, HEK = 30002537, 30002053
FC_CHARACTER = 5000


def no_kills(fleet):
    return {
        "fleet_id": fleet.id,
        "tracked": True,
        "killmails": [],
        "isk_destroyed": 0,
        "isk_lost": 0,
        "ships_destroyed": 0,
        "pods_destroyed": 0,
        "ships_lost": 0,
        "pods_lost": 0,
    }


def cover_with_srp(type_id, name, amount=100_000_000):
    category, _ = EveCategory.objects.get_or_create(
        id=6, defaults={"name": "Ship", "published": True}
    )
    group, _ = EveGroup.objects.get_or_create(
        id=832,
        defaults={
            "name": "Logistics",
            "eve_category": category,
            "published": True,
        },
    )
    eve_type, _ = EveType.objects.get_or_create(
        id=type_id,
        defaults={"name": name, "eve_group": group, "published": True},
    )
    program = ShipReimbursementProgram.objects.create(eve_type=eve_type)
    ShipReimbursementProgramAmount.objects.create(
        program=program, srp_value=amount
    )


def loss_row(killmail_id, character_id, minutes_ago=2, outcome="loss"):
    return {
        "killmail_id": killmail_id,
        "killmail_time": (
            timezone.now() - timedelta(minutes=minutes_ago)
        ).isoformat(),
        "outcome": outcome,
        "solar_system_id": AMAMAKE,
        "solar_system_name": "Amamake",
        "victim_ship_type_id": GUARDIAN_ID,
        "victim_ship_name": "Guardian",
        "victim_character_id": character_id,
        "victim_character_name": f"Pilot {character_id}",
        "isk_value": 250_000_000,
        "fleet_pilots": 4,
        "is_capsule": False,
    }


@patch("fleets.helpers.fleet_window.fleet_kill_report", no_kills)
class FleetWindowTestCase(TestCase):
    def setUp(self):
        cache.clear()
        clear_feature_cache()
        self.client = Client()
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        super().setUp()
        add_user_permission(self.user, "view_evefleet")
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}
        EveCharacter.objects.create(
            character_id=1001, character_name="Pilot One", user=self.user
        )

        self.fc_user = User.objects.create(username="fc")
        add_user_permission(self.fc_user, "view_evefleet")
        set_primary_character(
            self.fc_user,
            EveCharacter.objects.create(
                character_id=FC_CHARACTER,
                character_name="The FC",
                user=self.fc_user,
            ),
        )
        self.fc_auth = {
            "HTTP_AUTHORIZATION": f"Bearer {make_token(self.fc_user)}"
        }

        self.doctrine = EveDoctrine.objects.create(
            name="Armor Damnations", type="non_strategic", description=""
        )
        self.damnation = self._fit("Damnation", DAMNATION_ID, DAMNATION_EFT)
        self.guardian = self._fit("Guardian", GUARDIAN_ID, GUARDIAN_EFT)
        self.devoter = self._fit("Devoter", DEVOTER_ID, DEVOTER_EFT)
        self.fleet = make_test_fleet("Roam", self.fc_user)
        self.fleet.doctrine = self.doctrine
        self.fleet.save()

    def _fit(self, name, ship_id, eft):
        fitting = EveFitting.objects.create(
            name=name, ship_id=ship_id, description="", eft_format=eft
        )
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine, fitting=fitting, role="primary"
        )
        return fitting

    def _start(self, **fields):
        self.instance = EveFleetInstance.objects.create(
            id=900,
            eve_fleet=self.fleet,
            boss_id=FC_CHARACTER,
            last_updated=timezone.now(),
            **fields,
        )

    def _member(
        self, character_id, ship_id, system=AMAMAKE, docked=False, left=False
    ):
        member = EveFleetInstanceMember.objects.create(
            eve_fleet_instance=self.instance,
            character_id=character_id,
            character_name=f"Pilot {character_id}",
            ship_type_id=ship_id,
            ship_name=f"Ship {ship_id}",
            solar_system_id=system,
            solar_system_name="Amamake" if system == AMAMAKE else "Hek",
            station_id=60000001 if docked else None,
            squad_id=1,
            wing_id=1,
            join_time=timezone.now(),
        )
        if left:
            EveFleetInstanceMember.objects.filter(pk=member.pk).update(
                updated_at=timezone.now() - timedelta(hours=1)
            )

    def _volunteer(self, character_id, fitting):
        EveFleetShipVolunteer.objects.create(
            eve_fleet=self.fleet,
            character_id=character_id,
            character_name=f"Pilot {character_id}",
            fitting=fitting,
        )

    def _live_fleet(self):
        self._start()
        self._member(FC_CHARACTER, DAMNATION_ID)
        self._member(1001, GUARDIAN_ID)
        self._member(3001, RIFTER_ID)
        self._member(3002, CAPSULE_ID)
        self._member(3003, DAMNATION_ID, system=HEK)
        self._member(3004, DAMNATION_ID, docked=True)
        self._member(3005, DAMNATION_ID, left=True)
        self._volunteer(1001, self.guardian)
        self._volunteer(3006, self.guardian)

    def _window(self, auth=None, **headers):
        response = self.client.get(
            f"{BASE_URL}/{self.fleet.id}/window",
            **(auth or self.auth),
            **headers,
        )
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

    def _weapons(self, auth=None):
        response = self.client.get(
            f"{BASE_URL}/{self.fleet.id}/window/weapons",
            **(auth or self.auth),
        )
        self.assertEqual(200, response.status_code, response.content)
        return response.json()["weapons"]

    def _current(self, auth=None):
        response = self.client.get(
            f"{BASE_URL}/window/current", **(auth or self.auth)
        )
        self.assertEqual(200, response.status_code, response.content)
        return response.json()["window"]

    def test_fc_gets_the_summary_and_the_roster(self):
        self._live_fleet()

        body = self._window(self.fc_auth)

        self.assertEqual("fc", body["mode"])
        self.assertTrue(body["fleet"]["live"])
        self.assertEqual("Armor Damnations", body["fleet"]["title"])
        self.assertEqual("The FC", body["fleet"]["fc_name"])
        self.assertEqual("Amamake", body["fleet"]["fc_system_name"])
        # 3005 left an hour ago.
        self.assertEqual(6, body["counts"]["in_fleet"])
        self.assertEqual(5, body["counts"]["with_fc"])
        ships = {
            s["ship_name"]: (s["flying"], s["signed_up"])
            for s in body["ships"]
        }
        self.assertEqual(
            {"Damnation": (3, 0), "Guardian": (1, 2), "Devoter": (0, 0)},
            ships,
        )
        self.assertEqual(
            {"Damnation": "Links", "Guardian": "Logi", "Devoter": "Cyno"},
            {s["ship_name"]: s["role_label"] for s in body["ships"]},
        )
        self.assertEqual(
            {"logi": True, "links": True, "cyno": False},
            {r["role"]: r["covered"] for r in body["roles"]},
        )
        self.assertEqual(
            [("ship", 1, "Guardian"), ("role", 1, "cyno")],
            [(n["kind"], n["count"], n["label"]) for n in body["needs"]],
        )
        self.assertEqual(6, len(body["pilots"]))
        self.assertEqual(
            {
                "capsule": ["Pilot 3002"],
                "off_doctrine": ["Pilot 3001"],
                "docked": ["Pilot 3004"],
                "away": ["Pilot 3003"],
                # Signed up for a Guardian, never joined.
                "not_in_fleet": ["Pilot 3006"],
            },
            {a["reason"]: a["names"] for a in body["attention"]},
        )

    def _fit_as(self, name, ship_id, eft, role):
        fitting = EveFitting.objects.create(
            name=name, ship_id=ship_id, description="", eft_format=eft
        )
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine, fitting=fitting, role=role
        )
        return fitting

    def test_the_weapon_is_the_mainline_fit_with_guns(self):
        store_fixture_snapshot()
        # The Damnation, Devoter and Guardian sort first and have no guns.
        napoc = self._fit_as(
            "Navy Apocalypse", NAPOC_ID, fixture_eft("napoc"), "primary"
        )
        self._live_fleet()

        weapons = self._weapons(self.fc_auth)

        self.assertEqual(1, len(weapons))
        weapon = weapons[0]
        # The fit it is on, named as the window's ships name it.
        ship = next(
            s
            for s in self._window(self.fc_auth)["ships"]
            if s["ship_type_id"] == NAPOC_ID
        )
        self.assertEqual(f"f:{napoc.id}", weapon["key"])
        self.assertEqual(
            (ship["key"], ship["ship_name"], ship["role"]),
            (weapon["key"], weapon["ship_name"], weapon["role"]),
        )
        self.assertEqual(NAPOC_ID, weapon["ship_type_id"])
        self.assertEqual("Mega Pulse Laser II", weapon["name"])
        # Every online laser: the desktop's rack draws one slot each.
        self.assertEqual(8, weapon["count"])
        self.assertEqual(0.0, weapon["reload_s"])
        self.assertGreater(weapon["cycle_s"], 0)
        self.assertEqual(
            [
                "Conflagration L",
                "Scorch L",
                "Imperial Navy Multifrequency L",
                "Imperial Navy Standard L",
            ],
            [c["name"] for c in weapon["charges"]],
        )
        scorch = weapon["charges"][1]
        self.assertEqual(["em", "thermal"], scorch["damage_types"])
        self.assertGreater(scorch["optimal_km"], 50)
        self.assertGreater(scorch["falloff_km"], 0)
        # The FC Weapon Timer is the FC's: a pilot in the same fleet may not
        # read it.
        response = self.client.get(
            f"{BASE_URL}/{self.fleet.id}/window/weapons", **self.auth
        )
        self.assertEqual(403, response.status_code)

    def test_every_fit_with_a_weapon_is_listed_mainline_first(self):
        store_fixture_snapshot()
        # The composition lists doctrine fits by role, then the fleet's own.
        bifrost = self._fit_as(
            "Bifrost", BIFROST_ID, fixture_eft("mjfg_bifrost"), "support"
        )
        punisher = self._fit_as(
            "Punisher",
            PUNISHER_ID,
            fixture_eft("tackle_punisher"),
            "secondary",
        )
        own = EveFleetFitting.objects.create(
            eve_fleet=self.fleet,
            name="FC's Navy Apocalypse",
            ship_id=NAPOC_ID,
            eft_format=fixture_eft("napoc"),
            role="primary",
        )

        weapons = self._weapons(self.fc_auth)

        # Mainline first, though the composition lists it last; the rest
        # in the composition's order. The gunless fits are left out.
        self.assertEqual(
            [
                (f"m:{own.id}", NAPOC_ID, "primary"),
                (f"f:{punisher.id}", PUNISHER_ID, "secondary"),
                (f"f:{bifrost.id}", BIFROST_ID, "support"),
            ],
            [(w["key"], w["ship_type_id"], w["role"]) for w in weapons],
        )
        self.assertEqual(
            ["Mega Pulse Laser II", "Rocket Launcher II"],
            [weapons[0]["name"], weapons[2]["name"]],
        )
        for weapon in weapons:
            self.assertTrue(weapon["ship_name"])
            self.assertTrue(weapon["charges"])

    def test_the_mainline_fit_with_the_most_guns_comes_first(self):
        store_fixture_snapshot()
        # A mainline logi with one token gun sorts before the damage ship
        # by name, as a doctrine's Zarmazd does before its battleship.
        napoc = fixture_eft("napoc")
        gun = next(
            line
            for line in napoc.splitlines()
            if "Mega Pulse Laser II" in line
        )
        guns = sum(1 for line in napoc.splitlines() if line == gun)
        self.assertGreater(guns, 1)
        token = "[Apocalypse Navy Issue, A One Gun Logi]\n\n\n\n" + gun
        token += "\n\n\nScorch L x10\n"
        logi = self._fit_as("A One Gun Logi", NAPOC_ID, token, "primary")
        damage = self._fit_as("Navy Apocalypse", NAPOC_ID, napoc, "primary")

        weapons = self._weapons(self.fc_auth)

        self.assertEqual(
            [f"f:{damage.id}", f"f:{logi.id}"], [w["key"] for w in weapons]
        )
        self.assertEqual([guns, 1], [w["count"] for w in weapons])

    def test_a_launcher_doctrine_reports_missile_range(self):
        store_fixture_snapshot()
        self._fit_as(
            "Bifrost", BIFROST_ID, fixture_eft("mjfg_bifrost"), "primary"
        )

        weapon = self._weapons(self.fc_auth)[0]

        self.assertEqual("Rocket Launcher II", weapon["name"])
        self.assertEqual(10.0, weapon["reload_s"])
        rocket = weapon["charges"][0]
        self.assertEqual(0.0, rocket["falloff_km"])
        # 1875 m/s for 2 s unskilled is 3.75 km; skills stretch both.
        self.assertGreater(rocket["optimal_km"], 3.75)
        self.assertEqual(1, len(rocket["damage_types"]))

    def test_artillery_reloads_in_ten_seconds(self):
        store_fixture_snapshot()
        self._fit_as("Maelstrom", 24694, fixture_eft("maelstrom"), "primary")

        weapon = self._weapons(self.fc_auth)[0]

        self.assertEqual("1400mm Howitzer Artillery II", weapon["name"])
        self.assertEqual(28.92, weapon["cycle_s"])
        self.assertEqual(10.0, weapon["reload_s"])
        quake, tremor = weapon["charges"]
        self.assertEqual(
            ("Quake L", 15.0, 43.8),
            (quake["name"], quake["optimal_km"], quake["falloff_km"]),
        )
        self.assertEqual(
            ("Tremor L", 108.0, 43.8),
            (tremor["name"], tremor["optimal_km"], tremor["falloff_km"]),
        )
        self.assertEqual(["explosive", "kinetic"], quake["damage_types"])

    def test_changing_the_doctrine_mid_fleet_changes_the_weapons(self):
        store_fixture_snapshot()
        self._fit_as(
            "Navy Apocalypse", NAPOC_ID, fixture_eft("napoc"), "primary"
        )
        self._live_fleet()
        first = self._weapons(self.fc_auth)
        self.assertEqual(["Mega Pulse Laser II"], [w["name"] for w in first])

        # The FC swaps the fleet to another doctrine on the site.
        other = EveDoctrine.objects.create(
            name="Bifrosts", type="skirmish", description=""
        )
        bifrost = EveFitting.objects.create(
            name="Bifrost",
            ship_id=BIFROST_ID,
            description="",
            eft_format=fixture_eft("mjfg_bifrost"),
        )
        EveDoctrineFitting.objects.create(
            doctrine=other, fitting=bifrost, role="primary"
        )
        self.fleet.doctrine = other
        self.fleet.save()

        weapons = self._weapons(self.fc_auth)

        self.assertEqual(
            [(f"f:{bifrost.id}", "Rocket Launcher II")],
            [(w["key"], w["name"]) for w in weapons],
        )

    def test_no_weapons_when_no_fit_has_one(self):
        store_fixture_snapshot()

        self.assertEqual([], self._weapons(self.fc_auth))

    def test_no_weapons_without_a_doctrine(self):
        store_fixture_snapshot()
        self.fleet.doctrine = None
        self.fleet.save()

        self.assertEqual([], self._weapons(self.fc_auth))

    def test_no_weapons_before_static_data_is_loaded(self):
        self._fit_as(
            "Navy Apocalypse", NAPOC_ID, fixture_eft("napoc"), "primary"
        )

        self.assertEqual([], self._weapons(self.fc_auth))

    def test_the_fleet_window_poll_never_loads_the_static_data(self):
        store_fixture_snapshot()
        self._fit_as(
            "Navy Apocalypse", NAPOC_ID, fixture_eft("napoc"), "primary"
        )
        self._live_fleet()
        cache.clear()

        # Neither the FC's poll nor a pilot's reads a weapon or loads the
        # static data: only the FC Weapon Timer's own read does.
        with patch(
            "capabilities.services.current_sde", wraps=current_sde
        ) as load, patch.object(
            fleet_window,
            "_weapons",
            wraps=fleet_window._weapons,  # pylint: disable=protected-access
        ) as weapons:
            fc = self._window(self.fc_auth)
            member = self._window()
        self.assertEqual(("fc", "member"), (fc["mode"], member["mode"]))
        self.assertNotIn("weapons", fc)
        self.assertNotIn("weapons", member)
        self.assertEqual(0, load.call_count)
        self.assertEqual(0, weapons.call_count)

    def test_weapons_are_worked_out_once_and_read_from_the_cache(self):
        store_fixture_snapshot()
        napoc = self._fit_as(
            "Navy Apocalypse", NAPOC_ID, fixture_eft("napoc"), "primary"
        )
        self._live_fleet()
        cache.clear()
        real = fleet_window._weapons  # pylint: disable=protected-access

        with patch.object(
            fleet_window, "_weapons", wraps=real
        ) as weapons, patch(
            "capabilities.services.current_sde", wraps=current_sde
        ) as load:
            self.assertEqual(1, len(self._weapons(self.fc_auth)))
            self.assertEqual((1, 1), (weapons.call_count, load.call_count))
            # Read again (another worker, or the FC turning the timer off
            # and on): from the cache, without loading the static data.
            found = self._weapons(self.fc_auth)
            self.assertEqual((1, 1), (weapons.call_count, load.call_count))
            self.assertEqual(1, len(found))

            # Editing the fit shows on the next read.
            napoc.eft_format = fixture_eft("mjfg_bifrost")
            napoc.save()
            found = self._weapons(self.fc_auth)
            self.assertEqual(2, weapons.call_count)
            self.assertEqual("Rocket Launcher II", found[0]["name"])

        # A warm read is a fixed number of queries, however many fits.
        self._weapons(self.fc_auth)
        with self.assertNumQueries(WARM_WEAPONS_QUERIES):
            self._weapons(self.fc_auth)
        self._fit_as("Maelstrom", 24694, fixture_eft("maelstrom"), "primary")
        self._weapons(self.fc_auth)
        with self.assertNumQueries(WARM_WEAPONS_QUERIES):
            self._weapons(self.fc_auth)

    def test_only_the_fc_reads_the_weapons(self):
        self._live_fleet()
        url = f"{BASE_URL}/{self.fleet.id}/window/weapons"

        self.assertEqual(403, self.client.get(url, **self.auth).status_code)
        self.assertEqual(
            404,
            self.client.get(
                f"{BASE_URL}/999999/window/weapons", **self.fc_auth
            ).status_code,
        )
        # No static data yet: an empty list, not an error.
        self.assertEqual([], self._weapons(self.fc_auth))

    def test_the_in_game_boss_reads_the_weapons_of_another_fcs_fleet(self):
        self._live_fleet()
        self.instance.boss_id = 1001
        self.instance.save()

        self.assertEqual([], self._weapons(self.auth))
        self.assertEqual("fc", self._window()["mode"])

    def test_the_weapons_fc_check_does_not_build_the_fleet_window(self):
        self._live_fleet()
        with patch.object(fleet_window, "_build_shared") as build:
            self.assertEqual([], self._weapons(self.fc_auth))
        self.assertEqual(0, build.call_count)

    def test_nobody_reads_the_weapons_of_a_fleet_closed_to_them(self):
        """In fleet and its boss, but the fleet isn't theirs to open."""
        self._live_fleet()
        self.instance.boss_id = 1001
        self.instance.save()
        url = f"{BASE_URL}/{self.fleet.id}/window/weapons"

        with patch(
            "fleets.endpoints.fleet.get_fleet_window_weapons"
            "._fleet_authorized",
            return_value=False,
        ):
            self.assertEqual(
                403, self.client.get(url, **self.auth).status_code
            )
        self.assertEqual(401, self.client.get(url).status_code)

    def test_the_weapons_answer_304_until_a_fit_is_edited(self):
        store_fixture_snapshot()
        napoc = self._fit_as(
            "Navy Apocalypse", NAPOC_ID, fixture_eft("napoc"), "primary"
        )
        self._live_fleet()
        url = f"{BASE_URL}/{self.fleet.id}/window/weapons"
        etag = self.client.get(url, **self.fc_auth)["ETag"]

        again = self.client.get(url, HTTP_IF_NONE_MATCH=etag, **self.fc_auth)
        self.assertEqual((304, b""), (again.status_code, again.content))

        napoc.eft_format = fixture_eft("mjfg_bifrost")
        napoc.save()
        edited = self.client.get(url, HTTP_IF_NONE_MATCH=etag, **self.fc_auth)
        self.assertEqual(200, edited.status_code)
        self.assertNotEqual(etag, edited["ETag"])

    def test_editing_a_fit_changes_its_rev_on_the_next_poll(self):
        """The Weapon Timer reads the weapons again when a ship's rev moves."""
        napoc = self._fit_as(
            "Navy Apocalypse", NAPOC_ID, fixture_eft("napoc"), "primary"
        )
        self._live_fleet()

        def revs():
            return {
                ship["key"]: ship["fit_rev"]
                for ship in self._window(self.fc_auth)["ships"]
            }

        before = revs()
        self.assertEqual(16, len(before[f"f:{napoc.id}"]))
        self.assertEqual(before, revs())

        napoc.eft_format = fixture_eft("mjfg_bifrost")
        napoc.save()
        # The FC's client polls the fleet about every 30 seconds.
        self.instance.last_updated = timezone.now()
        self.instance.save()

        after = revs()
        self.assertNotEqual(
            before.pop(f"f:{napoc.id}"), after.pop(f"f:{napoc.id}")
        )
        self.assertEqual(before, after)

    def test_a_member_sees_their_ship_but_never_the_roster(self):
        self._live_fleet()

        body = self._window()

        self.assertEqual("member", body["mode"])
        self.assertEqual([], body["pilots"])
        self.assertEqual([], body["attention"])
        self.assertEqual(6, body["counts"]["in_fleet"])
        (me,) = body["me"]["characters"]
        self.assertEqual(1001, me["character_id"])
        self.assertTrue(me["doctrine"])
        self.assertEqual(
            {"1001": f"f:{self.guardian.id}"}, body["me"]["ship_volunteers"]
        )

    def test_only_managers_read_the_member_list(self):
        self._live_fleet()
        url = f"{BASE_URL}/{self.fleet.id}/members"

        self.assertEqual(403, self.client.get(url, **self.auth).status_code)
        self.assertEqual(200, self.client.get(url, **self.fc_auth).status_code)

    def test_a_pending_fleet_counts_sign_ups(self):
        self._volunteer(1001, self.devoter)

        body = self._window()

        self.assertEqual("viewer", body["mode"])
        self.assertFalse(body["fleet"]["live"])
        self.assertEqual([], body["needs"])
        self.assertEqual(
            {"logi": False, "links": False, "cyno": True},
            {r["role"]: r["covered"] for r in body["roles"]},
        )

    def test_current_finds_the_fleet_you_are_in(self):
        self.assertIsNone(self._current())

        self._live_fleet()
        cache.clear()

        self.assertEqual(self.fleet.id, self._current()["fleet"]["id"])
        self.assertEqual("fc", self._current(self.fc_auth)["mode"])

    def test_current_drops_a_pilot_who_left(self):
        self._start()
        self._member(1001, GUARDIAN_ID, left=True)

        self.assertIsNone(self._current())

    def test_fc_keeps_the_after_action_once_the_fleet_closes(self):
        self._live_fleet()
        EveFleetInstance.objects.filter(pk=self.instance.pk).update(
            start_time=timezone.now() - timedelta(hours=2),
            end_time=timezone.now() - timedelta(minutes=5),
        )
        cache.clear()

        self.assertIsNone(self._current())
        body = self._current(self.fc_auth)
        self.assertFalse(body["fleet"]["live"])
        self.assertEqual(7, body["after_action"]["pilots"])
        self.assertGreater(body["after_action"]["duration_seconds"], 6000)
        self.assertEqual([], body["pilots"])

    def test_a_recent_loss_shows_once_with_its_srp_state(self):
        self._live_fleet()
        report = no_kills(self.fleet)
        report["killmails"] = [
            {
                "killmail_id": 77,
                "killmail_time": (
                    timezone.now() - timedelta(minutes=2)
                ).isoformat(),
                "outcome": "loss",
                "solar_system_id": AMAMAKE,
                "solar_system_name": "Amamake",
                "victim_ship_type_id": GUARDIAN_ID,
                "victim_ship_name": "Guardian",
                "victim_character_id": 1001,
                "isk_value": 250_000_000,
                "is_capsule": False,
            }
        ]
        with patch(
            "fleets.helpers.fleet_window.fleet_kill_report",
            lambda fleet: report,
        ):
            body = self._window()

        loss = body["me"]["last_loss"]
        self.assertEqual(77, loss["killmail_id"])
        self.assertFalse(loss["srp_filed"])
        # No SRP program for the Guardian: the card offers no File SRP.
        self.assertFalse(loss["srp_covered"])

    def test_a_recent_loss_on_a_covered_hull_offers_srp(self):
        cover_with_srp(GUARDIAN_ID, "Guardian")
        self._live_fleet()
        report = no_kills(self.fleet)
        report["killmails"] = [loss_row(77, 1001)]
        with patch(
            "fleets.helpers.fleet_window.fleet_kill_report",
            lambda fleet: report,
        ):
            body = self._window()

        self.assertTrue(body["me"]["last_loss"]["srp_covered"])

    def test_unchanged_window_answers_304(self):
        self._live_fleet()
        response = self.client.get(
            f"{BASE_URL}/{self.fleet.id}/window", **self.auth
        )
        etag = response["ETag"]

        again = self.client.get(
            f"{BASE_URL}/{self.fleet.id}/window",
            HTTP_IF_NONE_MATCH=etag,
            **self.auth,
        )

        self.assertEqual(304, again.status_code)
        self.assertEqual(b"", again.content)

    def test_viewers_share_one_build_until_the_fleet_changes(self):
        self._live_fleet()
        with patch.object(
            fleet_window,
            "_build_shared",
            wraps=fleet_window._build_shared,  # pylint: disable=protected-access
        ) as build:
            self._window()
            self._window(self.fc_auth)
            self.assertEqual(1, build.call_count)

            # The poller stamps the instance: the next read rebuilds.
            EveFleetInstance.objects.filter(pk=self.instance.pk).update(
                last_updated=timezone.now() + timedelta(seconds=30)
            )
            self._window()
            self.assertEqual(2, build.call_count)

    def test_a_ship_sign_up_shows_at_once(self):
        self._live_fleet()
        self._window()

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.put(
                f"{BASE_URL}/{self.fleet.id}/my-ship-volunteers",
                {
                    "selections": [
                        {"character_id": 1001, "fitting_id": self.devoter.id}
                    ]
                },
                "application/json",
                **self.auth,
            )
        self.assertEqual(200, response.status_code, response.content)

        ships = {
            s["ship_name"]: s["signed_up"] for s in self._window()["ships"]
        }
        self.assertEqual(1, ships["Devoter"])
        self.assertEqual(1, ships["Guardian"])

    def test_only_the_fc_gets_the_kill_feed(self):
        self._live_fleet()
        report = no_kills(self.fleet)
        report["killmails"] = [
            loss_row(78, 9999, minutes_ago=1, outcome="kill"),
            loss_row(77, 1001),
        ]
        report["ships_destroyed"], report["ships_lost"] = 1, 1
        with patch(
            "fleets.helpers.fleet_window.fleet_kill_report",
            lambda fleet: report,
        ):
            fc = self._window(self.fc_auth)
            member = self._window()

        self.assertEqual(
            [(78, "kill"), (77, "loss")],
            [(r["killmail_id"], r["outcome"]) for r in fc["feed"]],
        )
        self.assertEqual("Pilot 9999", fc["feed"][0]["victim_name"])
        self.assertEqual([], member["feed"])

    def test_a_pilot_flying_an_alt_is_not_missing(self):
        EveCharacter.objects.create(
            character_id=1002, character_name="Pilot Alt", user=self.user
        )
        self._start()
        self._member(FC_CHARACTER, DAMNATION_ID)
        self._member(1001, GUARDIAN_ID)
        self._volunteer(1002, self.guardian)

        body = self._window(self.fc_auth)

        self.assertNotIn(
            "not_in_fleet", [a["reason"] for a in body["attention"]]
        )

    def _mine(self, auth=None):
        response = self.client.get(
            f"{BASE_URL}/window/mine", **(auth or self.auth)
        )
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

    def test_recent_lists_fleets_flown_with_srp_owed(self):
        cover_with_srp(GUARDIAN_ID, "Guardian")
        self._live_fleet()
        EveFleetInstance.objects.filter(pk=self.instance.pk).update(
            end_time=timezone.now()
        )
        report = no_kills(self.fleet)
        report["killmails"] = [loss_row(77, 1001), loss_row(79, 1001)]
        report["ships_lost"] = 2
        EveFleetShipReimbursement.objects.create(
            fleet=self.fleet,
            external_killmail_link="https://zkillboard.com/kill/79/",
            status="approved",
            killmail_id=79,
            character_id=1001,
            character_name="Pilot One",
            primary_character_id=1001,
            primary_character_name="Pilot One",
            amount=42_000_000,
            ship_name="Guardian",
            ship_type_id=GUARDIAN_ID,
        )
        with patch(
            "fleets.helpers.my_fleets.fleet_kill_report",
            lambda fleet: report,
        ):
            body = self._mine()

        (row,) = body["fleets"]
        self.assertEqual(self.fleet.id, row["fleet_id"])
        self.assertEqual("Armor Damnations", row["title"])
        self.assertFalse(row["live"])
        self.assertFalse(row["was_fc"])
        self.assertEqual(
            {77: ("none", 0), 79: ("approved", 42_000_000)},
            {
                loss["killmail_id"]: (loss["srp_status"], loss["srp_amount"])
                for loss in row["my_losses"]
            },
        )
        self.assertEqual(1, body["srp_owed"])
        self.assertTrue(all(loss["srp_covered"] for loss in row["my_losses"]))

    def test_recent_does_not_owe_srp_for_hulls_srp_does_not_cover(self):
        self._live_fleet()
        EveFleetInstance.objects.filter(pk=self.instance.pk).update(
            end_time=timezone.now()
        )
        report = no_kills(self.fleet)
        report["killmails"] = [loss_row(77, 1001)]
        report["ships_lost"] = 1
        with patch(
            "fleets.helpers.my_fleets.fleet_kill_report",
            lambda fleet: report,
        ):
            body = self._mine()

        ((loss,),) = [row["my_losses"] for row in body["fleets"]]
        self.assertEqual("none", loss["srp_status"])
        self.assertFalse(loss["srp_covered"])
        self.assertEqual(0, body["srp_owed"])

    def test_recent_does_not_owe_srp_after_seven_days(self):
        cover_with_srp(GUARDIAN_ID, "Guardian")
        self._live_fleet()
        EveFleetInstance.objects.filter(pk=self.instance.pk).update(
            end_time=timezone.now()
        )
        old = loss_row(77, 1001)
        old["killmail_time"] = (
            timezone.now() - timedelta(days=8)
        ).isoformat()
        report = no_kills(self.fleet)
        report["killmails"] = [old]
        with patch(
            "fleets.helpers.my_fleets.fleet_kill_report",
            lambda fleet: report,
        ):
            body = self._mine()

        self.assertFalse(body["fleets"][0]["my_losses"][0]["srp_covered"])
        self.assertEqual(0, body["srp_owed"])

    def test_recent_is_empty_for_someone_who_never_flew(self):
        body = self._mine()

        self.assertEqual([], body["fleets"])
        self.assertEqual(0, body["srp_owed"])

    def test_signups_name_the_fit_for_upcoming_fleets(self):
        self._volunteer(1001, self.guardian)
        self._volunteer(3006, self.guardian)

        (signup,) = self._mine()["signups"]

        self.assertEqual(self.fleet.id, signup["fleet_id"])
        self.assertEqual(1001, signup["character_id"])
        self.assertIn("Guardian", signup["fit_name"])
        self.assertEqual(GUARDIAN_ID, signup["ship_type_id"])
