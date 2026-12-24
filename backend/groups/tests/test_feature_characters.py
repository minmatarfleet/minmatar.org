"""The characters added to a feature in testing, on Ships and Ship orders."""

from unittest.mock import patch

from django.contrib.auth.models import Group, Permission, User
from django.db.models import signals

from app.test import TestCase
from audit.models import AuditEntry
from campaigns.services.coordinators import NotFound
from eveonline.models import EveCharacter
from groups.helpers.feature_access import (
    can_use_feature,
    clear_feature_cache,
    feature_denial_reason,
    get_user_feature_codes,
    pilots_given_feature,
)
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import (
    AffiliationType,
    FeatureCharacter,
    PilotFeature,
    UserAffiliation,
    UserCommunityStatus,
)

SHIPS = "freight.ships"
ORDERS = "market.ship_orders"
LOOKUP = "groups.helpers.feature_characters.lookup"


class FeatureCharactersTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.auth = {"Authorization": f"Bearer {self.token}"}
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        self.alliance = AffiliationType.objects.create(
            name="Alliance",
            group=Group.objects.create(name="Alliance Group"),
            priority=10,
        )
        SyncCommand().handle()
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        self.pilot = User.objects.create(username="pilot")
        UserAffiliation.objects.create(
            user=self.pilot, affiliation=self.alliance
        )
        self._character(self.pilot, 9001, "Halla Brekk")
        self._character(self.pilot, 9002, "Halla Alt")
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="freight",
                codename="change_evefreightroute",
            )
        )

    def _character(self, user, character_id, name):
        return EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=user
        )

    def _url(self, code=SHIPS, character_id=None):
        url = f"/api/features/{code}/characters"
        return f"{url}/{character_id}" if character_id else url

    def _add(self, name, code=SHIPS):
        return self.client.post(
            self._url(code),
            {"character_name": name},
            content_type="application/json",
            headers=self.auth,
        )

    def _get(self, code=SHIPS):
        return self.client.get(self._url(code), headers=self.auth)

    def _superuser(self):
        self.user.is_superuser = True
        self.user.save()

    def test_adding_one_character_lets_its_pilot_in(self):
        self.assertFalse(can_use_feature(self.pilot, SHIPS))
        response = self._add(" halla alt ")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            response.json(),
            [{"character_id": 9002, "character_name": "Halla Alt"}],
        )
        self.assertEqual(self._get().json(), response.json())
        self.assertTrue(can_use_feature(self.pilot, SHIPS))
        self.assertIn(SHIPS, get_user_feature_codes(self.pilot))
        self.assertEqual(pilots_given_feature(SHIPS), {self.pilot.pk})
        # Only this feature.
        self.assertFalse(can_use_feature(self.pilot, ORDERS))
        self.assertEqual(pilots_given_feature(ORDERS), set())

    def test_adding_twice_keeps_one_entry(self):
        self._add("Halla Brekk")
        self.assertEqual(len(self._add("Halla Brekk").json()), 1)
        self.assertEqual(AuditEntry.objects.count(), 1)

    def test_a_character_not_on_the_site_gets_in_after_signing_in(self):
        with patch(
            LOOKUP,
            return_value={"character_id": 77, "character_name": "New Pilot"},
        ):
            self.assertEqual(self._add("new pilot").status_code, 200)
        self.assertEqual(pilots_given_feature(SHIPS), set())
        late = User.objects.create(username="late")
        self.assertFalse(can_use_feature(late, SHIPS))
        self._character(late, 77, "New Pilot")
        self.assertTrue(can_use_feature(late, SHIPS))

    def test_a_name_nobody_has_is_refused(self):
        with patch(LOOKUP, side_effect=NotFound("Nobody Real")):
            response = self._add("Nobody Real")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Nobody Real", response.json()["detail"])
        self.assertEqual(self._add("  ").status_code, 400)
        self.assertFalse(FeatureCharacter.objects.exists())

    def test_removing_a_character_closes_the_feature_at_once(self):
        self._add("Halla Brekk")
        self._add("Halla Alt")
        response = self.client.delete(
            self._url(character_id=9001), headers=self.auth
        )
        self.assertEqual(
            [row["character_id"] for row in response.json()], [9002]
        )
        # Still in through the other character.
        self.assertTrue(can_use_feature(self.pilot, SHIPS))
        for _ in range(2):
            response = self.client.delete(
                self._url(character_id=9002), headers=self.auth
            )
            self.assertEqual(response.json(), [])
        self.assertFalse(can_use_feature(self.pilot, SHIPS))
        self.assertEqual(pilots_given_feature(SHIPS), set())
        self.assertEqual(AuditEntry.objects.count(), 4)

    def test_only_managers_read_and_change_the_list(self):
        self.user.user_permissions.clear()
        self.assertEqual(self._get().status_code, 403)
        self.assertEqual(self._add("Halla Brekk").status_code, 403)
        FeatureCharacter.objects.create(
            code=SHIPS, character_id=9001, character_name="Halla Brekk"
        )
        response = self.client.delete(
            self._url(character_id=9001), headers=self.auth
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(FeatureCharacter.objects.count(), 1)

    def test_ship_orders_list_is_for_superusers(self):
        """Freight managers have no say in Market."""
        self.assertEqual(self._get(ORDERS).status_code, 403)
        self.assertEqual(self._add("Halla Brekk", ORDERS).status_code, 403)
        self._superuser()
        self.assertEqual(self._add("Halla Brekk", ORDERS).status_code, 200)
        self.assertTrue(can_use_feature(self.pilot, ORDERS))

    def test_other_features_have_no_list(self):
        self._superuser()
        for code in ("campaigns.view", "freight.manage", "nope"):
            with self.subTest(code=code):
                self.assertEqual(self._get(code).status_code, 404)
                self.assertEqual(
                    self._add("Halla Brekk", code).status_code, 404
                )

    def test_a_pilot_on_leave_waits(self):
        self._add("Halla Brekk")
        UserCommunityStatus.objects.create(user=self.pilot, status="on_leave")
        pilot = User.objects.get(pk=self.pilot.pk)
        self.assertFalse(can_use_feature(pilot, SHIPS))
        self.assertEqual(feature_denial_reason(pilot, SHIPS), "on_leave")
        self.assertEqual(pilots_given_feature(SHIPS), set())

    def test_a_wired_group_lets_nobody_in(self):
        """The groups these features used before are ignored everywhere."""
        testers = Group.objects.create(name="Ships Testers")
        PilotFeature.objects.get(code=SHIPS).auth_groups.add(testers)
        self.pilot.groups.add(testers)
        clear_feature_cache()
        self.assertFalse(can_use_feature(self.pilot, SHIPS))
        self.assertEqual(pilots_given_feature(SHIPS), set())

    def test_wiring_the_alliance_opens_it_to_everyone(self):
        PilotFeature.objects.get(code=SHIPS).affiliations.add(self.alliance)
        clear_feature_cache()
        self.assertTrue(can_use_feature(self.pilot, SHIPS))
        self.assertFalse(can_use_feature(self.user, SHIPS))
        self.assertEqual(pilots_given_feature(SHIPS), {self.pilot.pk})
