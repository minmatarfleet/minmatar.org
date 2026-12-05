"""Minmatar Republic standings for Corporation Health (#3191)."""

from unittest import mock

from django.test import TestCase

from eveonline import character_sync
from eveonline.client import EsiResponse
from eveonline.helpers import standings
from eveonline.models import EveCharacter, EveCorporation

ROWS = [
    {"from_id": 500001, "from_type": "faction", "standing": 4.0},
    {"from_id": 500002, "from_type": "npc_corp", "standing": 9.0},
    {"from_id": 500002, "from_type": "faction", "standing": -2.345},
]


class MinmatarStandingTestCase(TestCase):
    def test_picks_the_minmatar_faction_row(self):
        self.assertEqual(-2.35, standings.minmatar_standing(ROWS))

    def test_no_row_is_neutral(self):
        self.assertEqual(0.0, standings.minmatar_standing(ROWS[:2]))
        self.assertEqual(0.0, standings.minmatar_standing(None))

    @mock.patch("eveonline.helpers.standings.EsiClient")
    def test_character_standing_is_stored(self, client):
        character = EveCharacter.objects.create(
            character_id=101, character_name="Pilot"
        )
        client.return_value.get_character_standings.return_value = EsiResponse(
            response_code=0, data=ROWS
        )
        self.assertEqual(-2.35, standings.update_character_standings(101))
        character.refresh_from_db()
        self.assertEqual(-2.35, character.minmatar_standing)
        self.assertIsNotNone(character.standings_synced_at)

    @mock.patch("eveonline.helpers.standings.EsiClient")
    def test_failed_read_keeps_the_stored_value(self, client):
        character = EveCharacter.objects.create(
            character_id=102, character_name="Pilot", minmatar_standing=1.5
        )
        client.return_value.get_character_standings.return_value = EsiResponse(
            response_code=403
        )
        self.assertIsNone(standings.update_character_standings(102))
        character.refresh_from_db()
        self.assertEqual(1.5, character.minmatar_standing)

    @mock.patch("eveonline.helpers.standings.EsiClient")
    def test_corporation_standing_is_stored(self, client):
        corporation = EveCorporation.objects.create(
            corporation_id=2001, name="Corp"
        )
        director = EveCharacter.objects.create(
            character_id=103, character_name="Director"
        )
        client.return_value.get_corporation_standings.return_value = (
            EsiResponse(
                response_code=0,
                data=[
                    {
                        "from_id": 500002,
                        "from_type": "faction",
                        "standing": 3.1,
                    }
                ],
            )
        )
        standings.update_corporation_standings(corporation, director)
        client.return_value.get_corporation_standings.assert_called_with(2001)
        corporation.refresh_from_db()
        self.assertEqual(3.1, corporation.minmatar_standing)

    def test_character_sync_has_a_standings_section(self):
        section = character_sync.SECTIONS_BY_NAME[character_sync.STANDINGS]
        self.assertEqual(
            (("esi-characters.read_standings.v1",),), section.scopes
        )
