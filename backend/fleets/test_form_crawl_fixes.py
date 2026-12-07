"""Fleet fixes from the December 2026 form crawl (#3450).

A fleet can't be scheduled in the past (FLT-3), an ESI failure while
starting a fleet is reported as one (FLT-6), and the start ping sends the
fleet's objective as OBJECTIVE and its description as the briefing (FLT-13).
"""

from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.test import Client, SimpleTestCase
from django.utils import timezone

from app.test import TestCase
from eveonline.client import EsiResponse
from eveonline.models import EveCharacter, EveLocation
from fleets.helpers.fleet_boss import NO_BOSS, find_fleet_boss
from fleets.models import EveFleetAudience
from fleets.notifications import get_fleet_discord_notification
from fleets.tests import (
    disconnect_fleet_signals,
    make_test_fleet,
    setup_fc,
    setup_fleet_reference_data,
)

BASE_URL = "/api/fleets"
ALT_ID = 5678


class ScheduleInThePastTests(TestCase):
    def setUp(self):
        self.client = Client()
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        super().setUp()
        setup_fc(self.user)

    def _create(self, start_time):
        location = EveLocation.objects.filter(staging_active=True).first()
        return self.client.post(
            BASE_URL,
            {
                "type": "training",
                "description": "Test fleet",
                "start_time": start_time,
                "audience_id": EveFleetAudience.objects.first().id,
                "location_id": location.location_id,
            },
            "application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def test_a_start_hours_ago_is_refused(self):
        response = self._create(timezone.now() - timedelta(hours=3))
        self.assertEqual(400, response.status_code)
        self.assertIn("in the past", response.json()["detail"])

    def test_a_naive_start_time_is_read_as_eve_time(self):
        naive = (timezone.now() - timedelta(hours=3)).replace(tzinfo=None)
        response = self._create(naive.isoformat())
        self.assertEqual(400, response.status_code)

    def test_a_flash_fleet_started_just_now_is_accepted(self):
        response = self._create(timezone.now() - timedelta(minutes=2))
        self.assertEqual(200, response.status_code)


def _esi_by_character(responses: dict):
    def client(character):
        instance = MagicMock()
        instance.get_active_fleet.return_value = responses.get(
            character.character_id,
            EsiResponse(
                response_code=404,
                data={"error": "Character is not in a fleet"},
            ),
        )
        return instance

    return MagicMock(side_effect=client)


class FleetBossEsiErrorTests(TestCase):
    def setUp(self):
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        super().setUp()
        self.main_id = setup_fc(self.user)
        EveCharacter.objects.create(
            character_id=ALT_ID, character_name="Henri Gray", user=self.user
        )

    def _find(self, responses):
        with patch(
            "fleets.helpers.fleet_boss.EsiClient",
            _esi_by_character(responses),
        ):
            with self.assertRaises(RuntimeError) as raised:
                find_fleet_boss(self.user, 1)
        return str(raised.exception)

    def test_esi_failing_for_every_character_says_esi_did_not_answer(self):
        message = self._find(
            {
                self.main_id: EsiResponse(response_code=502),
                ALT_ID: EsiResponse(response_code=502),
            }
        )
        self.assertNotIn(NO_BOSS, message)
        self.assertIn("ESI didn't answer for Mr FC, Henri Gray", message)

    def test_esi_failing_for_the_main_is_not_hidden_by_the_alt(self):
        message = self._find({self.main_id: EsiResponse(response_code=502)})
        self.assertIn("ESI didn't answer for Mr FC", message)
        self.assertNotIn("Henri Gray", message)

    def test_start_tracking_tells_the_fc_esi_did_not_answer(self):
        fleet = make_test_fleet("ESI down", self.user)
        esi = _esi_by_character(
            {
                self.main_id: EsiResponse(response_code=502),
                ALT_ID: EsiResponse(response_code=502),
            }
        )
        with patch("fleets.helpers.fleet_boss.EsiClient", esi):
            response = Client().post(
                f"{BASE_URL}/{fleet.id}/tracking",
                data=None,
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        self.assertEqual(400, response.status_code)
        self.assertIn("ESI didn't answer for", response.json()["detail"])

    def test_an_alt_without_a_fleet_token_counts_as_checked(self):
        message = self._find({ALT_ID: EsiResponse(response_code=905)})
        self.assertNotIn("ESI didn't answer", message)
        self.assertIn(NO_BOSS, message)
        self.assertIn("Mr FC, Henri Gray", message)

    def test_not_boss_everywhere_still_lists_the_characters(self):
        message = self._find({})
        self.assertIn(NO_BOSS, message)
        self.assertIn("Mr FC, Henri Gray", message)


class StartPingObjectiveTests(SimpleTestCase):
    def _description(self, **kwargs):
        payload = get_fleet_discord_notification(
            fleet_id=1,
            fleet_type="Strategic",
            fleet_location="Amamake",
            fleet_audience="Alliance",
            fleet_commander_name="Mr FC",
            fleet_commander_id=1234,
            fleet_description="Bring ammo and a spare hull.",
            fleet_voice_channel=None,
            fleet_voice_channel_link=None,
            **kwargs,
        )
        return payload["embeds"][0]["description"]

    def test_objective_and_briefing_are_labelled_apart(self):
        description = self._description(fleet_objective="Hold Amamake")
        self.assertIn("**OBJECTIVE**: Hold Amamake", description)
        self.assertIn(
            "**BRIEFING**: Bring ammo and a spare hull.", description
        )

    def test_description_is_never_labelled_objective(self):
        description = self._description()
        self.assertNotIn("OBJECTIVE", description)
        self.assertIn(
            "**BRIEFING**: Bring ammo and a spare hull.", description
        )


class StartPingFromFleetTests(TestCase):
    def setUp(self):
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        super().setUp()
        setup_fc(self.user)

    def test_fleet_start_ping_sends_the_objective(self):
        fleet = make_test_fleet("Bring ammo", self.user)
        fleet.objective = "Hold Amamake"
        fleet.audience = EveFleetAudience.objects.first()
        fleet.save()
        ping = fleet.start_ping()
        self.assertIsNotNone(ping)
        description = ping.payload["embeds"][0]["description"]
        self.assertIn("**OBJECTIVE**: Hold Amamake", description)
        self.assertIn("**BRIEFING**: Bring ammo", description)
