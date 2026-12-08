"""Roster and membership lists must not look up each member's main
one query at a time."""

import jwt
from django.conf import settings
from django.contrib.auth.models import User
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext

from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter
from tribes.models import Tribe, TribeGroup, TribeGroupMembership
from tribes.models import TribeGroupChief

BASE_URL = "/api/tribes"


def _bearer(user: User) -> str:
    token = jwt.encode({"user_id": user.pk}, settings.SECRET_KEY, "HS256")
    return f"Bearer {token}"


class TribeListQueryCountTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Supply", slug="supply")
        self.group = TribeGroup.objects.create(
            tribe=self.tribe, name="Mining", roster_hidden=True
        )
        self.chief = User.objects.create_user(username="chief")
        TribeGroupChief.objects.create(
            tribe_group=self.group, region="US", user=self.chief
        )
        self.members = 0

    def add_members(self, count: int):
        for _ in range(count):
            i = self.members
            self.members += 1
            user = User.objects.create_user(username=f"m{i}")
            char = EveCharacter.objects.create(
                character_id=50000 + i,
                character_name=f"Member {i}",
                user=user,
                corporation_id=98000001,
            )
            set_primary_character(user, char)
            TribeGroupMembership.objects.create(
                user=user,
                tribe_group=self.group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )

    def count_queries(self, url: str) -> tuple[int, list]:
        # Warm per-process caches (feature gates) so only the list counts.
        self.client.get(url, HTTP_AUTHORIZATION=_bearer(self.chief))
        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get(
                url, HTTP_AUTHORIZATION=_bearer(self.chief)
            )
        self.assertEqual(response.status_code, 200)
        return len(ctx.captured_queries), response.json()

    def assert_constant(self, url: str):
        self.add_members(2)
        few, body = self.count_queries(url)
        self.assertEqual(len(body), 2)
        self.add_members(4)
        many, body = self.count_queries(url)
        self.assertEqual(len(body), 6)
        self.assertEqual(few, many)
        return body

    def test_roster_queries_do_not_grow_with_members(self):
        body = self.assert_constant(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/roster"
        )
        self.assertEqual(
            sorted(row["primary_character_name"] for row in body),
            [f"Member {i}" for i in range(6)],
        )

    def test_membership_list_queries_do_not_grow_with_members(self):
        body = self.assert_constant(
            f"{BASE_URL}/{self.tribe.pk}/groups/{self.group.pk}/memberships"
        )
        self.assertEqual(
            sorted(row["primary_character_name"] for row in body),
            [f"Member {i}" for i in range(6)],
        )


class TribeGroupsRequirementsQueryCountTest(TestCase):
    """GET /api/tribes/{id}/groups serializes every group's requirements
    from the prefetch: more groups and requirements, same queries (#3276)."""

    def setUp(self):
        # pylint: disable=import-outside-toplevel
        from eveuniverse.models import EveCategory, EveGroup, EveType

        from eveonline.models import EveLocation
        from groups.helpers.feature_access import clear_feature_cache

        # The feature cache lives for the whole process: without this, a
        # tribes.apply feature an earlier test cached leaks in here.
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        self.client = Client()
        self.tribe = Tribe.objects.create(name="Capitals", slug="capitals")
        ships = EveGroup.objects.create(
            id=485,
            name="Dreadnought",
            published=True,
            eve_category=EveCategory.objects.create(
                id=6, name="Ship", published=True
            ),
        )
        skills = EveGroup.objects.create(
            id=257,
            name="Spaceship Command",
            published=True,
            eve_category=EveCategory.objects.create(
                id=16, name="Skill", published=True
            ),
        )
        self.ship = EveType.objects.create(
            id=19722, name="Naglfar", eve_group=ships, published=True
        )
        self.skill = EveType.objects.create(
            id=20525,
            name="Minmatar Dreadnought",
            eve_group=skills,
            published=True,
        )
        self.staging = EveLocation.objects.create(
            location_id=1022167642188,
            location_name="Amamake - Staging",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            short_name="Amamake",
            staging_active=True,
        )
        self.groups = 0

    def add_groups(self, count: int):
        # pylint: disable=import-outside-toplevel
        from tribes.models import (
            TribeGroupRequirement,
            TribeGroupRequirementAssetType,
            TribeGroupRequirementSkill,
        )

        for _ in range(count):
            self.groups += 1
            group = TribeGroup.objects.create(
                tribe=self.tribe, name=f"Group {self.groups}"
            )
            for _ in range(2):
                requirement = TribeGroupRequirement.objects.create(
                    tribe_group=group
                )
                asset = TribeGroupRequirementAssetType.objects.create(
                    requirement=requirement, eve_type=self.ship
                )
                asset.locations.add(self.staging)
                TribeGroupRequirementSkill.objects.create(
                    requirement=requirement,
                    eve_type=self.skill,
                    minimum_level=4,
                )

    def count_queries(self) -> tuple[int, list]:
        # Signed out: the public list. (Signed in, each group still looks
        # up the viewer's pending chief offer and apply access; not the
        # requirements this test is about.)
        url = f"{BASE_URL}/{self.tribe.pk}/groups"
        self.client.get(url)
        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return len(ctx.captured_queries), response.json()

    def test_groups_list_queries_do_not_grow_with_requirements(self):
        self.add_groups(1)
        few, body = self.count_queries()
        self.assertEqual(len(body), 1)
        self.add_groups(3)
        many, body = self.count_queries()
        self.assertEqual(len(body), 4)
        self.assertEqual(few, many)
        requirement = body[0]["requirements"][0]
        self.assertEqual(
            requirement["asset_types"][0]["location_ids"], [1022167642188]
        )
        self.assertEqual(
            requirement["qualifying_skills"][0]["minimum_level"], 4
        )

    def test_inherited_affiliations_are_looked_up_once(self):
        """Groups without their own allowlist inherit tribes.apply's: its
        affiliations are looked up once per list, not once per group."""
        # pylint: disable=import-outside-toplevel
        from django.contrib.auth.models import Group

        from discord.testing import without_discord_group_sync
        from groups.helpers.feature_access import clear_feature_cache
        from groups.features.types import FeatureScope
        from groups.models import AffiliationType, PilotFeature

        feature = PilotFeature.objects.create(
            code="tribes.apply",
            label="Apply",
            scope=FeatureScope.AFFILIATION,
        )
        with without_discord_group_sync():
            for priority, name in enumerate(("Associate", "Alliance")):
                feature.affiliations.add(
                    AffiliationType.objects.create(
                        name=name,
                        group=Group.objects.create(name=name),
                        priority=priority,
                    )
                )
        clear_feature_cache()
        self.add_groups(1)
        few, body = self.count_queries()
        self.add_groups(3)
        many, body = self.count_queries()
        self.assertEqual(few, many)
        self.assertEqual(len(body), 4)
        for group in body:
            self.assertEqual(
                [a["name"] for a in group["allowed_affiliations"]],
                ["Alliance", "Associate"],
            )
