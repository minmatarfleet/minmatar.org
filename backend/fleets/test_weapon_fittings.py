"""The catalog's weapon fittings, for the desktop FC Weapon Timer's picker."""

from unittest.mock import patch

from django.core.cache import cache
from django.db.models import F
from django.test import Client

from app.test import TestCase
from capabilities.engine.weapon import extract_primary_weapon
from capabilities.models import SdeSnapshot
from capabilities.services import current_sde
from capabilities.tests.helpers import fixture_eft, store_fixture_snapshot
from eveuniverse.models import EveCategory, EveGroup, EveType
from fittings.models import EveFitting
from fleets.helpers import weapon_fittings
from fleets.test_fleet_roles import GUARDIAN_EFT, GUARDIAN_ID
from fleets.tests import BASE_URL

NAPOC_ID = 17726
BIFROST_ID = 37480
PUNISHER_ID = 597
URL = f"{BASE_URL}/window/weapon-fittings"
COLD_WEAPON_QUERIES = 5
WARM_WEAPON_QUERIES = 3


def hull(type_id, name, group_id, group_name):
    category, _ = EveCategory.objects.get_or_create(
        id=6, defaults={"name": "Ship", "published": True}
    )
    group, _ = EveGroup.objects.get_or_create(
        id=group_id,
        defaults={
            "name": group_name,
            "eve_category": category,
            "published": True,
        },
    )
    EveType.objects.get_or_create(
        id=type_id,
        defaults={"name": name, "eve_group": group, "published": True},
    )


class WeaponFittingsTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        super().setUp()
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}
        hull(NAPOC_ID, "Apocalypse Navy Issue", 27, "Battleship")
        hull(BIFROST_ID, "Bifrost", 1534, "Command Destroyer")
        self.napoc = self._fitting(
            "[FL33T] Navy Apocalypse", NAPOC_ID, "napoc"
        )
        self.bifrost = self._fitting(
            "[FL33T] Bifrost", BIFROST_ID, "mjfg_bifrost"
        )
        # A hull the universe cache has not seen: named from the fit.
        self.punisher = self._fitting(
            "[FL33T] Tackle Punisher", PUNISHER_ID, "tackle_punisher"
        )
        self.guardian = EveFitting.objects.create(
            name="[FL33T] Guardian",
            ship_id=GUARDIAN_ID,
            description="",
            eft_format=GUARDIAN_EFT,
        )

    def _fitting(self, name, ship_id, fixture):
        # A fitting takes its name from its EFT header.
        header, body = fixture_eft(fixture).split("\n", 1)
        hull_name = header[1:].split(",", 1)[0]
        eft = f"[{hull_name}, {name}]\n{body}"
        return EveFitting.objects.create(
            name=name, ship_id=ship_id, description="", eft_format=eft
        )

    def _index(self, **headers):
        response = self.client.get(URL, **self.auth, **headers)
        self.assertEqual(200, response.status_code, response.content)
        return response.json()["fittings"]

    def _weapon(self, fitting_id):
        return self.client.get(f"{URL}/{fitting_id}", **self.auth)

    def test_the_index_lists_fittings_with_a_weapon_by_hull_class(self):
        store_fixture_snapshot()

        rows = self._index()

        # The Guardian has no weapon. No hull class sorts first.
        self.assertEqual(
            [
                (f"f:{self.punisher.id}", "Punisher", ""),
                (f"f:{self.napoc.id}", "Apocalypse Navy Issue", "Battleship"),
                (f"f:{self.bifrost.id}", "Bifrost", "Command Destroyer"),
            ],
            [(r["key"], r["ship_name"], r["ship_group"]) for r in rows],
        )
        napoc = rows[1]
        self.assertEqual(
            {
                "key": f"f:{self.napoc.id}",
                "fitting_id": self.napoc.id,
                "name": "[FL33T] Navy Apocalypse",
                "ship_type_id": NAPOC_ID,
                "ship_name": "Apocalypse Navy Issue",
                "ship_group": "Battleship",
                "weapon_type_id": napoc["weapon_type_id"],
                "weapon_name": "Mega Pulse Laser II",
            },
            napoc,
        )
        self.assertEqual("Rocket Launcher II", rows[2]["weapon_name"])

    def test_fittings_in_one_hull_class_sort_by_name(self):
        store_fixture_snapshot()
        self._fitting("[ALPHA] Navy Apocalypse", NAPOC_ID, "napoc")
        self._fitting("[zulu] Navy Apocalypse", NAPOC_ID, "napoc")

        names = [
            r["name"] for r in self._index() if r["ship_group"] == "Battleship"
        ]

        self.assertEqual(
            [
                "[ALPHA] Navy Apocalypse",
                "[FL33T] Navy Apocalypse",
                "[zulu] Navy Apocalypse",
            ],
            names,
        )

    def test_the_index_needs_a_signed_in_user_and_sends_an_etag(self):
        store_fixture_snapshot()

        self.assertEqual(401, self.client.get(URL).status_code)
        first = self.client.get(URL, **self.auth)
        etag = first["ETag"]
        again = self.client.get(URL, **self.auth, HTTP_IF_NONE_MATCH=etag)

        self.assertEqual(304, again.status_code)
        self.assertEqual(b"", again.content)

    def test_the_index_is_rebuilt_only_when_the_catalog_changes(self):
        store_fixture_snapshot()
        with patch.object(
            weapon_fittings,
            "_build_index",
            wraps=weapon_fittings._build_index,  # pylint: disable=protected-access
        ) as build:
            self.assertEqual(3, len(self._index()))
            self.assertEqual(3, len(self._index()))
            self.assertEqual(1, build.call_count)

            # A fitting is edited: its guns come off.
            self.napoc.eft_format = self.guardian.eft_format.replace(
                "[FL33T] Guardian", "[FL33T] Navy Apocalypse"
            )
            self.napoc.save()
            self.assertEqual(2, len(self._index()))
            self.assertEqual(2, build.call_count)

            # One is added, one is deleted.
            self._fitting(
                "[FL33T] Another Bifrost", BIFROST_ID, "mjfg_bifrost"
            )
            self.assertEqual(3, len(self._index()))
            self.bifrost.delete()
            keys = [r["key"] for r in self._index()]
            self.assertNotIn(f"f:{self.bifrost.id}", keys)
            self.assertEqual(4, build.call_count)

    def test_a_warm_read_never_loads_the_static_data(self):
        store_fixture_snapshot()
        with patch(
            "capabilities.services.current_sde", wraps=current_sde
        ) as load:
            self.assertEqual(3, len(self._index()))
            self.assertEqual(200, self._weapon(self.napoc.id).status_code)
            self.assertEqual(2, load.call_count)

            # Read again (the timer's next catalog read, or another
            # worker): from the cache, checked against the build number
            # alone, without loading the static data.
            self.assertEqual(3, len(self._index()))
            self.assertEqual(200, self._weapon(self.napoc.id).status_code)
            self.assertEqual(2, load.call_count)

            # A new static data build: both are worked out again.
            SdeSnapshot.objects.filter(is_current=True).update(
                build=F("build") + 1
            )
            self.assertEqual(3, len(self._index()))
            self.assertEqual(200, self._weapon(self.napoc.id).status_code)
            self.assertEqual(4, load.call_count)

    def test_no_fittings_before_static_data_is_loaded(self):
        self.assertEqual([], self._index())
        self.assertEqual(404, self._weapon(self.napoc.id).status_code)

    def test_one_fittings_weapon_is_a_fleet_window_weapon(self):
        store_fixture_snapshot()

        response = self._weapon(self.napoc.id)

        self.assertEqual(200, response.status_code, response.content)
        weapon = response.json()
        expected = extract_primary_weapon(current_sde(), self.napoc.eft_format)
        self.assertEqual(
            {
                "key": f"f:{self.napoc.id}",
                "ship_name": "Apocalypse Navy Issue",
                "ship_type_id": NAPOC_ID,
                "role": "",
                **expected,
            },
            weapon,
        )
        self.assertEqual("Mega Pulse Laser II", weapon["name"])
        # Eight lasers: the desktop draws eight gun slots.
        self.assertEqual(8, weapon["count"])
        self.assertGreater(len(weapon["charges"]), 1)
        # A hull the universe cache has not seen is named from the fit.
        punisher = self._weapon(self.punisher.id).json()
        self.assertEqual("Punisher", punisher["ship_name"])

    def test_no_weapon_for_a_gunless_missing_or_deleted_fitting(self):
        store_fixture_snapshot()

        self.assertEqual(404, self._weapon(self.guardian.id).status_code)
        self.assertEqual(404, self._weapon(999_999).status_code)
        self.bifrost.delete()
        self.assertEqual(404, self._weapon(self.bifrost.id).status_code)
        self.assertEqual(
            401, self.client.get(f"{URL}/{self.napoc.id}").status_code
        )

    def test_one_fittings_weapon_is_cached_until_the_fitting_changes(self):
        store_fixture_snapshot()
        with patch(
            "capabilities.engine.weapon.extract_primary_weapon",
            wraps=extract_primary_weapon,
        ) as extract:
            first = self._weapon(self.napoc.id)
            again = self._weapon(self.napoc.id)
            self.assertEqual(first.json(), again.json())
            self.assertEqual(1, extract.call_count)
            # A gunless fitting is remembered as having none.
            self._weapon(self.guardian.id)
            self._weapon(self.guardian.id)
            self.assertEqual(2, extract.call_count)

            unchanged = self.client.get(
                f"{URL}/{self.napoc.id}",
                **self.auth,
                HTTP_IF_NONE_MATCH=first["ETag"],
            )
            self.assertEqual(304, unchanged.status_code)

            # The fitting is refitted with rockets.
            self.napoc.eft_format = self.bifrost.eft_format.replace(
                "[FL33T] Bifrost", "[FL33T] Navy Apocalypse"
            )
            self.napoc.save()
            changed = self._weapon(self.napoc.id)
            self.assertEqual("Rocket Launcher II", changed.json()["name"])
            self.assertEqual(3, extract.call_count)

    def test_a_weapon_cached_before_gun_counts_is_rebuilt(self):
        store_fixture_snapshot()
        self.napoc.refresh_from_db()
        stamp = [
            current_sde().build,
            weapon_fittings._iso(  # pylint: disable=protected-access
                self.napoc.updated_at
            ),
        ]
        # Cached by a release whose weapons had no gun count, under the
        # unversioned key it used.
        old_key = f"fleets:window:weapon_fitting:{self.napoc.id}"
        cache.set(
            old_key,
            {
                "stamp": stamp,
                "data": {"key": f"f:{self.napoc.id}", "name": "Old"},
            },
            60,
        )
        self.assertNotEqual(
            old_key,
            weapon_fittings._weapon_key(  # pylint: disable=protected-access
                self.napoc.id
            ),
        )

        weapon = self._weapon(self.napoc.id).json()

        self.assertEqual("Mega Pulse Laser II", weapon["name"])
        self.assertEqual(8, weapon["count"])

    def test_one_fittings_weapon_reads_a_fixed_number_of_queries(self):
        store_fixture_snapshot()
        # Load the static data into this process and the signed-in user once.
        self._weapon(self.napoc.id)

        # Cold cache: the sign-in, the fitting, the static data's build for
        # the stamp, the build again as it is loaded, and the hull's name.
        cache.clear()
        with self.assertNumQueries(COLD_WEAPON_QUERIES):
            self.assertEqual(200, self._weapon(self.napoc.id).status_code)

        # Warm cache: the sign-in, the fitting and the build; the static
        # data and the hull are not read.
        with self.assertNumQueries(WARM_WEAPON_QUERIES):
            self.assertEqual(200, self._weapon(self.napoc.id).status_code)

    def test_the_index_reads_a_fixed_number_of_queries(self):
        store_fixture_snapshot()
        # Load the static data into this process and the signed-in user once.
        self._index()

        # Cold cache: the sign-in, the static data's build, the catalog's
        # stamp, the build again as it is loaded, the fittings and their
        # hulls.
        cache.clear()
        with self.assertNumQueries(6):
            self.assertEqual(3, len(self._index()))

        # Two more fittings on another hull and an existing one: still one
        # read for the fittings and one for the hulls, none per fitting.
        hull(17738, "Machariel", 27, "Battleship")
        self._fitting("[FL33T] Machariel", 17738, "napoc")
        self._fitting("[FL33T] Second Bifrost", BIFROST_ID, "mjfg_bifrost")
        cache.clear()
        with self.assertNumQueries(6):
            self.assertEqual(5, len(self._index()))

        # Warm cache: only the sign-in, the build and the catalog's stamp.
        with self.assertNumQueries(3):
            self.assertEqual(5, len(self._index()))
