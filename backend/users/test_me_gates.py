"""GET /api/users/me/gates."""

from django.contrib.auth.models import Group, Permission, User
from django.db import connection
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext

from app.test import TestCase
from eveonline.constants import (
    HOLDING_CORPORATION_TICKER,
    MINMATAR_FLEET_ALLIANCE_ID,
)
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCorporation,
    EvePlayer,
)
from groups.features.registry import FEATURE_DEFINITIONS
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import AffiliationType, UserAffiliation
from tribes.models import Tribe, TribeGroup, TribeGroupChief
from users.helpers import get_user_permissions

URL = "/api/users/me/gates"


class MeGatesTestCase(TestCase):
    def setUp(self):
        super().setUp()
        clear_feature_cache()
        SyncCommand().handle()
        clear_feature_cache()
        self.client = Client()

    def tearDown(self):
        clear_feature_cache()

    def _get(self):
        return self.client.get(URL, HTTP_AUTHORIZATION=f"Bearer {self.token}")

    def test_requires_auth(self):
        self.assertEqual(self.client.get(URL).status_code, 401)

    def test_cold_feature_cache_costs_a_fixed_number_of_queries(self):
        """A request that rebuilds the feature snapshot (every 30 s in each
        worker) is as cheap as one that doesn't, plus the rebuild's four
        queries. Before #3529 the rebuild ran three more for every feature.
        """
        clear_feature_cache()
        with CaptureQueriesContext(connection) as cold:
            self.assertEqual(self._get().status_code, 200)
        with CaptureQueriesContext(connection) as warm:
            self.assertEqual(self._get().status_code, 200)
        # Measured: 15 for the request (auth, the pilot's
        # lookups, whether they are in the alliance, led corporations, led tribe groups) and 4 for the rebuild. Before it, the
        # rebuild added 3 for each of the registry's features. One of the 15
        # reads the pilot's tribe memberships, once, because a seeded group
        # (intel.scouts) is wired to a feature, and one reads the pilot's
        # auth groups, because a seeded group (Media Submitters, #3654) is. One reads which features
        # the pilot's characters were added to.
        self.assertEqual(len(warm), 15)
        self.assertEqual(len(cold), 19)

    def test_returns_features_and_legacy_permissions(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="fleets", codename="view_evefleet"
            )
        )
        response = self._get()
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn("fleets.view", body["features"])
        self.assertEqual(
            body["legacy"],
            {
                "permissions": sorted(get_user_permissions(self.user.id)),
                "is_superuser": False,
            },
        )
        self.assertIn("fleets.view_evefleet", body["legacy"]["permissions"])
        self.assertEqual(body["gate_source"], "legacy")

    def test_superuser_gets_every_feature(self):
        self.make_superuser()
        body = self._get().json()
        self.assertEqual(body["features"], sorted(FEATURE_DEFINITIONS))
        self.assertTrue(body["legacy"]["is_superuser"])

    def test_gate_source_follows_setting(self):
        for value in ("shadow", "features"):
            with override_settings(FRONTEND_GATE_SOURCE=value):
                self.assertEqual(self._get().json()["gate_source"], value)
        with override_settings(FRONTEND_GATE_SOURCE="typo"):
            self.assertEqual(self._get().json()["gate_source"], "legacy")

    def test_only_the_alliance_affiliation_is_an_alliance_member(self):
        self.assertIs(self._get().json()["is_alliance_member"], False)
        # In bulk, so that no signal hands out Discord roles.
        (group,) = Group.objects.bulk_create([Group(name="Affiliation")])
        (affiliation,) = AffiliationType.objects.bulk_create(
            [AffiliationType(name="Alliance", group=group, priority=1)]
        )
        UserAffiliation.objects.bulk_create(
            [UserAffiliation(user=self.user, affiliation=affiliation)]
        )
        for name, expected in (
            ("Alliance", True),
            ("Associate", False),
            ("Militia", False),
        ):
            AffiliationType.objects.update(name=name)
            with self.subTest(name):
                self.assertIs(
                    self._get().json()["is_alliance_member"], expected
                )

    def test_deleted_user_is_unauthorised(self):
        User.objects.filter(pk=self.user.pk).delete()
        self.assertEqual(self._get().status_code, 401)

    def test_led_corporations_lists_ceo_corp_first(self):
        alliance = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            name="FL33T",
            ticker="FL33T",
        )
        directed = EveCorporation.objects.create(
            corporation_id=98000010, name="Alpha Directed", alliance=alliance
        )
        led = EveCorporation.objects.create(
            corporation_id=98000011, name="Zulu Led", alliance=alliance
        )
        outside = EveCorporation.objects.create(
            corporation_id=98000012, name="Outside Corp"
        )
        holding = EveCorporation.objects.create(
            corporation_id=98000013,
            name="Holding",
            ticker=HOLDING_CORPORATION_TICKER,
            alliance=alliance,
        )
        character = EveCharacter.objects.create(
            character_id=3001, character_name="Boss", user=self.user
        )
        led.ceo = character
        led.save()
        directed.directors.add(character)
        outside.directors.add(character)
        holding.ceo = character
        holding.save()
        self.assertEqual(
            self._get().json()["led_corporations"],
            [
                {"corporation_id": 98000011, "name": "Zulu Led"},
                {"corporation_id": 98000010, "name": "Alpha Directed"},
            ],
        )

    def test_led_corporations_puts_primary_corporation_first(self):
        alliance = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            name="FL33T",
            ticker="FL33T",
        )
        earlier = EveCorporation.objects.create(
            corporation_id=98000020,
            name="Alpha Corp",
            alliance=alliance,
        )
        primary_corp = EveCorporation.objects.create(
            corporation_id=98000021,
            name="Zulu Corp",
            alliance=alliance,
        )
        main = EveCharacter.objects.create(
            character_id=4001,
            character_name="Main",
            user=self.user,
            corporation_id=primary_corp.corporation_id,
        )
        alt = EveCharacter.objects.create(
            character_id=4002,
            character_name="Alt",
            user=self.user,
            corporation_id=earlier.corporation_id,
        )
        primary_corp.ceo = main
        primary_corp.save()
        earlier.ceo = alt
        earlier.save()
        EvePlayer.objects.create(
            nickname="pilot",
            user=self.user,
            primary_character=main,
        )
        self.assertEqual(
            self._get().json()["led_corporations"],
            [
                {"corporation_id": 98000021, "name": "Zulu Corp"},
                {"corporation_id": 98000020, "name": "Alpha Corp"},
            ],
        )

    def test_led_tribe_groups_are_the_chiefs_own_active_ones(self):
        other = User.objects.create_user("other-chief")
        seat_tribe = Tribe.objects.create(name="Capitals", slug="capitals")
        own_tribe = Tribe.objects.create(
            name="Market", slug="market", chief=self.user
        )

        def group(tribe, name, chief=None, **fields):
            row = TribeGroup.objects.create(tribe=tribe, name=name, **fields)
            if chief:
                TribeGroupChief.objects.create(tribe_group=row, user=chief)
            return row

        dreads = group(seat_tribe, "Dreads", self.user)
        group(seat_tribe, "Carriers", other)
        group(seat_tribe, "Old", self.user, is_active=False)
        # The tribe's chief leads all its groups; a seat in one of them too
        # doesn't list it twice.
        freight = group(own_tribe, "Freight", self.user)
        self.assertEqual(
            self._get().json()["led_tribe_groups"],
            [
                {
                    "group_id": row.pk,
                    "tribe_id": row.tribe_id,
                    "name": row.name,
                }
                for row in (dreads, freight)
            ],
        )

    def test_the_executor_leads_the_groups_of_a_tribe_without_a_chief(self):
        EveCharacter.objects.create(
            character_id=777, character_name="Executor", user=self.user
        )
        chief = User.objects.create_user("tribe-chief")
        empty = Tribe.objects.create(name="Pulse", slug="pulse")
        led = Tribe.objects.create(name="Supply", slug="supply", chief=chief)
        scouts = TribeGroup.objects.create(tribe=empty, name="Scouts")
        TribeGroup.objects.create(tribe=led, name="Haulers")

        def names():
            return [
                row["name"] for row in self._get().json()["led_tribe_groups"]
            ]

        self.assertEqual([], names())
        with override_settings(ALLIANCE_EXECUTOR_CHARACTER_ID=777):
            # Migrations add more tribes that have no chief.
            found = names()
        self.assertIn(scouts.name, found)
        self.assertNotIn("Haulers", found)

    def test_led_tribe_groups_empty_for_members(self):
        self.assertEqual(self._get().json()["led_tribe_groups"], [])

    def test_led_corporations_empty_for_members(self):
        self.assertEqual(self._get().json()["led_corporations"], [])
