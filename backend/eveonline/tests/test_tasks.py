import factory
from typing import List
from unittest.mock import patch, MagicMock

from django.utils import timezone
from django.db.models import signals

from app.test import TestCase
from esi.exceptions import ESIErrorLimitException
from esi.models import Token, Scope

from eveonline.client import EsiResponse, EsiClient
from eveonline.scopes import scopes_for, TokenType

from eveonline.helpers.characters import (
    update_character_assets as helper_update_character_assets,
)
from eveonline.helpers.characters.update import update_character_killmails
from eveonline.tasks import (
    update_character,
    update_corporation,
    update_character_affilliations,
    setup_players,
    task_config,
)
from eveonline.models import (
    EveCharacter,
    EveCorporation,
    EveAlliance,
    EvePlayer,
    EveCharacterKillmail,
    EveLocation,
    EveCharacterAsset,
)


class EveOnlineTaskTests(TestCase):
    """
    Tests methods of the EveOnline tasks.
    """

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.assets.EsiClient")
    @patch("eveonline.helpers.characters.update.EsiClient")
    def test_update_character_asset_task(self, update_mock, helper_mock):
        char = EveCharacter.objects.create(
            character_id=1,
            character_name="Test Char",
        )

        esi_mock = MagicMock(spec=EsiClient)
        update_mock.return_value = esi_mock
        helper_mock.return_value = esi_mock

        esi_mock.get_character_assets.return_value = EsiResponse(
            response_code=200,
            data=[
                {
                    "is_singleton": True,
                    "item_id": 1041120583167,
                    "location_flag": "Hangar",
                    "location_id": 60004600,
                    "location_type": "station",
                    "quantity": 1,
                    "type_id": 73794,
                }
            ],
        )
        esi_mock.get_eve_type.return_value.eve_group.id = 123
        esi_mock.get_eve_type.return_value.id = 100
        esi_mock.get_eve_type.return_value.name = "Thrasher"
        esi_mock.get_eve_group.return_value.eve_category.name = "Ship"
        esi_mock.get_station.return_value.name = "Home Base"

        created, updated, deleted = helper_update_character_assets(char.id)

        self.assertEqual(1, created)
        self.assertEqual(0, updated)
        self.assertEqual(0, deleted)

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.assets.EsiClient")
    @patch("eveonline.helpers.characters.update.EsiClient")
    def test_update_character_asset_task_with_evelocation(
        self, update_mock, helper_mock
    ):
        char = EveCharacter.objects.create(
            character_id=1,
            character_name="Test Char",
        )

        # Create an EveLocation for testing
        EveLocation.objects.create(
            location_id=123456789,
            location_name="Test Structure",
            solar_system_id=30000142,
            solar_system_name="Jita",
            short_name="TEST",
        )

        esi_mock = MagicMock(spec=EsiClient)
        update_mock.return_value = esi_mock
        helper_mock.return_value = esi_mock

        esi_mock.get_character_assets.return_value = EsiResponse(
            response_code=200,
            data=[
                {
                    "is_singleton": True,
                    "item_id": 1041120583168,
                    "location_flag": "Hangar",
                    "location_id": 123456789,
                    "location_type": "item",
                    "quantity": 1,
                    "type_id": 73794,
                }
            ],
        )
        esi_mock.get_eve_type.return_value.eve_group.id = 123
        esi_mock.get_eve_type.return_value.id = 100
        esi_mock.get_eve_type.return_value.name = "Thrasher"
        esi_mock.get_eve_group.return_value.eve_category.name = "Ship"

        created, updated, deleted = helper_update_character_assets(char.id)

        self.assertEqual(1, created)
        self.assertEqual(0, updated)
        self.assertEqual(0, deleted)

        # Verify the asset was created with the correct location name
        asset = EveCharacterAsset.objects.get(character=char)
        self.assertEqual(asset.location_name, "Test Structure")
        self.assertEqual(asset.location_id, 123456789)

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.assets.EsiClient")
    @patch("eveonline.helpers.characters.update.EsiClient")
    def test_update_character_asset_task_with_missing_evelocation(
        self, update_mock, helper_mock
    ):
        char = EveCharacter.objects.create(
            character_id=1,
            character_name="Test Char",
        )

        esi_mock = MagicMock(spec=EsiClient)
        update_mock.return_value = esi_mock
        helper_mock.return_value = esi_mock

        esi_mock.get_character_assets.return_value = EsiResponse(
            response_code=200,
            data=[
                {
                    "is_singleton": True,
                    "item_id": 1041120583169,
                    "location_flag": "Hangar",
                    "location_id": 999999999,
                    "location_type": "item",
                    "quantity": 1,
                    "type_id": 73794,
                }
            ],
        )
        esi_mock.get_eve_type.return_value.eve_group.id = 123
        esi_mock.get_eve_type.return_value.id = 100
        esi_mock.get_eve_type.return_value.name = "Thrasher"
        esi_mock.get_eve_group.return_value.eve_category.name = "Ship"

        created, updated, deleted = helper_update_character_assets(char.id)

        self.assertEqual(1, created)
        self.assertEqual(0, updated)
        self.assertEqual(0, deleted)

        # Verify the asset was created with the unknown location name
        asset = EveCharacterAsset.objects.get(character=char)
        self.assertEqual(asset.location_name, "Unknown Location - 999999999")
        self.assertEqual(asset.location_id, 999999999)

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.update.EsiClient")
    def test_update_character_skills(self, update_esi_mock):
        char = EveCharacter.objects.create(
            character_id=1,
            character_name="Test Char",
        )
        update_esi_mock.return_value.get_character_assets.return_value = (
            EsiResponse(response_code=200, data=[])
        )
        update_esi_mock.return_value.get_recent_killmails.return_value = (
            EsiResponse(response_code=200, data=[])
        )

        with patch(
            "eveonline.helpers.characters.skills.EsiClient"
        ) as skills_mock:
            skills_mock.return_value.get_character_skills.return_value = (
                EsiResponse(response_code=200, data=[])
            )
            update_character(char.id)

    def add_token_scopes(self, token: Token, scopes: List[str]):
        for required_scope in scopes:
            scope, _ = Scope.objects.get_or_create(name=required_scope)
            token.scopes.add(scope)

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_update_corporation(self):
        alliance = EveAlliance.objects.create(
            alliance_id=99011978,
        )
        corp = EveCorporation.objects.create(
            corporation_id=123,
            alliance=alliance,
        )
        token = Token.objects.create(character_id=90000001)
        self.add_token_scopes(token, scopes_for(TokenType.DIRECTOR))
        EveCharacter.objects.create(
            character_id=token.character_id,
            token=token,
        )
        self.assertEqual("alliance", corp.type)

        mock_esi_client = MagicMock(EsiClient)

        mock_esi_client.get_corporation.return_value = EsiResponse(
            response_code=200,
            data={
                "name": "TestCorp",
                "ticker": "TICK",
                "member_count": 1,
                "alliance_id": 99011978,
                "ceo_id": 90000001,
            },
        )

        mock_esi_client.get_corporation_members.return_value = EsiResponse(
            response_code=200,
            data=[1],
        )

        mock_esi_client.get_corporation_roles.return_value = EsiResponse(
            response_code=200,
            data=[],
        )
        mock_esi_client.get_corporation_titles.return_value = EsiResponse(
            response_code=200,
            data=[],
        )
        mock_esi_client.get_corporation_member_titles.return_value = (
            EsiResponse(
                response_code=200,
                data=[],
            )
        )

        mock_esi_client.get_corporation_standings.return_value = EsiResponse(
            response_code=0,
            data=[
                {"from_id": 500002, "from_type": "faction", "standing": 1.5}
            ],
        )

        with patch(
            "eveonline.models.corporations.EsiClient"
        ) as esi_mock_model, patch(
            "eveonline.helpers.corporations.update.EsiClient"
        ) as esi_mock_helper, patch(
            "eveonline.helpers.standings.EsiClient"
        ) as esi_mock_standings:
            esi_mock_model.return_value = mock_esi_client
            esi_mock_helper.return_value = mock_esi_client
            esi_mock_standings.return_value = mock_esi_client

            update_corporation(corp.corporation_id)

            updated_corp = EveCorporation.objects.filter(
                corporation_id=corp.corporation_id
            ).first()

            self.assertEqual("TICK", updated_corp.ticker)
            # The director token holds the standings scope (#3191).
            self.assertEqual(1.5, updated_corp.minmatar_standing)

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_setup_players(self):
        primary_char = EveCharacter.objects.create(
            character_id=1002,
            character_name="Testpilot2",
            user=self.user,
        )
        # Set up the primary character via EvePlayer (simulating existing data)
        EvePlayer.objects.create(
            user=self.user,
            primary_character=primary_char,
            nickname=self.user.username,
        )

        self.assertEqual(1, EvePlayer.objects.count())

        # setup_players should ensure EvePlayer exists for users with primary characters
        setup_players()

        # Should still be 1 (get_or_create won't create duplicate)
        self.assertEqual(1, EvePlayer.objects.count())
        player = EvePlayer.objects.get(user=self.user)
        self.assertEqual(player.primary_character, primary_char)

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.tasks.affiliations.EsiClient")
    def test_update_character_affilliations(self, esi_mock):
        esi_client = esi_mock.return_value

        task_config["async_apply_affiliations"] = False

        EveCorporation.objects.create(
            corporation_id=20001,
        )

        EveCharacter.objects.create(
            character_id=10001,
            character_name="Char1",
            user=self.user,
        )

        self.assertIsNone(
            EveCharacter.objects.get(character_id=10001).corporation_id
        )

        esi_client.get_character_affiliations.return_value = EsiResponse(
            response_code=200,
            data=[
                {
                    "character_id": 10001,
                    "corporation_id": 20001,
                    "alliance_id": None,
                    "faction_id": None,
                }
            ],
        )

        updated = update_character_affilliations()

        self.assertEqual(1, updated)

        self.assertIsNotNone(
            EveCharacter.objects.get(character_id=10001).corporation_id
        )

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.skills.EsiClient")
    @patch("eveonline.helpers.characters.update.EsiClient")
    def test_update_character_killmails(
        self, update_esi_mock, skills_esi_mock
    ):
        esi = update_esi_mock.return_value
        esi.get_character_assets.return_value = EsiResponse(
            response_code=200, data=[]
        )
        esi.get_recent_killmails.return_value = EsiResponse(
            response_code=200,
            data=[
                {
                    "killmail_id": 12345678,
                    "killmail_hash": "abc123xyz",
                }
            ],
        )
        esi.get_character_killmail.return_value = EsiResponse(
            response_code=200,
            data={
                "solar_system_id": 100001,
                "killmail_time": timezone.now(),
                "victim": {"ship_type_id": 50001, "items": "list of items"},
                "attackers": "list of attackers",
            },
        )
        skills_esi_mock.return_value.get_character_skills.return_value = (
            EsiResponse(response_code=200, data=[])
        )

        char = EveCharacter.objects.create(
            character_id=1001,
            character_name="Test Pilot",
            user=self.user,
        )
        token = Token.objects.create(character_id=char.character_id)
        self.add_token_scopes(token, ["esi-killmails.read_killmails.v1"])

        self.assertEqual(0, EveCharacterKillmail.objects.count())

        update_character(char.character_id)

        self.assertEqual(1, EveCharacterKillmail.objects.count())

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.helpers.characters.update.EsiClient")
    def test_update_character_killmails_skips_failed_detail_fetch(
        self, update_esi_mock
    ):
        esi = update_esi_mock.return_value
        esi.get_recent_killmails.return_value = EsiResponse(
            response_code=200,
            data=[
                {
                    "killmail_id": 12345678,
                    "killmail_hash": "abc123xyz",
                }
            ],
        )
        esi.get_character_killmail.return_value = EsiResponse(
            response_code=906,
        )

        char = EveCharacter.objects.create(
            character_id=1002,
            character_name="Killmail Pilot",
        )

        update_character_killmails(char.character_id)

        self.assertEqual(0, EveCharacterKillmail.objects.count())

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.character_sync.refresh_character_clones")
    @patch("eveonline.character_sync.Token.get_token")
    def test_update_character_calls_clone_sync_when_scopes_present(
        self, token_mock, clones_mock
    ):
        token_mock.side_effect = lambda char_id, scopes: scopes in (
            ["esi-clones.read_clones.v1"],
            ["esi-clones.read_implants.v1"],
        )
        char = EveCharacter.objects.create(
            character_id=2001,
            character_name="Clone Pilot",
        )
        update_character(char.character_id)
        clones_mock.assert_called_once_with(2001)


class CorporationHistoryTaskTests(TestCase):
    """A paused ESI budget is expected: the task returns instead of failing."""

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def setUp(self):
        super().setUp()
        EveCharacter.objects.create(character_id=7001, character_name="Pilot")

    @patch(
        "eveonline.tasks.characters.sync_character_corporation_history",
        side_effect=ESIErrorLimitException(reset=30),
    )
    def test_esi_error_limit_returns_false(self, sync):
        # pylint: disable=import-outside-toplevel
        from eveonline.tasks.characters import (
            sync_character_corporation_history_task,
        )

        self.assertFalse(sync_character_corporation_history_task(7001))
        sync.assert_called_once()

    @patch("eveonline.tasks.characters.sync_character_corporation_history")
    @patch(
        "eveonline.tasks.characters.character_sync.budget_available",
        return_value=False,
    )
    def test_paused_budget_skips_esi(self, budget, sync):
        # pylint: disable=import-outside-toplevel
        from eveonline.tasks.characters import (
            sync_character_corporation_history_task,
        )

        self.assertFalse(sync_character_corporation_history_task(7001))
        budget.assert_called_once()
        sync.assert_not_called()

    @patch(
        "eveonline.tasks.characters.sync_character_corporation_history_task.apply_async"
    )
    def test_backfill_spaces_out_the_batch(self, apply_async):
        # pylint: disable=import-outside-toplevel
        from eveonline.tasks.characters import (
            CORPORATION_HISTORY_SPACING_SECONDS,
            queue_stale_character_corporation_history,
        )

        EveCharacter.objects.create(character_id=7002, character_name="Two")
        self.assertEqual(queue_stale_character_corporation_history(), 2)
        countdowns = sorted(
            call.kwargs["countdown"] for call in apply_async.call_args_list
        )
        self.assertEqual(countdowns, [0, CORPORATION_HISTORY_SPACING_SECONDS])
