"""Signing up for a fleet in one press (#3787): "I'm coming" puts a pilot's
characters in what they flew to their last fleet of this kind, takes sign-ups
before the FC picked ships, and tells those pilots when they do."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from applications.l3arn import L3ARN_CORPORATION_NAME
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter, EveCorporation
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting
from fleets.helpers.cancel_notice import ship_picker_users
from fleets.helpers.coming import notify_waiting
from fleets.models import (
    EveFleetComing,
    EveFleetInstance,
    EveFleetInstanceMember,
    EveFleetInstanceMemberShipSnapshot,
    EveFleetInvite,
    EveFleetInviteWave,
    EveFleetShipVolunteer,
)
from fleets.tests import (
    BASE_URL,
    disconnect_fleet_signals,
    make_test_fleet,
    setup_fleet_reference_data,
)
from notifications.models import NotificationDelivery
from users.helpers import add_user_permission

HURRICANE, SCYTHE, RIFTER, CAPSULE = 24702, 631, 587, 670
GUNS = "720mm Howitzer Artillery II\n" * 3


class FleetComingFixtures(TestCase):
    def setUp(self):
        self.client = Client()
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        super().setUp()
        add_user_permission(self.user, "view_evefleet")
        self.pilot = self._character(1001, "Pilot One")
        self.alt = self._character(1002, "Pilot Two")
        set_primary_character(self.user, self.pilot)
        self.hurricane = self._fit("Hurricane", HURRICANE, GUNS)
        self.scythe = self._fit("Scythe", SCYTHE, "")
        self.doctrine = self._doctrine("Hurricanes")
        self.fc_user = User.objects.create(username="fc")
        self.fleet = make_test_fleet("Fleet", self.fc_user)
        self.fleet.doctrine = self.doctrine
        self.fleet.save()
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}
        self.url = f"{BASE_URL}/{self.fleet.id}/coming"

    def _character(self, character_id, name, user=None):
        return EveCharacter.objects.create(
            character_id=character_id,
            character_name=name,
            user=user or self.user,
        )

    def _fit(self, ship, ship_id, modules, name=None):
        name = name or f"{ship} [FL33T]"
        return EveFitting.objects.create(
            name=name,
            ship_id=ship_id,
            description="",
            eft_format=f"[{ship}, {name}]\n{modules}",
        )

    def _doctrine(self, name):
        doctrine = EveDoctrine.objects.create(
            name=name, type="non_strategic", description=""
        )
        for fitting, role in (
            (self.scythe, "support"),
            (self.hurricane, "primary"),
        ):
            EveDoctrineFitting.objects.create(
                doctrine=doctrine, fitting=fitting, role=role
            )
        return doctrine

    def _flew(self, ships, days_ago, doctrine=None, before_pod=None):
        """A past fleet with these characters: {character_id: hull}."""
        when = timezone.now() - timedelta(days=days_ago)
        past = make_test_fleet("Past", self.fc_user, start=when)
        past.doctrine = doctrine
        past.save()
        instance = EveFleetInstance.objects.create(
            id=9000 + EveFleetInstance.objects.count(),
            eve_fleet=past,
            boss_id=1234,
        )
        for character_id, hull in ships.items():
            member = EveFleetInstanceMember.objects.create(
                eve_fleet_instance=instance,
                character_id=character_id,
                character_name="",
                role="squad_member",
                role_name="Squad Member",
                ship_type_id=hull,
                ship_name="",
                solar_system_id=1,
                solar_system_name="X",
                squad_id=1,
                wing_id=1,
            )
            EveFleetInstanceMember.objects.filter(id=member.id).update(
                join_time=when
            )
            if before_pod:
                EveFleetInstanceMemberShipSnapshot.objects.create(
                    member=member,
                    ship_type_id=before_pod,
                    ship_name="",
                    solar_system_id=1,
                    solar_system_name="X",
                )
        return past

    def _get(self):
        response = self.client.get(self.url, **self.auth)
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

    def _press(self):
        response = self.client.post(self.url, **self.auth)
        self.assertEqual(200, response.status_code, response.content)
        return response.json()

    def _plan(self):
        return {p["character_id"]: p["key"] for p in self._get()["plan"]}

    def _ships(self):
        return dict(
            EveFleetShipVolunteer.objects.filter(
                eve_fleet=self.fleet
            ).values_list("character_id", "fitting_id")
        )

    # --- what one press signs up -----------------------------------------

    def _no_ships(self):
        self.fleet.doctrine = None
        self.fleet.save()


class FleetComingTestCase(FleetComingFixtures):
    def test_a_new_pilot_comes_on_their_main_in_the_main_ship(self):
        body = self._press()

        self.assertEqual({1001: self.hurricane.id}, self._ships())
        self.assertTrue(body["coming"])
        self.assertEqual({f"f:{self.hurricane.id}": 1}, body["counts"])

    def test_every_character_of_the_last_fleet_comes_in_its_ship(self):
        self._flew({1001: HURRICANE}, 9, self.doctrine)
        self._flew({1001: SCYTHE, 1002: HURRICANE}, 5, self.doctrine)

        self.assertTrue(self._get()["plan_same_doctrine"])
        self._press()

        self.assertEqual(
            {1001: self.scythe.id, 1002: self.hurricane.id}, self._ships()
        )

    def test_the_main_is_listed_first_then_by_name(self):
        third = self._character(1003, "A Third Pilot")
        self._flew(
            {
                third.character_id: SCYTHE,
                self.alt.character_id: SCYTHE,
                self.pilot.character_id: HURRICANE,
            },
            days_ago=3,
            doctrine=self.doctrine,
        )

        picks = self._get()["plan"]

        self.assertEqual(
            ["Pilot One", "A Third Pilot", "Pilot Two"],
            [pick["character_name"] for pick in picks],
        )

    def test_the_same_doctrine_beats_a_later_fleet(self):
        self._flew({1001: SCYTHE}, 9, self.doctrine)
        self._flew({1001: HURRICANE, 1002: HURRICANE}, 2)

        self.assertEqual({1001: f"f:{self.scythe.id}"}, self._plan())

    def test_a_fleet_on_another_doctrine_counts_when_there_is_no_other(self):
        self._flew({1002: SCYTHE}, 2)

        body = self._get()

        self.assertEqual(
            [(1002, f"f:{self.scythe.id}")],
            [(p["character_id"], p["key"]) for p in body["plan"]],
        )
        self.assertFalse(body["plan_same_doctrine"])

    def test_a_ship_off_the_list_or_long_ago_is_not_the_last_ship(self):
        self._flew({1002: RIFTER}, 2, self.doctrine)
        self._flew({1002: SCYTHE}, 300, self.doctrine)

        self.assertEqual({1001: f"f:{self.hurricane.id}"}, self._plan())

    def test_a_podded_pilot_flew_the_ship_before_the_pod(self):
        self._flew({1002: CAPSULE}, 2, self.doctrine, before_pod=SCYTHE)

        self.assertEqual({1002: f"f:{self.scythe.id}"}, self._plan())

    def test_the_fit_picked_before_wins_on_a_shared_hull(self):
        other = self._fit("Hurricane", HURRICANE, GUNS, "Hurricane [Arty]")
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine, fitting=other, role="primary"
        )
        past = self._flew({1001: HURRICANE}, 2, self.doctrine)
        EveFleetShipVolunteer.objects.create(
            eve_fleet=past, character_id=1001, fitting=other
        )

        self.assertEqual({1001: f"f:{other.id}"}, self._plan())

    def test_flown_lists_each_ship_once_the_latest_first(self):
        self._flew({1001: SCYTHE}, 9)
        self._flew({1001: HURRICANE}, 5)
        self._flew({1001: HURRICANE}, 2)

        flown = {
            c["character_id"]: c["flown"] for c in self._get()["characters"]
        }

        self.assertEqual(
            [f"f:{self.hurricane.id}", f"f:{self.scythe.id}"], flown[1001]
        )
        self.assertEqual([], flown[1002])

    def test_academy_ships_go_to_academy_pilots_only(self):
        academy = self._fit("Rifter", RIFTER, GUNS)
        EveDoctrineFitting.objects.create(
            doctrine=self.doctrine, fitting=academy, role="secondary"
        )
        self.assertEqual({1001: f"f:{self.hurricane.id}"}, self._plan())

        EveCorporation.objects.create(
            corporation_id=98000001, name=L3ARN_CORPORATION_NAME
        )
        self.pilot.corporation_id = 98000001
        self.pilot.save()

        self.assertEqual({1001: f"f:{academy.id}"}, self._plan())

    def test_a_second_press_changes_nothing(self):
        self._press()
        EveFleetShipVolunteer.objects.update(fitting=self.scythe)

        self._press()

        self.assertEqual({1001: self.scythe.id}, self._ships())

    def test_no_sign_up_once_the_fleet_is_over(self):
        for status in ("cancelled", "complete"):
            self.fleet.status = status
            self.fleet.save()
            response = self.client.post(self.url, **self.auth)
            self.assertEqual(400, response.status_code)
        self.assertEqual({}, self._ships())

    def test_a_pilot_who_may_not_see_the_fleet_is_refused(self):
        self.user.user_permissions.clear()
        for method in ("get", "post", "delete"):
            response = getattr(self.client, method)(self.url, **self.auth)
            self.assertEqual(403, response.status_code, method)
        self.assertEqual({}, self._ships())

    def test_i_cant_make_it_takes_off_every_ship_of_mine_only(self):
        self._flew({1001: SCYTHE, 1002: HURRICANE}, 5, self.doctrine)
        self._press()
        EveFleetShipVolunteer.objects.create(
            eve_fleet=self.fleet, character_id=7, fitting=self.scythe
        )

        body = self.client.delete(self.url, **self.auth).json()

        self.assertFalse(body["coming"])
        self.assertEqual({7: self.scythe.id}, self._ships())

    # --- before the FC picks ships ---------------------------------------

    def test_coming_before_there_are_ships(self):
        self._no_ships()

        body = self._press()
        self._press()

        self.assertTrue(body["coming"])
        self.assertEqual(1, body["waiting_count"])
        self.assertEqual("Pilot One", body["waiting"][0]["character_name"])
        self.assertEqual(1, EveFleetComing.objects.count())
        self.assertEqual([self.user], ship_picker_users(self.fleet))

        body = self.client.delete(self.url, **self.auth).json()
        self.assertFalse(body["coming"])
        self.assertEqual(0, body["waiting_count"])

    def test_hidden_names_keep_the_count(self):
        self._no_ships()
        self._press()
        EveFleetShipVolunteer.objects.create(
            eve_fleet=self.fleet, character_id=7, ship_type_id=RIFTER
        )
        self.fleet.hide_volunteers = True
        self.fleet.save()

        body = self._get()

        self.assertEqual(1, body["waiting_count"])
        self.assertEqual([], body["waiting"])
        self.assertEqual({f"s:{RIFTER}": 1}, body["counts"])

    def test_picking_a_ship_ends_the_wait(self):
        self._no_ships()
        self._press()
        self.fleet.doctrine = self.doctrine
        self.fleet.save()

        self.assertTrue(self._get()["coming"])
        response = self.client.put(
            f"{BASE_URL}/{self.fleet.id}/my-ship-volunteers",
            {
                "selections": [
                    {"character_id": 1001, "fitting_id": self.scythe.id}
                ]
            },
            "application/json",
            **self.auth,
        )

        self.assertEqual(200, response.status_code, response.content)
        self.assertFalse(EveFleetComing.objects.exists())

    def test_the_fc_picking_a_doctrine_queues_one_message(self):
        self._no_ships()
        self._press()
        self.fleet.created_by = self.user
        self.fleet.save()
        add_user_permission(self.user, "add_evefleet")

        with patch("fleets.tasks.notify_ships_picked.apply_async") as queued:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.patch(
                    f"{BASE_URL}/{self.fleet.id}",
                    {"doctrine_id": self.doctrine.id},
                    "application/json",
                    **self.auth,
                )
        self.assertEqual(200, response.status_code, response.content)
        self.assertEqual((self.fleet.id,), queued.call_args.kwargs["args"])

    def test_waiting_pilots_get_one_message_once_there_are_ships(self):
        self._no_ships()
        self._press()
        self.assertEqual(0, notify_waiting(self.fleet))

        self.fleet.doctrine = self.doctrine
        self.fleet.save()

        self.assertEqual(1, notify_waiting(self.fleet))
        self.assertEqual(0, notify_waiting(self.fleet))
        delivery = NotificationDelivery.objects.get(
            notification_type="fleets.ships_picked"
        )
        self.assertEqual(self.user, delivery.user)

    def test_no_message_for_a_cancelled_fleet(self):
        self._no_ships()
        self._press()
        self.fleet.doctrine = self.doctrine
        self.fleet.status = "cancelled"
        self.fleet.save()

        self.assertEqual(0, notify_waiting(self.fleet))

    # --- invited pilots ---------------------------------------------------

    def test_an_invited_pilot_answers_with_the_same_press(self):
        invite = EveFleetInvite.objects.create(
            eve_fleet=self.fleet,
            user=self.user,
            wave=EveFleetInviteWave.objects.create(
                eve_fleet=self.fleet, number=1
            ),
        )
        self._press()
        invite.refresh_from_db()
        self.assertEqual("in", invite.answer)

        self.client.delete(self.url, **self.auth)
        invite.refresh_from_db()
        self.assertEqual("out", invite.answer)

        self._no_ships()
        self._press()
        invite.refresh_from_db()
        self.assertEqual("in", invite.answer)
