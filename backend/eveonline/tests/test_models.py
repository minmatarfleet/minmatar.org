import factory
import logging

from typing import List
from unittest.mock import patch, MagicMock

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import signals
from django.db.utils import IntegrityError
from django.contrib.auth.models import User
from django.test import override_settings
from django.utils import timezone
from esi.models import Token, Scope

from app.test import TestCase
from eveuniverse.models import EveCategory, EveGroup, EveType
from eveonline.client import EsiResponse
from eveonline.models import (
    EvePlayer,
    EveCharacter,
    EveCharacterSkill,
    EveLocation,
    EveCorporation,
)
from eveonline.signals import populate_eve_character_public_data
from eveonline.helpers.characters import (
    upsert_character_skill,
    upsert_character_skills,
)

logger = logging.getLogger("test.models")


class TokenScopeTestCase(TestCase):
    """
    Tests methods for ESI token scopes.
    """

    def test_find_token_with_one_scope(self):
        EveCharacter.objects.create(
            character_id=123, character_name="Test Character 1"
        )
        user = User.objects.first()

        scope1 = Scope.objects.create(name="scope1", help_text="")
        scope2 = Scope.objects.create(name="scope2", help_text="")
        scope3 = Scope.objects.create(name="scope3", help_text="")
        Scope.objects.create(name="scope_unused", help_text="")

        token1 = Token(user=user, character_id=123, character_name="Token1")
        token1.save()
        token1.scopes.add(scope1, scope2)

        token2 = Token(user=user, character_id=123, character_name="Token2")
        token2.save()
        token2.scopes.add(scope2, scope3)

        self.assertEqual(2, Token.objects.count())

        token = Token.objects.filter(character_name="Token1").get()
        self.assertEqual(2, token.scopes.count())

        tokens = Token.objects.filter(
            character_id=123, scopes__name__in=["scope1"]
        )
        self.assertEqual(1, tokens.count())

        tokens = Token.objects.filter(
            character_id=123, scopes__name__in=["scope1", "scope2"]
        )
        # Note that this returns 3 tokens, even though there are only 2 in the database
        self.assertEqual(3, tokens.count())

        tokens = Token.objects.filter(
            character_id=123, scopes__name__in=["scope1", "scope2"]
        ).distinct()
        # Note that this returns 2 tokens, even though there are only 1 has those 2 scopes
        self.assertEqual(2, tokens.count())

        token = Token.get_token(123, ["scope1", "scope2"])
        self.assertEqual("Token1", token.character_name)

        token = Token.get_token(123, ["scope2", "scope3"])
        self.assertEqual("Token2", token.character_name)

        token = Token.get_token(123, ["scope1", "scope3"])
        self.assertFalse(token)

        token = Token.get_token(123, ["scope1", "scope_unused"])
        self.assertFalse(token)


class SkillsUpdateTestCase(TestCase):
    """
    Tests methods of EveCharacterSkills update
    """

    def test_update_character_skills(self):
        char = EveCharacter.objects.create(
            character_id=123, character_name="Test Character 1"
        )
        category = EveCategory.objects.create(
            id=16, name="Skill", published=True
        )
        EveGroup.objects.create(
            id=1, name="Skill Group", published=True, eve_category=category
        )
        EveType.objects.create(
            id=234,
            name="Skill 234",
            published=True,
            eve_group_id=1,
            # Matches EVEUNIVERSE_LOAD_DOGMAS so get_or_create_esi
            # treats the row as complete instead of refetching it.
            enabled_sections=EveType.enabled_sections.dogmas,
        )
        esi_skill = {
            "skill_id": 234,
            "skill_name": "Skill 234",
            "skillpoints_in_skill": 1000,
            "trained_skill_level": 2,
        }

        # First update will create the skill

        self.assertEqual(0, EveCharacterSkill.objects.count())

        self.assertTrue(upsert_character_skill(char, esi_skill))

        self.assertEqual(1, EveCharacterSkill.objects.count())

        # Second update will update the skill; SP alone is not a change
        # the capability engine cares about.

        esi_skill["skillpoints_in_skill"] = 2000

        self.assertFalse(upsert_character_skill(char, esi_skill))

        self.assertEqual(1, EveCharacterSkill.objects.count())

        esi_skill["trained_skill_level"] = 3
        self.assertTrue(upsert_character_skill(char, esi_skill))

        # Manually create a duplicate

        EveCharacterSkill.objects.create(
            character=char,
            skill_id=234,
            skill_name="Duplicate",
            skill_points=0,
            skill_level=0,
        )

        self.assertEqual(2, EveCharacterSkill.objects.count())

        esi_skill["skillpoints_in_skill"] = 3000

        # Update with duplicate will delete a copy

        upsert_character_skill(char, esi_skill)

        self.assertEqual(1, EveCharacterSkill.objects.count())

    def test_upsert_character_skills_reads_once_writes_changes(self):
        """One read of the stored skills; unchanged skills aren't written."""
        char = EveCharacter.objects.create(
            character_id=124, character_name="Test Character 2"
        )
        for skill_id, level in ((1, 3), (2, 4), (3, 5)):
            EveCharacterSkill.objects.create(
                character=char,
                skill_id=skill_id,
                skill_name=f"Skill {skill_id}",
                skill_points=level * 1000,
                skill_level=level,
            )
        response = MagicMock()
        response.success.return_value = True
        response.results.return_value = [
            {
                "skill_id": 1,
                "skillpoints_in_skill": 3000,
                "trained_skill_level": 3,
            },
            {
                "skill_id": 2,
                "skillpoints_in_skill": 4000,
                "trained_skill_level": 4,
            },
            {
                "skill_id": 3,
                "skillpoints_in_skill": 9000,
                "trained_skill_level": 5,
            },
        ]
        with patch("eveonline.helpers.characters.skills.EsiClient") as client:
            client.return_value.get_character_skills.return_value = response
            # The character, the stored skills, one UPDATE for skill 3.
            with self.assertNumQueries(3):
                changed = upsert_character_skills(char.character_id)

        self.assertFalse(changed)
        self.assertEqual(
            9000,
            EveCharacterSkill.objects.get(
                character=char, skill_id=3
            ).skill_points,
        )


def characters(player: EvePlayer) -> List[EveCharacter]:
    return EveCharacter.objects.filter(user=player.user)


class EvePlayerTestCase(TestCase):
    """
    Tests the EvePlayer database model
    """

    def test_eveplayer(self):
        self.user.username = "somebody"
        self.user.save()

        character = EveCharacter.objects.create(
            character_id=123,
            character_name="Testpilot",
            user=self.user,
        )

        player = EvePlayer.objects.create(
            nickname="Nobody",
            primary_character=character,
            user=self.user,
        )

        self.assertEqual(1, EvePlayer.objects.count())

        self.assertEqual("somebody / Testpilot", str(player))
        self.assertEqual(123, player.primary_character.character_id)
        self.assertEqual(1, len(characters(player)))
        self.assertEqual("Testpilot", characters(player)[0].character_name)

    def test_duplicate_eveplayer_user_rejected(self):
        EvePlayer.objects.create(
            nickname="Player 1",
            user=self.user,
        )
        with self.assertRaises(IntegrityError):
            EvePlayer.objects.create(
                nickname="Player 2",
                user=self.user,
            )

    def test_duplicate_eveplayer_char_rejected(self):
        user2 = User.objects.create_user(username="User 2")

        character = EveCharacter.objects.create(
            character_id=123,
            character_name="Testpilot",
            user=self.user,
        )

        EvePlayer.objects.create(
            nickname="Player 1",
            user=self.user,
            primary_character=character,
        )
        with self.assertRaises(IntegrityError):
            EvePlayer.objects.create(
                nickname="Player 2",
                user=user2,
                primary_character=character,
            )


class EveLocationTestCase(TestCase):
    """
    Tests the EveLocation database model
    """

    def test_evelocation(self):
        EveLocation.objects.create(
            location_id=1234567890,
            location_name="Homebase",
            solar_system_id=1,
            solar_system_name="Home",
            short_name="Home",
            market_active=True,
            freight_active=False,
            staging_active=True,
        )

        self.assertEqual(1, EveLocation.objects.count())

    def test_only_one_location_can_be_active_staging(self):
        EveLocation.objects.create(
            location_id=1,
            location_name="First staging",
            solar_system_id=1,
            solar_system_name="First",
            short_name="First",
            staging_active=True,
        )

        with self.assertRaisesMessage(
            ValidationError,
            "Only one location can be the active staging system.",
        ):
            EveLocation.objects.create(
                location_id=2,
                location_name="Second staging",
                solar_system_id=2,
                solar_system_name="Second",
                short_name="Second",
                staging_active=True,
            )

    def test_database_rejects_multiple_active_staging_locations(self):
        locations = [
            EveLocation(
                location_id=1,
                location_name="First staging",
                solar_system_id=1,
                solar_system_name="First",
                short_name="First",
                staging_active=True,
            ),
            EveLocation(
                location_id=2,
                location_name="Second staging",
                solar_system_id=2,
                solar_system_name="Second",
                short_name="Second",
                staging_active=True,
            ),
        ]

        with self.assertRaises(IntegrityError), transaction.atomic():
            EveLocation.objects.bulk_create(locations)


class EveCorporationPopulateTestCase(TestCase):
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.models.corporations.EsiClient")
    def test_populate_handles_failed_esi(self, esi_client_cls):
        esi_client_cls.return_value.get_corporation.return_value = EsiResponse(
            response_code=906
        )
        corporation = EveCorporation.objects.create(corporation_id=98835783)
        original_name = corporation.name

        corporation.populate()

        corporation.refresh_from_db()
        self.assertEqual(original_name, corporation.name)
        self.assertIsNone(corporation.esi_refreshed_at)

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.models.corporations.EsiClient")
    def test_populate_records_when_esi_was_read(self, esi_client_cls):
        esi_client_cls.return_value.get_corporation.return_value = EsiResponse(
            response_code=200,
            data={
                "name": "Rattini Tribe",
                "ticker": "RATT",
                "member_count": 10,
                "ceo_id": 96129158,
            },
        )
        corporation = EveCorporation.objects.create(corporation_id=98835784)
        before = timezone.now()

        corporation.populate()

        corporation.refresh_from_db()
        self.assertGreaterEqual(corporation.esi_refreshed_at, before)


class EveCharacterTestCase(TestCase):
    """
    Unit tests for the EveCharacter model
    """

    @override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    @patch("eveonline.signals.update_character_public_data")
    def test_populate_eve_character_public_data(self, update_mock):
        update_mock.return_value = True

        instance = EveCharacter.objects.create(
            character_id=1001,
        )
        populate_eve_character_public_data(MagicMock(), instance, True)

        update_mock.assert_called_once_with(1001)

        saved_char = EveCharacter.objects.get(character_id=1001)
        self.assertEqual(1001, saved_char.character_id)
