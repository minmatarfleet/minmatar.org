"""A cancelled fleet DMs the pilots who picked a ship for it (FLT-11).

Owner decision 2026-12-07: one short Discord DM per pilot, from a worker,
never twice for the same cancel. A cancel notice only, never a pre-ping.
"""

from unittest.mock import patch

from django.contrib.auth.models import User

from app.test import TestCase
from eveonline.models import EveCharacter
from fleets.helpers.cancel_notice import notify_ship_pickers
from fleets.models import EveFleetShipVolunteer
from fleets.tests import (
    disconnect_fleet_signals,
    make_test_fleet,
    setup_fleet_reference_data,
)
from notifications.models import NotificationChannel, NotificationDelivery
from notifications.types.fleets import render_fleet_cancelled


class FleetCancelNoticeTestCase(TestCase):
    def setUp(self):
        super().setUp()
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        self.fc_user = User.objects.create(username="cancel-fc")
        EveCharacter.objects.create(
            character_id=4001, character_name="The FC", user=self.fc_user
        )
        self.fleet = make_test_fleet("Cancelled roam", self.fc_user)
        self.fleet.objective = "Roam Amamake"
        self.fleet.save()
        self.pilot = User.objects.create(username="picker")
        self.other = User.objects.create(username="other-picker")
        for character_id, user in (
            (4101, self.pilot),
            (4102, self.pilot),  # an alt: same pilot, one DM
            (4201, self.other),
        ):
            EveCharacter.objects.create(
                character_id=character_id,
                character_name=f"Pilot {character_id}",
                user=user,
            )
            self._pick(character_id)
        self._pick(4001)  # the FC's own pick: no DM to the FC

    def _pick(self, character_id):
        EveFleetShipVolunteer.objects.create(
            eve_fleet=self.fleet,
            character_id=character_id,
            character_name=f"Pilot {character_id}",
            ship_type_id=587,
            ship_name="Rifter",
        )

    def _deliveries(self):
        return NotificationDelivery.objects.filter(
            notification_type="fleets.cancelled"
        )

    def test_cancel_queues_the_ship_picker_task_once(self):
        with patch(
            "fleets.tasks.notify_cancelled_fleet_pilots.apply_async"
        ) as queued:
            with self.captureOnCommitCallbacks(execute=True):
                self.fleet.status = "cancelled"
                self.fleet.save()
            with self.captureOnCommitCallbacks(execute=True):
                self.fleet.description = "Cancelled, see you next week"
                self.fleet.save()

        queued.assert_called_once()
        self.assertEqual((self.fleet.id,), queued.call_args.kwargs["args"])

    def test_saving_a_pending_fleet_queues_nothing(self):
        with patch(
            "fleets.tasks.notify_cancelled_fleet_pilots.apply_async"
        ) as queued:
            with self.captureOnCommitCallbacks(execute=True):
                self.fleet.description = "Still on"
                self.fleet.save()

        queued.assert_not_called()

    def test_cancel_notice_sends_one_discord_dm_per_ship_picker(self):
        self.fleet.status = "cancelled"
        self.fleet.save()

        created = notify_ship_pickers(self.fleet)

        self.assertEqual(2, created)
        self.assertEqual(
            {self.pilot.id, self.other.id},
            set(self._deliveries().values_list("user_id", flat=True)),
        )
        self.assertEqual(
            {NotificationChannel.DISCORD},
            set(self._deliveries().values_list("channel", flat=True)),
        )

    def test_cancel_notice_never_dms_a_pilot_twice(self):
        self.fleet.status = "cancelled"
        self.fleet.save()
        notify_ship_pickers(self.fleet)

        again = notify_ship_pickers(self.fleet)

        self.assertEqual(0, again)
        self.assertEqual(2, self._deliveries().count())

    def test_cancel_notice_skips_a_fleet_that_is_not_cancelled(self):
        self.assertEqual(0, notify_ship_pickers(self.fleet))
        self.assertEqual(0, self._deliveries().count())

    def test_cancel_notice_message_names_the_fleet(self):
        payload = render_fleet_cancelled(
            {
                "fleet_id": 7,
                "title": "Roam Amamake",
                "fc_name": "The FC",
                "start": "Mon 07 Dec, 19:00 EVE",
                "url": "https://my.minmatar.org/fleets/upcoming/7",
            }
        )

        self.assertIn(
            "The FC cancelled **Roam Amamake**", payload["discord_message"]
        )
        self.assertEqual(
            "https://my.minmatar.org/fleets/upcoming/7",
            payload["discord_components"][0]["components"][0]["url"],
        )
