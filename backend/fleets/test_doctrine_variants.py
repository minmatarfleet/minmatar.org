"""The Navy or Open variant a fleet flies: picked when it is scheduled, said
in the ping and the in-game message, and who picks again after a switch
(docs/fittings.md, "Navy and Open")."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from app.testing import auth_headers
from eveonline.models import EveLocation
from fittings.models import EveDoctrine, EveDoctrineFitting
from fittings.variant_fixtures import make_typhoons
from fleets.endpoints.helpers import make_fleet_response
from fleets.helpers.composition import fleet_composition
from fleets.helpers.private_fleets import target_progress
from fleets.models import (
    EveFleet,
    EveFleetAudience,
    EveFleetFitting,
    EveFleetInstance,
    EveFleetShipTarget,
    EveFleetShipVolunteer,
)
from fleets.tests import (
    BASE_URL,
    disconnect_fleet_signals,
    setup_fc,
    setup_fleet_reference_data,
)
from users.helpers import add_user_permission

HOME = 123
AWAY = 456


class FleetVariantTestBase(TestCase):
    def setUp(self):
        super().setUp()
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        self.character_id = setup_fc(self.user)
        add_user_permission(self.user, "view_evefleet")
        self.audience = EveFleetAudience.objects.get(name="Test Audience")
        self.home = EveLocation.objects.get(pk=HOME)
        self.away = EveLocation.objects.create(
            location_id=AWAY,
            location_name="Forward base",
            short_name="Forward base",
            solar_system_id=235,
            solar_system_name="Away",
            fleets_active=True,
        )
        self.doctrine, self.fits = make_typhoons(
            default_variants={str(HOME): "navy"}
        )
        self.doctrine.locations.set([self.home, self.away])
        self.plain, _ = make_typhoons(name="Assfrigs", navy_variant=False)
        self.client = Client()

    def send(self, method, path, body=None):
        response = getattr(self.client, method)(
            f"{BASE_URL}{path}",
            body,
            content_type="application/json",
            **auth_headers(self.user),
        )
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

    def schedule(self, **fields):
        body = self.send(
            "post",
            "",
            {
                "type": "non_strategic",
                "description": "",
                "start_time": (timezone.now() + timedelta(days=1)).isoformat(),
                "doctrine_id": self.doctrine.pk,
                "audience_id": self.audience.pk,
                "location_id": HOME,
                **fields,
            },
        )
        return EveFleet.objects.get(pk=body["id"]), body

    def change(self, fleet, **fields):
        body = self.send("patch", f"/{fleet.pk}", fields)
        return EveFleet.objects.get(pk=fleet.pk), body

    def sign_up(self, fleet, hull, character_id=None):
        return EveFleetShipVolunteer.objects.create(
            eve_fleet=fleet,
            character_id=character_id or self.character_id,
            character_name="Mr FC",
            fitting=self.fits[hull],
        )

    def add_back(self, fleet, hull):
        """The FC adds this ship to the fleet itself."""
        EveFleetFitting.objects.create(
            eve_fleet=fleet,
            fitting=self.fits[hull],
            ship_id=self.fits[hull].ship_id,
            role="support",
        )

    def hulls(self, fleet):
        return {entry.ship_name for entry in fleet_composition(fleet)}


class SchedulingTests(FleetVariantTestBase):
    def test_it_starts_on_the_default_of_its_location(self):
        fleet, body = self.schedule()
        self.assertEqual("navy", body["doctrine_variant"])
        self.assertEqual("navy", fleet.variant)
        fleet, body = self.schedule(location_id=AWAY)
        self.assertEqual("open", body["doctrine_variant"])

    def test_the_fc_can_pick_the_other(self):
        fleet, body = self.schedule(doctrine_variant="open")
        self.assertEqual("open", body["doctrine_variant"])
        self.assertEqual("open", fleet.variant)

    def test_a_doctrine_without_a_navy_variant_gives_none(self):
        fleet, body = self.schedule(
            doctrine_id=self.plain.pk, doctrine_variant="navy"
        )
        self.assertIsNone(body["doctrine_variant"])
        self.assertEqual("", fleet.doctrine_variant)
        self.assertEqual(8, len(self.hulls(fleet)))

    def test_no_doctrine_gives_none(self):
        _, body = self.schedule(doctrine_id=None, doctrine_variant="navy")
        self.assertIsNone(body["doctrine_variant"])

    def test_an_unknown_variant_is_refused(self):
        fleet, _ = self.schedule()
        response = self.client.patch(
            f"{BASE_URL}/{fleet.pk}",
            {"doctrine_variant": "pirate"},
            content_type="application/json",
            **auth_headers(self.user),
        )
        self.assertEqual(422, response.status_code)

    def test_a_copy_keeps_the_fleets_own(self):
        fleet, _ = self.schedule(doctrine_variant="open")
        body = self.send(
            "post",
            f"/{fleet.pk}/copy",
            {"start_time": (timezone.now() + timedelta(days=8)).isoformat()},
        )
        self.assertEqual("open", body["doctrine_variant"])


class ShipsToPickTests(FleetVariantTestBase):
    def test_only_the_variants_ships_can_be_picked(self):
        navy, _ = self.schedule()
        open_, _ = self.schedule(doctrine_variant="open")
        self.assertEqual(
            {"Typhoon", "Typhoon Fleet Issue", "Augoror", "Exequror"}
            | {"Maller"},
            self.hulls(navy),
        )
        self.assertEqual(
            {"Typhoon", "Typhoon Fleet Issue", "Nestor", "Exequror"}
            | {"Guardian", "Devoter", "Maller"},
            self.hulls(open_),
        )

    def test_a_ship_the_fc_added_stays(self):
        fleet, _ = self.schedule()
        self.add_back(fleet, "Guardian")
        self.assertIn("Guardian", self.hulls(fleet))

    def test_a_fleet_from_before_the_switch_keeps_every_ship(self):
        fleet, _ = self.schedule(doctrine_id=self.plain.pk)
        EveDoctrine.objects.filter(pk=self.plain.pk).update(navy_variant=True)
        fleet = EveFleet.objects.get(pk=fleet.pk)
        self.assertIsNone(fleet.variant)
        self.assertEqual(8, len(self.hulls(fleet)))

    def test_switching_the_navy_variant_off_leaves_the_open_ships(self):
        fleet, _ = self.schedule()
        EveDoctrine.objects.filter(pk=self.doctrine.pk).update(
            navy_variant=False
        )
        fleet = EveFleet.objects.get(pk=fleet.pk)
        self.assertIsNone(fleet.variant)
        self.assertEqual(7, len(self.hulls(fleet)))


class SwitchingTests(FleetVariantTestBase):
    def volunteers(self, fleet):
        return {
            row["fitting_name"].removeprefix("[FL33T] "): row["pick_again"]
            for row in self.send("get", f"/{fleet.pk}/ship-volunteers")
        }

    def test_a_pilot_whose_ship_is_gone_picks_again(self):
        fleet, _ = self.schedule()
        self.sign_up(fleet, "Augoror")
        self.sign_up(fleet, "Typhoon", 99)
        self.assertEqual(
            {"Augoror": False, "Typhoon": False}, self.volunteers(fleet)
        )
        fleet, body = self.change(fleet, doctrine_variant="open")
        self.assertEqual("open", body["doctrine_variant"])
        self.assertEqual(
            {"Augoror": True, "Typhoon": False}, self.volunteers(fleet)
        )
        # Switching back gives the ship back.
        self.change(fleet, doctrine_variant="navy")
        self.assertFalse(self.volunteers(fleet)["Augoror"])

    def test_a_pilot_who_picks_again_holds_no_seat(self):
        fleet, _ = self.schedule()
        self.sign_up(fleet, "Augoror")
        EveFleetShipTarget.objects.create(
            eve_fleet=fleet, name="Logi", target=3, ship_type_ids=[625]
        )
        self.assertEqual(1, target_progress(fleet)[0]["have"])
        fleet, _ = self.change(fleet, doctrine_variant="open")
        self.assertEqual(0, target_progress(fleet)[0]["have"])

    def test_a_ship_the_fc_added_back_is_no_reason_to_pick_again(self):
        fleet, _ = self.schedule(doctrine_variant="open")
        self.sign_up(fleet, "Augoror")
        self.add_back(fleet, "Augoror")
        self.assertFalse(self.volunteers(fleet)["Augoror"])

    def test_picking_another_ship_clears_it(self):
        fleet, _ = self.schedule(doctrine_variant="open")
        self.sign_up(fleet, "Augoror")
        rows = self.send(
            "put",
            f"/{fleet.pk}/my-ship-volunteers",
            {
                "selections": [
                    {
                        "character_id": self.character_id,
                        "fitting_id": self.fits["Guardian"].pk,
                    }
                ]
            },
        )
        self.assertEqual([False], [row["pick_again"] for row in rows])

    def test_moving_the_fleet_or_its_default_leaves_the_variant(self):
        fleet, _ = self.schedule()
        fleet, _ = self.change(fleet, location_id=AWAY)
        self.assertEqual("navy", fleet.variant)
        EveDoctrine.objects.filter(pk=self.doctrine.pk).update(
            default_variants={str(HOME): "open", str(AWAY): "open"}
        )
        fleet, _ = self.change(
            fleet, doctrine_id=self.doctrine.pk, description="Form up"
        )
        self.assertEqual("navy", fleet.variant)

    def test_another_doctrine_starts_on_its_own_default(self):
        fleet, _ = self.schedule(doctrine_id=self.plain.pk)
        fleet, _ = self.change(fleet, doctrine_id=self.doctrine.pk)
        self.assertEqual("navy", fleet.variant)
        fleet, _ = self.change(fleet, doctrine_id=self.plain.pk)
        self.assertEqual("", fleet.doctrine_variant)
        fleet, _ = self.change(fleet, doctrine_id=None)
        self.assertEqual("", fleet.doctrine_variant)


class SayingItTests(FleetVariantTestBase):
    def description(self, ping):
        return ping["embeds"][0]["description"]

    def motd(self, fleet):
        return EveFleetInstance(eve_fleet=fleet, id=1).build_motd()

    def test_the_ping_and_the_in_game_message_say_it(self):
        fleet, _ = self.schedule(type="strategic")
        text = self.description(fleet.start_ping().payload)
        self.assertIn(
            "**DOCTRINE**: TYPHOONS\n"
            "**VARIANT**: NAVY, TECH 1 AND NAVY ONLY\n",
            text,
        )
        self.assertIn("Navy, Tech 1 and navy only", self.motd(fleet))
        fleet, _ = self.change(fleet, doctrine_variant="open")
        text = self.description(fleet.start_ping().payload)
        self.assertIn("**VARIANT**: OPEN, TECH 2 LOGI\n", text)
        self.assertIn("Open, Tech 2 logi", self.motd(fleet))

    def test_a_fleet_without_one_says_nothing(self):
        fleet, _ = self.schedule(doctrine_id=self.plain.pk)
        text = self.description(fleet.start_ping().payload)
        self.assertNotIn("VARIANT", text)
        self.assertNotIn("DOCTRINE", text)
        self.assertNotIn("Variant", self.motd(fleet))

    def test_the_preview_says_what_the_ping_will(self):
        body = {
            "type": "strategic",
            "audience_id": self.audience.pk,
            "location_id": HOME,
            "doctrine_id": self.doctrine.pk,
        }
        text = self.description(
            self.send("post", "/ping-preview", body)["payload"]
        )
        self.assertIn("**VARIANT**: NAVY, TECH 1 AND NAVY ONLY", text)
        text = self.description(
            self.send(
                "post", "/ping-preview", {**body, "doctrine_variant": "open"}
            )["payload"]
        )
        self.assertIn("**VARIANT**: OPEN, TECH 2 LOGI", text)

    def test_every_fleet_response_carries_it(self):
        fleet, _ = self.schedule()
        self.assertEqual(
            "navy", self.send("get", f"/{fleet.pk}")["doctrine_variant"]
        )
        self.assertEqual(
            "navy", make_fleet_response(fleet)["doctrine_variant"]
        )


class BreakingTheFleetVariantTests(FleetVariantTestBase):
    def pick(self, fleet, hull):
        return self.client.put(
            f"{BASE_URL}/{fleet.pk}/my-ship-volunteers",
            {
                "selections": [
                    {
                        "character_id": self.character_id,
                        "fitting_id": self.fits[hull].pk,
                    }
                ]
            },
            content_type="application/json",
            **auth_headers(self.user),
        )

    def test_only_who_may_edit_the_fleet_switches_it(self):
        fleet, _ = self.schedule()
        member = User.objects.create(username="member")
        add_user_permission(member, "view_evefleet")
        url = f"{BASE_URL}/{fleet.pk}"
        body = {"doctrine_variant": "open"}
        for headers, status in (({}, 401), (auth_headers(member), 403)):
            response = self.client.patch(
                url, body, content_type="application/json", **headers
            )
            self.assertEqual(status, response.status_code, response.content)
        fleet = EveFleet.objects.get(pk=fleet.pk)
        self.assertEqual("navy", fleet.variant)

    def test_an_unknown_variant_schedules_nothing(self):
        for path, value in (("", "pirate"), ("/ping-preview", "NAVY")):
            response = self.client.post(
                f"{BASE_URL}{path}",
                {
                    "type": "strategic",
                    "description": "",
                    "start_time": timezone.now().isoformat(),
                    "doctrine_id": self.doctrine.pk,
                    "audience_id": self.audience.pk,
                    "location_id": HOME,
                    "doctrine_variant": value,
                },
                content_type="application/json",
                **auth_headers(self.user),
            )
            self.assertEqual(422, response.status_code, response.content)
        self.assertEqual(0, EveFleet.objects.count())

    def test_a_ship_the_variant_leaves_out_cannot_be_picked(self):
        fleet, _ = self.schedule()
        response = self.pick(fleet, "Guardian")
        self.assertEqual(400, response.status_code, response.content)
        self.assertEqual(0, EveFleetShipVolunteer.objects.count())

    def test_turned_off_after_scheduling_it_is_said_nowhere(self):
        fleet, _ = self.schedule(type="strategic")
        EveDoctrine.objects.filter(pk=self.doctrine.pk).update(
            navy_variant=False
        )
        fleet, body = self.change(
            EveFleet.objects.get(pk=fleet.pk), doctrine_variant="navy"
        )
        self.assertIsNone(body["doctrine_variant"])
        ping = fleet.start_ping().payload["embeds"][0]["description"]
        self.assertNotIn("VARIANT", ping)
        motd = EveFleetInstance(eve_fleet=fleet, id=1).build_motd()
        self.assertNotIn("Tech 1 and navy only", motd)

    def test_a_fit_in_both_lists_shows_once_with_that_lists_role(self):
        rows = EveDoctrineFitting.objects.filter(
            doctrine=self.doctrine, fitting=self.fits["Typhoon"]
        )
        rows.update(variant="open")
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine,
            fitting=self.fits["Typhoon"],
            role="support",
            variant="navy",
        )
        self.doctrine.locations.clear()
        fleet, body = self.schedule(location_id=AWAY)
        self.assertEqual("open", body["doctrine_variant"])
        for variant, role in (("open", "primary"), ("navy", "support")):
            fleet, _ = self.change(fleet, doctrine_variant=variant)
            self.assertEqual(
                [role],
                [
                    entry.role
                    for entry in fleet_composition(fleet)
                    if entry.ship_name == "Typhoon"
                ],
            )
