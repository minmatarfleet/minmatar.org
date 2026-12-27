"""Buyback Settings editor: permissions, writes, audit."""

from django.contrib.auth.models import Permission, User
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from app.test import TestCase
from app.testing import auth_headers
from audit.models import AuditEntry
from buyback.endpoints.manage.common import coordinator_rows
from buyback.helpers.auth import is_buyback_coordinator
from buyback.tests.helpers import ensure_type
from buyback.models import BuybackAcceptedItem, EveBuybackSettings
from eveonline.models import EveCharacter, EveLocation, EvePlayer

BASE = "/api/buyback/manage"


class ManageTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.manager = User.objects.create(username="bb_manager")
        self.manager.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="buyback",
                codename="change_evebuybacksettings",
            )
        )
        self.location = EveLocation.objects.create(
            location_id=42,
            location_name="Buyback Hub",
            short_name="BBH",
            solar_system_id=1,
            solar_system_name="Somewhere",
        )
        self.veldspar = ensure_type(
            type_id=1230,
            name="Veldspar",
            group_id=450,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )

    def _call(self, method, path, user, data=None):
        return getattr(self.client, method)(
            f"{BASE}{path}",
            data=data,
            content_type="application/json",
            **auth_headers(user),
        )


class BuybackManageTestCase(ManageTestCase):
    def test_plain_pilot_is_refused(self):
        for method, path, body in (
            ("get", "/settings", {}),
            ("patch", "/settings", {}),
            ("post", "/items", {"type_id": 1, "category": "ore"}),
            ("patch", "/items/1230", {}),
            ("delete", "/items/1230", {}),
            ("get", "/types?q=ve", {}),
        ):
            with self.subTest(method=method, path=path):
                response = self._call(method, path, self.user, body)
                self.assertEqual(response.status_code, 403)
        self.assertEqual(AuditEntry.objects.count(), 0)

    def test_rates_and_location_are_saved_and_logged(self):
        response = self._call(
            "patch",
            "/settings",
            self.manager,
            {"demand_jita_buy": 0.95, "location_id": 42},
        )
        self.assertEqual(response.status_code, 200)
        settings = EveBuybackSettings.load()
        self.assertEqual(settings.demand_jita_buy, 0.95)
        self.assertEqual(settings.location_id, 42)
        # The stored rate rules follow the editable rates.
        self.assertEqual(settings.rate_rules["demand_jita_buy"], 0.95)
        entry = AuditEntry.objects.get()
        self.assertEqual(entry.user, self.manager)

    def test_rate_outside_range_is_rejected(self):
        response = self._call(
            "patch", "/settings", self.manager, {"ore_refine": 1.5}
        )
        self.assertEqual(response.status_code, 422)

    def test_accepted_item_lifecycle(self):
        added = self._call(
            "post",
            "/items",
            self.manager,
            {"type_id": 1230, "category": "ore"},
        )
        self.assertEqual(added.status_code, 200)
        bad = self._call(
            "post",
            "/items",
            self.manager,
            {"type_id": 1230, "category": "nope"},
        )
        self.assertEqual(bad.status_code, 400)
        off = self._call(
            "patch", "/items/1230", self.manager, {"active": False}
        )
        self.assertFalse(off.json()["active"])
        listing = self._call("get", "/settings", self.manager).json()
        self.assertEqual(listing["items"][0]["name"], "Veldspar")
        gone = self._call("delete", "/items/1230", self.manager)
        self.assertEqual(gone.status_code, 200)
        self.assertFalse(BuybackAcceptedItem.objects.exists())

    def test_type_search(self):
        found = self._call("get", "/types?q=veld", self.manager)
        self.assertEqual(found.json(), [{"type_id": 1230, "name": "Veldspar"}])

    def test_items_show_what_they_pay_now(self):
        settings = EveBuybackSettings.load()
        settings.demand_jita_buy = 1.0
        settings.surplus_jita_buy = 0.9
        settings.location = self.location
        settings.save()
        scordite = ensure_type(
            type_id=1228,
            name="Scordite",
            group_id=460,
            group_name="Scordite",
            category_id=25,
            category_name="Asteroid",
        )
        BuybackAcceptedItem.objects.create(
            eve_type=self.veldspar,
            category="ore",
            demand_status=BuybackAcceptedItem.DemandStatus.HIGH,
        )
        BuybackAcceptedItem.objects.create(eve_type=scordite, category="ore")
        BuybackAcceptedItem.objects.filter(eve_type=scordite).update(
            active=False
        )
        body = self._call("get", "/settings", self.manager).json()
        self.assertEqual(body["location_name"], "Buyback Hub")
        items = {item["name"]: item for item in body["items"]}
        self.assertEqual(items["Veldspar"]["pays_rate"], 1.0)
        self.assertEqual(items["Veldspar"]["demand_label"], "High")
        self.assertEqual(items["Veldspar"]["category_label"], "Ore")
        self.assertIsNone(items["Scordite"]["pays_rate"])

        BuybackAcceptedItem.objects.filter(eve_type=scordite).update(
            active=True
        )
        body = self._call("get", "/settings", self.manager).json()
        items = {item["name"]: item for item in body["items"]}
        self.assertEqual(items["Scordite"]["pays_rate"], 0.9)

    def test_new_item_category_comes_from_its_group(self):
        tritanium = ensure_type(
            type_id=2393,
            name="Bacteria",
            group_id=1042,
            group_name="Basic Commodities - Tier 1",
            category_id=43,
            category_name="Planetary Commodities",
        )
        rifter = ensure_type(
            type_id=587,
            name="Rifter",
            group_id=25,
            group_name="Frigate",
            category_id=6,
            category_name="Ship",
        )
        ore = self._call("post", "/items", self.manager, {"type_id": 1230})
        self.assertEqual(ore.status_code, 200, ore.content)
        self.assertEqual(ore.json()["category"], "ore")
        p1 = self._call(
            "post", "/items", self.manager, {"type_id": tritanium.id}
        )
        self.assertEqual(p1.json()["category"], "p1")
        glacial = ensure_type(
            type_id=28434,
            name="Compressed Glacial Mass",
            group_id=465,
            group_name="Ice",
            category_id=25,
            category_name="Asteroid",
        )
        ice = self._call(
            "post", "/items", self.manager, {"type_id": glacial.id}
        )
        self.assertEqual(ice.json()["category"], "ice")
        ship = self._call(
            "post", "/items", self.manager, {"type_id": rifter.id}
        )
        self.assertEqual(ship.status_code, 400)
        self.assertIn("pick its category", ship.json()["detail"])
        picked = self._call(
            "post",
            "/items",
            self.manager,
            {"type_id": rifter.id, "category": "p4"},
        )
        self.assertEqual(picked.json()["category"], "p4")


class StationsAndCoordinatorsTestCase(ManageTestCase):
    def setUp(self):
        super().setUp()
        self.rens = self._place(43, "Rens")
        self.hek = self._place(44, "Hek")
        settings = EveBuybackSettings.load()
        settings.location = self.location
        settings.save()
        settings.extra_locations.set([self.rens])
        settings.coordinators.clear()

    def _place(self, number, name):
        return EveLocation.objects.create(
            location_id=number,
            location_name=f"{name} IV - Trade Hub",
            short_name=name,
            solar_system_id=number,
            solar_system_name=name,
        )

    def _pilot(self, number, name):
        user = User.objects.create(username=f"discord-{number}")
        main = EveCharacter.objects.create(
            character_id=number, character_name=name, user=user
        )
        EvePlayer.objects.create(
            user=user, nickname=name, primary_character=main
        )
        return user

    def _patch(self, body, status=200):
        response = self._call("patch", "/settings", self.manager, body)
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def _stations(self, body):
        return [(row["short_name"], row["main"]) for row in body["stations"]]

    def test_stations_are_listed_main_first(self):
        body = self._call("get", "/settings", self.manager).json()
        self.assertEqual(
            [("BBH", True), ("Rens", False)], self._stations(body)
        )

    def test_a_station_is_added_once_and_logged(self):
        body = self._patch({"add_location_id": 44})
        self.assertEqual(
            [("BBH", True), ("Hek", False), ("Rens", False)],
            self._stations(body),
        )
        [change] = AuditEntry.objects.get().changes
        self.assertEqual("further stations", change["label"])
        self.assertEqual("Rens IV - Trade Hub", change["old_text"])
        self.assertEqual(
            "Hek IV - Trade Hub, Rens IV - Trade Hub", change["new_text"]
        )
        self._patch({"add_location_id": 44})
        self._patch({"add_location_id": 42})
        self.assertEqual(1, AuditEntry.objects.count())

    def test_a_station_is_removed(self):
        body = self._patch({"remove_location_id": 43})
        self.assertEqual([("BBH", True)], self._stations(body))

    def test_the_main_station_is_not_removed(self):
        self._patch({"remove_location_id": 42}, status=400)
        self.assertEqual(42, EveBuybackSettings.load().location_id)
        self.assertEqual(0, AuditEntry.objects.count())

    def test_making_another_station_main_keeps_the_old_one(self):
        body = self._patch({"location_id": 43})
        self.assertEqual(
            [("Rens", True), ("BBH", False)], self._stations(body)
        )

    def test_a_station_removed_since_is_not_made_main(self):
        self._patch({"location_id": 44}, status=400)
        self.assertEqual(
            [self.location, self.rens],
            EveBuybackSettings.load().accepted_locations(),
        )

    def test_the_first_station_is_the_main_one(self):
        settings = EveBuybackSettings.load()
        settings.location = None
        settings.save()
        settings.extra_locations.clear()
        body = self._patch({"add_location_id": 44})
        self.assertEqual([("Hek", True)], self._stations(body))

    def test_an_unknown_station_changes_nothing(self):
        self._patch({"add_location_id": 999, "ore_refine": 0.5}, status=404)
        self.assertNotEqual(0.5, EveBuybackSettings.load().ore_refine)
        self.assertEqual(0, AuditEntry.objects.count())

    def test_a_coordinator_is_added_by_any_of_their_characters(self):
        pilot = self._pilot(900, "Tovi Karsk")
        EveCharacter.objects.create(
            character_id=901, character_name="Tovi Alt", user=pilot
        )
        body = self._patch({"add_coordinator_character_id": 901})
        self.assertEqual(
            [
                {
                    "user_id": pilot.pk,
                    "character_id": 900,
                    "name": "Tovi Karsk",
                }
            ],
            body["coordinators"],
        )
        self.assertTrue(is_buyback_coordinator(pilot))
        [change] = AuditEntry.objects.get().changes
        self.assertEqual("Tovi Karsk", change["new_text"])
        self._patch({"add_coordinator_character_id": 900})
        self.assertEqual(1, AuditEntry.objects.count())

    def test_a_removed_coordinator_loses_the_sales(self):
        pilot = self._pilot(900, "Tovi Karsk")
        EveBuybackSettings.load().coordinators.add(pilot)
        body = self._patch({"remove_coordinator_user_id": pilot.pk})
        self.assertEqual([], body["coordinators"])
        self.assertFalse(is_buyback_coordinator(pilot))
        self._patch({"remove_coordinator_user_id": pilot.pk})
        self.assertEqual(1, AuditEntry.objects.count())

    def test_a_pilot_who_never_signed_in_is_refused(self):
        EveCharacter.objects.create(character_id=902, character_name="Nobody")
        self._patch({"add_coordinator_character_id": 902}, status=404)
        self.assertEqual(0, AuditEntry.objects.count())

    def test_more_coordinators_take_no_more_queries(self):
        settings = EveBuybackSettings.load()
        settings.coordinators.add(self._pilot(910, "Pilot 910"))
        with CaptureQueriesContext(connection) as one:
            coordinator_rows(settings)
        for number in range(911, 915):
            settings.coordinators.add(self._pilot(number, f"Pilot {number}"))
        with CaptureQueriesContext(connection) as many:
            self.assertEqual(5, len(coordinator_rows(settings)))
        self.assertEqual(len(one), len(many))
