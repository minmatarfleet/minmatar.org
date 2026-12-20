"""What each fleet pilot count counts (issue #3407).

The fleet pages label every number with its scope: "pilots" fold characters
into one per account (the Participants tab), "characters" count every
character tracked in the fleet (the Numbers card and the history list).
"""

from types import SimpleNamespace

from django.contrib.auth.models import User

from app.test import TestCase
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter
from fleets.endpoints.metrics.get_fleet_metrics import get_fleet_metrics
from fleets.helpers.fights.serve import pilot_numbers
from fleets.models import EveFleetInstance, EveFleetInstanceMember
from fleets.tests import (
    disconnect_fleet_signals,
    make_test_fleet,
    setup_fleet_reference_data,
)


class FleetCountScopesTestCase(TestCase):
    def setUp(self):
        super().setUp()
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        self.fc_user = User.objects.create(username="fc")
        fc = EveCharacter.objects.create(
            character_id=2001, character_name="The FC", user=self.fc_user
        )
        set_primary_character(self.fc_user, fc)
        self.fleet = make_test_fleet("Counted fleet", self.fc_user)
        first = EveFleetInstance.objects.create(id=9101, eve_fleet=self.fleet)
        second = EveFleetInstance.objects.create(id=9102, eve_fleet=self.fleet)
        # 3001 is tracked in both instances; 3002 only in the first.
        self._member(first, 3001)
        self._member(first, 3002)
        self._member(second, 3001)

    def _member(self, instance, character_id):
        EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=character_id,
            character_name=f"Pilot {character_id}",
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=587,
            ship_name="Rifter",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            squad_id=1,
            wing_id=1,
        )

    def test_metrics_characters_count_each_character_once(self):
        status, metrics = get_fleet_metrics(
            SimpleNamespace(
                user=User.objects.create(username="viewer", is_superuser=True)
            ),
            fleet_id=self.fleet.id,
        )

        self.assertEqual(200, status)
        self.assertEqual(1, len(metrics))
        self.assertEqual(2, metrics[0].characters)
        # members keeps its old meaning: one per member row.
        self.assertEqual(3, metrics[0].members)

    def test_our_pilots_count_characters_across_instances(self):
        numbers = pilot_numbers(self.fleet, None, opsec=False)

        self.assertEqual(2, numbers["our_pilots"])
        self.assertIsNone(numbers["hostile_pilots"])

    def test_our_pilots_count_alts_of_one_account_separately(self):
        user = User.objects.create(username="alts")
        for character_id in (3001, 3002):
            EveCharacter.objects.create(
                character_id=character_id,
                character_name=f"Pilot {character_id}",
                user=user,
            )

        numbers = pilot_numbers(self.fleet, None, opsec=False)

        # Two characters of one account: one pilot on the Participants tab,
        # two characters on the Numbers card.
        self.assertEqual(2, numbers["our_pilots"])


class OurPilotsOpsecTestCase(TestCase):
    """Owner decision 2026-12-07: the Numbers card's our pilots leaves out
    capital and cyno pilots the way the Participants tab does."""

    def setUp(self):
        super().setUp()
        # pylint: disable=import-outside-toplevel
        from fleets.test_fleet_participants import _seed_hulls

        disconnect_fleet_signals()
        setup_fleet_reference_data()
        _seed_hulls()
        self.fc_user = User.objects.create(username="fc")
        self.fleet = make_test_fleet("Capital fleet", self.fc_user)
        instance = EveFleetInstance.objects.create(
            id=9201, eve_fleet=self.fleet
        )
        for character_id, ship_type_id, ship_name in (
            (3101, 644, "Typhoon"),
            (3102, 644, "Typhoon"),
            (3103, 19722, "Naglfar"),
        ):
            EveFleetInstanceMember.objects.create(
                eve_fleet_instance=instance,
                character_id=character_id,
                character_name=f"Pilot {character_id}",
                role="squad_member",
                role_name="Squad Member",
                ship_type_id=ship_type_id,
                ship_name=ship_name,
                solar_system_id=30002537,
                solar_system_name="Amamake",
                squad_id=1,
                wing_id=1,
            )

    def test_our_pilots_opsec_leaves_out_capital_pilots(self):
        numbers = pilot_numbers(self.fleet, None, opsec=True)

        self.assertEqual(2, numbers["our_pilots"])

    def test_our_pilots_without_opsec_counts_capital_pilots(self):
        numbers = pilot_numbers(self.fleet, None, opsec=False)

        self.assertEqual(3, numbers["our_pilots"])

    def test_opsec_for_a_regular_viewer_and_a_strategic_fc(self):
        # pylint: disable=import-outside-toplevel
        from fleets.helpers.fights.serve import opsec_for
        from fleets.test_fleet_participants import _strategic_fc

        self.assertTrue(opsec_for(self.fc_user))
        self.assertFalse(opsec_for(_strategic_fc()))
