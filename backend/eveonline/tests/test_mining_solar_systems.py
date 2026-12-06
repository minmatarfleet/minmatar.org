"""The mining sync loads each ledger system so the landing feed can place it."""

from datetime import timedelta
from unittest.mock import patch

import factory
from django.db.models import signals
from django.utils import timezone
from eveuniverse.models import (
    EveCategory,
    EveGroup,
    EveConstellation,
    EveRegion,
    EveSolarSystem,
    EveType,
)

from alliance.helpers.landing_week import build_week
from app.test import TestCase
from eveonline.helpers.characters.mining import _store_ledger_entries
from eveonline.models import EveCharacter

PILOT = 91000001
VELD = 1230
SYSTEM = 30002000


def _load_system(id):  # pylint: disable=redefined-builtin
    """Stands in for the ESI load: seeds the system and its region."""
    region, _ = EveRegion.objects.get_or_create(
        id=10000042, defaults={"name": "Metropolis"}
    )
    constellation, _ = EveConstellation.objects.get_or_create(
        id=20000300,
        defaults={
            "name": "Constellation",
            "eve_region": region,
            "position_x": 0.0,
            "position_y": 0.0,
            "position_z": 0.0,
        },
    )
    return (
        EveSolarSystem.objects.create(
            id=id,
            name="Test",
            eve_constellation=constellation,
            security_status=0.51,
            position_x=0.0,
            position_y=0.0,
            position_z=0.0,
        ),
        True,
    )


class MiningSolarSystemTests(TestCase):
    def setUp(self):
        with factory.django.mute_signals(signals.post_save, signals.pre_save):
            self.character = EveCharacter.objects.create(
                character_id=PILOT, character_name="Miner"
            )
        category = EveCategory.objects.create(
            id=25, name="Asteroid", published=True
        )
        group = EveGroup.objects.create(
            id=462, name="Veldspar", published=True, eve_category=category
        )
        EveType.objects.create(
            id=VELD,
            name="Veldspar",
            volume=0.1,
            published=True,
            eve_group=group,
        )
        self.today = timezone.now().date()

    def _sync(self, load):
        entries = [
            {
                "type_id": VELD,
                "date": self.today.isoformat(),
                "quantity": 100000,
                "solar_system_id": SYSTEM,
            }
        ]
        with patch(
            "eveonline.helpers.characters.mining.EveType.objects"
            ".get_or_create_esi",
            side_effect=lambda id: (EveType.objects.get(id=id), False),
        ), patch(
            "eveonline.helpers.characters.mining._ensure_type_materials"
        ), patch(
            "eveonline.helpers.characters.mining.EveSolarSystem.objects"
            ".get_or_create_esi",
            side_effect=load,
        ) as get_system:
            _store_ledger_entries(self.character, entries)
        return get_system

    def test_unloaded_system_is_loaded_and_the_feed_places_it(self):
        get_system = self._sync(_load_system)

        get_system.assert_called_once_with(id=SYSTEM)
        rows = build_week(timezone.now() + timedelta(minutes=1))["tabs"][
            "mining"
        ]
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]["undisclosed"])
        self.assertEqual(rows[0]["region"], "Metropolis")

    def test_loaded_system_is_not_fetched_again(self):
        _load_system(SYSTEM)

        get_system = self._sync(_load_system)

        get_system.assert_not_called()

    def test_failed_load_keeps_the_pilot_undisclosed(self):
        def fail(id):  # pylint: disable=redefined-builtin
            raise RuntimeError("ESI down")

        self._sync(fail)

        rows = build_week(timezone.now() + timedelta(minutes=1))["tabs"][
            "mining"
        ]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["undisclosed"])
        self.assertEqual(rows[0]["region"], "")
