"""Edge cases of "I'm coming" (#3787), written from the spec."""

from unittest.mock import patch

from app.testing import make_token
from fittings.models import EveDoctrineFitting
from fleets import test_fleet_coming as base
from fleets.helpers.coming import notify_waiting
from fleets.helpers.private_fleets import sit_out
from fleets.models import (
    EveFleetComing,
    EveFleetFitting,
    EveFleetInvite,
    EveFleetInviteWave,
    EveFleetShipVolunteer,
)
from fleets.tests import BASE_URL
from notifications.models import NotificationDelivery
from tribes.tests.publishing_fixtures import make_user
from users.helpers import add_user_permission


class FleetComingEdgeTestCase(base.FleetComingFixtures):
    def _other(self, name, perms=("view_evefleet",), **kwargs):
        user = make_user(name, perms=perms, **kwargs)
        return user, {"HTTP_AUTHORIZATION": f"Bearer {make_token(user)}"}

    def _dms(self):
        return NotificationDelivery.objects.filter(
            notification_type="fleets.ships_picked"
        )

    def _pick_doctrine(self):
        self.fleet.doctrine = self.doctrine
        self.fleet.save()

    def test_signed_out_and_private_fleet_outsider_are_refused(self):
        for method in ("get", "post", "delete"):
            response = getattr(self.client, method)(self.url)
            self.assertEqual(401, response.status_code, method)
        self.fleet.invite_only = True
        self.fleet.save()
        for method in ("get", "post", "delete"):
            response = getattr(self.client, method)(self.url, **self.auth)
            self.assertEqual(404, response.status_code, method)
        self.assertEqual({}, self._ships())
        self.assertFalse(EveFleetComing.objects.exists())

    def test_a_user_with_no_character_signs_nothing_up(self):
        bare = base.User.objects.create_user(username="bare")
        add_user_permission(bare, "view_evefleet")
        auth = {"HTTP_AUTHORIZATION": f"Bearer {make_token(bare)}"}
        self.client.raise_request_exception = False

        for doctrine in (self.doctrine, None):
            self.fleet.doctrine = doctrine
            self.fleet.save()
            response = self.client.post(self.url, **auth)
            self.assertLess(response.status_code, 500, response.content)
            if response.status_code == 200:
                self.assertFalse(response.json()["coming"], response.json())
        self.assertEqual({}, self._ships())
        self.assertFalse(EveFleetComing.objects.exists())

    def test_alts_count_once_and_one_dm_after_back_out_and_again(self):
        self._no_ships()
        self._press()
        self.client.delete(self.url, **self.auth)
        self._press()
        body = self._press()

        self.assertEqual(1, body["waiting_count"])
        self.assertEqual(1, EveFleetComing.objects.count())
        self._pick_doctrine()
        notify_waiting(self.fleet)
        notify_waiting(self.fleet)
        self.assertEqual(1, self._dms().count())

    def test_no_dm_for_who_backed_out_or_already_has_a_ship(self):
        self._no_ships()
        self._press()
        _, quitter_auth = self._other("quitter")
        _, picker_auth = self._other("picker")
        self.client.post(self.url, **quitter_auth)
        self.client.delete(self.url, **quitter_auth)
        self.client.post(self.url, **picker_auth)
        self._pick_doctrine()
        # The picker presses again now that there are ships.
        self.client.post(self.url, **picker_auth)

        self.assertEqual(1, notify_waiting(self.fleet))
        self.assertEqual([self.user], [d.user for d in self._dms()])

    def test_the_fc_adding_a_ship_queues_the_message_in_two_minutes(self):
        self._no_ships()
        self._press()
        self.fleet.created_by = self.user
        self.fleet.save()
        add_user_permission(self.user, "add_evefleet")

        with patch("fleets.tasks.notify_ships_picked.apply_async") as queued:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    f"{BASE_URL}/{self.fleet.id}/fittings",
                    {"fitting_id": self.scythe.id},
                    "application/json",
                    **self.auth,
                )
        self.assertLess(response.status_code, 300, response.content)
        self.assertTrue(queued.called, "no message queued")
        self.assertEqual(120, queued.call_args.kwargs.get("countdown"))

    def test_back_out_then_press_again_restores_the_same_ships(self):
        self._flew({1001: base.SCYTHE, 1002: base.HURRICANE}, 5, self.doctrine)
        self._press()
        first = self._ships()
        self.client.delete(self.url, **self.auth)
        self.client.delete(self.url, **self.auth)
        self._press()
        self._press()

        self.assertEqual(first, self._ships())
        self.assertEqual(2, EveFleetShipVolunteer.objects.count())

    def test_a_hull_off_the_list_falls_back_to_one_on_it(self):
        self._flew({1001: base.SCYTHE}, 9)
        self._flew({1001: base.RIFTER}, 2, self.doctrine)

        self.assertEqual({1001: f"f:{self.scythe.id}"}, self._plan())
        self.assertFalse(self._get()["plan_same_doctrine"])

    def test_removed_fits_and_a_capsule_alone_are_not_signed_up(self):
        self._flew({1001: base.CAPSULE, 1002: base.SCYTHE}, 2, self.doctrine)
        EveDoctrineFitting.objects.filter(fitting=self.scythe).delete()
        self.scythe.delete()

        self._press()

        self.assertEqual({1001: self.hurricane.id}, self._ships())

    def test_hidden_names_from_another_pilot_but_not_the_fc(self):
        self._no_ships()
        self._press()
        self.fleet.hide_volunteers = True
        self.fleet.save()
        _, viewer = self._other("viewer")

        body = self.client.get(self.url, **viewer).json()
        self.assertEqual(1, body["waiting_count"])
        self.assertEqual([], body["waiting"])
        self.assertNotIn("Pilot One", str(body))
        self.assertFalse(body["coming"])

        fc = {"HTTP_AUTHORIZATION": f"Bearer {make_token(self.fc_user)}"}
        add_user_permission(self.fc_user, "view_evefleet")
        body = self.client.get(self.url, **fc).json()
        self.assertEqual(
            ["Pilot One"], [w["character_name"] for w in body["waiting"]]
        )

    def test_a_running_fleet_takes_sign_ups_a_finished_one_no_dm(self):
        self.fleet.status = "active"
        self.fleet.save()
        self.assertTrue(self._press()["coming"])
        self.client.delete(self.url, **self.auth)

        self._no_ships()
        self._press()
        self._pick_doctrine()
        for status in ("complete", "cancelled"):
            self.fleet.status = status
            self.fleet.save()
            self.assertEqual(0, notify_waiting(self.fleet), status)
        self.assertEqual(0, self._dms().count())

    def test_sitting_out_elsewhere_takes_back_coming(self):
        self._no_ships()
        self._press()
        wave = EveFleetInviteWave.objects.create(
            eve_fleet=self.fleet, number=1
        )
        invite = EveFleetInvite.objects.create(
            eve_fleet=self.fleet, user=self.user, wave=wave
        )

        sit_out(invite)

        self.assertFalse(self._get()["coming"])
        self._pick_doctrine()
        self.assertEqual(0, notify_waiting(self.fleet))

    def test_a_fleet_with_only_ships_its_fc_added_signs_up_in_one(self):
        self._no_ships()
        EveFleetFitting.objects.create(
            eve_fleet=self.fleet,
            fitting=self.scythe,
            name=self.scythe.name,
            ship_id=self.scythe.ship_id,
            eft_format=self.scythe.eft_format,
        )

        body = self._press()

        self.assertEqual(0, body["waiting_count"])
        self.assertEqual([self.scythe.id], list(self._ships().values()))

    def test_the_motd_is_written_after_the_sign_up_is_saved(self):
        with patch(
            "fleets.endpoints.fleet.put_fleet_my_ship_volunteers"
            ".try_refresh_active_fleet_motd"
        ) as refresh:
            with self.captureOnCommitCallbacks(execute=False) as callbacks:
                self._press()
            refresh.assert_not_called()
            for callback in callbacks:
                callback()
        refresh.assert_called_once()
