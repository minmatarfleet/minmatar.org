import logging
import factory

from unittest.mock import patch

from django.db.models import signals
from django.test import Client

from esi.models import Token
from app.test import TestCase
from eveonline.client import EsiResponse
from eveonline.models import (
    EvePlayer,
    EveCharacter,
    EveTag,
    EveCharacterTag,
    EveCorporation,
)
from eveonline.helpers.characters import set_primary_character
from fleets.models import EveFleet, EveFleetAudience
from tech.dbviews import create_all_views, select_all

BASE_URL = "/api/tech"
logger = logging.getLogger(__name__)


class DatabaseViewsTestCase(TestCase):
    """Unit tests for the database view creation"""

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_create_views(self):
        create_all_views()

        primary = EveCharacter.objects.create(
            character_id=1001,
            character_name="Pilot 1",
            user=self.user,
        )
        EveCharacter.objects.create(
            character_id=1002,
            character_name="Pilot 2",
            user=self.user,
        )
        EvePlayer.objects.create(
            user=self.user,
            primary_character=primary,
            nickname="Player 1",
        )

        data = select_all("primary_character")

        logger.info("View query results: %s", data)

        self.assertEqual(
            data,
            [
                (
                    self.user.id,
                    self.user.username,
                    1,
                    "Player 1",
                    1001,
                    "Pilot 1",
                    None,
                    None,
                ),
            ],
        )


class TechRoutesTestCase(TestCase):
    """Test cases for the tech router."""

    def setUp(self):
        # disconnect signals
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_private_data",
        )

        # create test client
        self.client = Client()

        super().setUp()

    def test_ping(self):
        response = self.client.get(
            f"{BASE_URL}/ping",
        )
        self.assertEqual(response.status_code, 200)

    def test_fleet_tracking_poc(self):
        # esi_mock = esi_client_mock.return_value
        self.make_superuser()

        token = Token.objects.create(
            user=self.user,
            character_id=123456,
        )
        char = EveCharacter.objects.create(
            character_id=token.character_id,
            character_name="Test Char",
            token=token,
        )
        set_primary_character(self.user, char)

        EveFleetAudience.objects.create(
            name="Hidden",
            hidden=True,
            add_to_schedule=False,
        )

        response = self.client.get(
            f"{BASE_URL}/fleet_tracking_poc?start=False",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)

    def test_make_test_fleet(self):
        self.make_superuser()

        token = Token.objects.create(
            user=self.user,
            character_id=123456,
        )
        char = EveCharacter.objects.create(
            character_id=token.character_id,
            character_name="Test Char",
            token=token,
        )
        set_primary_character(self.user, char)

        EveFleetAudience.objects.create(
            name="Hidden",
            hidden=True,
            add_to_schedule=False,
        )

        response = self.client.post(
            f"{BASE_URL}/make_test_fleet",
            data={"description": "Test fleet 123", "type": "strategic"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)
        fleet_id = response.json()
        new_fleet = EveFleet.objects.filter(id=fleet_id).first()
        self.assertIsNotNone(new_fleet)
        self.assertEqual("Test fleet 123", new_fleet.description)

    def test_setup_db_views(self):
        self.make_superuser()

        response = self.client.get(
            f"{BASE_URL}/dbviews",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)

    def test_tech_routes_refuse_non_admins_with_403(self):
        # OPS-3 (#3458): a bare string body failed response validation (500).
        for method, path in (
            ("get", "/checkvar?var_name=DEBUG"),
            ("get", "/dbviews"),
            ("get", "/notifications/123"),
            ("post", "/discordping?notification_id=1&channel_id=2"),
        ):
            response = getattr(self.client, method)(
                f"{BASE_URL}{path}",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
            self.assertEqual(response.status_code, 403, path)
            self.assertEqual(response.json()["detail"], "Not authorised")

    @patch("tech.router.esi_for")
    def test_get_notifications(self, esi_mock):
        self.make_superuser()

        esi = esi_mock.return_value
        esi.get_character_notifications.return_value = EsiResponse(
            response_code=200,
            data=[
                {
                    "notification_id": 2173324216,
                    "sender_id": 1000132,
                    "sender_type": "corporation",
                    "text": "Things going boom!",
                    "timestamp": "2025-05-23T20:26:00Z",
                    "type": "StructureUnderAttack",
                },
            ],
        )

        character = EveCharacter.objects.create(
            character_id=1001,
            character_name="Test pilot",
            user=self.user,
        )

        response = self.client.get(
            f"{BASE_URL}/notifications/{character.id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(1, len(data))
        self.assertEqual("StructureUnderAttack", data[0]["type"])

    def test_character_flags(self):
        self.make_superuser()

        corp = EveCorporation.objects.create(
            corporation_id=2001,
            name="MegaCorp",
        )
        char = EveCharacter.objects.create(
            character_id=1001,
            character_name="Test Pilot",
            user=self.user,
            esi_suspended=True,
            corporation_id=corp.corporation_id,
        )

        response = self.client.get(
            f"{BASE_URL}/character_flags",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(1, len(data))
        self.assertEqual("Test Pilot", data[0]["character_name"])
        self.assertEqual(0, data[0]["tag_count"])
        self.assertEqual("MegaCorp", data[0]["corp_name"])
        self.assertEqual(
            data[0]["flags"], ["ESI_SUSPENDED", "NO_TAGS", "NO_TOKENS"]
        )

        EveCharacterTag.objects.create(
            character=char,
            tag=EveTag.objects.create(
                title="DPS",
                description="F1 Pusher",
            ),
        )

        response = self.client.get(
            f"{BASE_URL}/character_flags",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(1, len(data))
        self.assertEqual(1, data[0]["tag_count"])
        self.assertEqual(data[0]["flags"], ["ESI_SUSPENDED", "NO_TOKENS"])

    def test_full_refresh(self):
        self.make_superuser()

        corp = EveCorporation.objects.create(
            corporation_id=2001,
            name="MegaCorp",
        )
        EveCharacter.objects.create(
            character_id=1001,
            character_name="Test Pilot",
            user=self.user,
            esi_suspended=True,
            corporation_id=corp.corporation_id,
        )

        response = self.client.get(
            f"{BASE_URL}/force_refresh?username={self.user.username}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)
        logger.info("Response content: %s", response.json())


class ErrorTestRouteTestCase(TestCase):
    """The error test route files a real error event, so only a superuser
    calls it."""

    def test_anonymous_caller_is_refused(self):
        with self.assertNoLogs("tech.router", level="ERROR"):
            response = Client().get(f"{BASE_URL}/errortest")
        self.assertEqual(401, response.status_code)

    def test_a_pilot_without_superuser_is_refused(self):
        with self.assertNoLogs("tech.router", level="ERROR"):
            response = Client().get(
                f"{BASE_URL}/errortest",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        self.assertEqual(403, response.status_code)

    def test_a_superuser_still_gets_the_fake_error(self):
        self.make_superuser()
        with self.assertLogs("tech.router", level="ERROR"):
            response = Client().get(
                f"{BASE_URL}/errortest",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        self.assertEqual(400, response.status_code)
