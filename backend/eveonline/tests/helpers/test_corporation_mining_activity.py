"""Per-person mining facts for a corporation's Members tab (#3266)."""

from datetime import datetime, timedelta, timezone as dt_timezone

from django.contrib.auth.models import User
from esi.models import Scope, Token
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from eveonline.character_sync import SCOPE_MINING
from eveonline.helpers.corporations.mining_activity import (
    mining_facts,
    ore_m3,
    ore_types,
)
from eveonline.models import EveCharacter, EveCharacterMiningEntry
from eveonline.tests.helpers.test_corporation_public_summary import (
    _disconnect_external_signals,
)
from fleets.models import EveFleet, EveFleetInstance, EveFleetInstanceMember

NOW = datetime(2026, 9, 21, 12, 0, tzinfo=dt_timezone.utc)


class MiningFactsTestCase(TestCase):
    def setUp(self):
        _disconnect_external_signals()
        super().setUp()
        group = EveGroup.objects.create(
            id=462,
            name="Veldspar",
            published=True,
            eve_category=EveCategory.objects.create(
                id=25, name="Asteroid", published=True
            ),
        )
        self.veldspar = EveType.objects.create(
            id=1230,
            name="Veldspar",
            volume=0.1,
            eve_group=group,
            published=True,
        )
        self.scordite = EveType.objects.create(
            id=1228,
            name="Scordite",
            volume=0.15,
            eve_group=group,
            published=True,
        )
        self.compressed = EveType.objects.create(
            id=62516,
            name="Compressed Veldspar",
            volume=0.001,
            eve_group=group,
            published=True,
        )
        self.mystery = EveType.objects.create(
            id=99999,
            name="Compressed Unobtainium",
            volume=0.001,
            eve_group=group,
            published=True,
        )
        self.user = User.objects.create_user(username="miner")
        self.main = self._character(801, self.user, scope=True)
        self.alt = self._character(802, self.user)

    def _character(self, character_id, user=None, scope=False):
        token = None
        if scope:
            token = Token.objects.create(character_id=character_id)
            token.scopes.add(
                Scope.objects.get_or_create(name=SCOPE_MINING[0])[0]
            )
        return EveCharacter.objects.create(
            character_id=character_id,
            character_name=f"Pilot {character_id}",
            user=user,
            token=token,
        )

    def _mined(self, character, eve_type, quantity, days_ago):
        EveCharacterMiningEntry.objects.create(
            character=character,
            eve_type=eve_type,
            date=(NOW - timedelta(days=days_ago)).date(),
            quantity=quantity,
            solar_system_id=30002537,
        )

    def _fleet(self, instance_id, character, days_ago, track_mining):
        fleet = EveFleet.objects.create(
            start_time=NOW - timedelta(days=days_ago),
            type="training",
            description="",
            track_mining=track_mining,
        )
        instance = EveFleetInstance.objects.create(
            id=instance_id, eve_fleet=fleet
        )
        member = EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=character.character_id,
            character_name=character.character_name,
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=32880,
            ship_name="Venture",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            squad_id=1,
            wing_id=1,
        )
        # join_time is auto_now_add: set it afterwards.
        EveFleetInstanceMember.objects.filter(pk=member.pk).update(
            join_time=NOW - timedelta(days=days_ago)
        )

    def test_mining_facts_fold_alts_and_count_m3(self):
        self._mined(self.main, self.veldspar, 1000, 3)
        self._mined(self.alt, self.scordite, 500, 10)
        facts = mining_facts([self.main, self.alt], now=NOW)
        self.assertEqual(175.0, facts[801]["mined_m3_90d"])
        self.assertEqual(facts[801], facts[802])
        self.assertEqual(13, len(facts[801]["weekly_mined_m3"]))
        self.assertEqual(100.0, facts[801]["weekly_mined_m3"][-1])
        self.assertEqual(75.0, facts[801]["weekly_mined_m3"][-2])
        self.assertEqual(2, facts[801]["mining_days_90d"])
        self.assertEqual(
            (NOW - timedelta(days=3)).date().isoformat(),
            facts[801]["last_mined_at"],
        )
        self.assertTrue(facts[801]["mining_scope"])

    def test_compressed_ore_counts_at_raw_volume(self):
        types = ore_types({self.compressed.id})
        self.assertEqual(10.0, ore_m3(self.compressed.id, 100, types))

    def test_unknown_compressed_base_is_skipped(self):
        types = ore_types({self.mystery.id})
        self.assertIsNone(ore_m3(self.mystery.id, 100, types))

    def test_older_than_90_days_counts_only_last_mined(self):
        self._mined(self.main, self.veldspar, 1000, 120)
        facts = mining_facts([self.main], now=NOW)[801]
        self.assertEqual(0.0, facts["mined_m3_90d"])
        self.assertEqual(0, facts["mining_days_90d"])
        self.assertIsNotNone(facts["last_mined_at"])

    def test_mining_scope_false_without_token(self):
        loner = self._character(901)
        facts = mining_facts([loner], now=NOW)[901]
        self.assertFalse(facts["mining_scope"])
        self.assertIsNone(facts["last_mined_at"])
        self.assertEqual([0.0] * 13, facts["weekly_mined_m3"])

    def test_mining_fleets_only_count_track_mining_fleets(self):
        self._fleet(1, self.main, 5, track_mining=True)
        self._fleet(2, self.main, 5, track_mining=False)
        facts = mining_facts([self.main], now=NOW)[801]
        self.assertEqual(1, facts["mining_fleets_90d"])
        self.assertIsNotNone(facts["last_mining_fleet_at"])

    def test_only_the_characters_passed_in_count(self):
        # The caller passes this corporation's characters; an alt elsewhere
        # isn't in the list, so its mining doesn't count.
        self._mined(self.main, self.veldspar, 1000, 3)
        self._mined(self.alt, self.scordite, 500, 10)
        facts = mining_facts([self.main], now=NOW)[801]
        self.assertEqual(100.0, facts["mined_m3_90d"])
