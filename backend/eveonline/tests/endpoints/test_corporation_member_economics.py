"""Per-pilot mining and buyback figures are for corp leadership (#3266)."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.db.models import signals
from django.test import Client

from app.test import TestCase
from app.testing import make_token
from eveonline.models import EveCharacter, EveCorporation
from eveonline.tests.member_alliance import member_alliance
from groups.helpers import PEOPLE_TEAM

CORP_ID = 98726135
BASE = f"/api/eveonline/corporations/corporations/{CORP_ID}"
MEMBER_ID = 3003
STATS = {
    "mining_facts": {
        MEMBER_ID: {
            "mined_m3_90d": 12000.0,
            "mining_days_90d": 9,
            "weekly_mined_m3": [1000.0],
            "mining_scope": True,
        }
    },
    "buyback_facts": {
        MEMBER_ID: {
            "buyback_contracts_90d": 3,
            "buyback_isk_90d": 450_000_000,
            "weekly_buyback_isk": [450_000_000],
        }
    },
}


class MemberEconomicsTestCase(TestCase):
    def setUp(self):
        super().setUp()
        for uid in (
            "populate_eve_character_public_data",
            "populate_eve_character_private_data",
        ):
            signals.post_save.disconnect(sender=EveCharacter, dispatch_uid=uid)
        self.client = Client()
        self.corporation = EveCorporation.objects.create(
            corporation_id=CORP_ID,
            name="Mining Corp",
            alliance=member_alliance(),
        )
        self.ceo = self._user("ceo", 3001)
        self.corporation.ceo = self.ceo.character
        self.corporation.save()
        self.director = self._user("director", 3002)
        self.corporation.directors.add(self.director.character)
        self.member = self._user("member", MEMBER_ID, corporation_id=CORP_ID)
        self.recruiter = self._user("recruiter", 3004)
        self.corporation.recruiters.add(self.recruiter.character)
        self.people = self._user("people", 3005)
        other = EveCorporation.objects.create(
            corporation_id=98726136,
            name="Other Corp",
            alliance=member_alliance(),
        )
        self.other_director = self._user("otherdirector", 3006)
        other.directors.add(self.other_director.character)
        for target in (
            "eveonline.endpoints.corporations.get_corp_member_details.corporation_stats",
            "eveonline.endpoints.corporations.get_corp_member_top.corporation_stats",
        ):
            stats = patch(target, return_value=STATS)
            stats.start()
            self.addCleanup(stats.stop)
        teams = patch(
            "eveonline.helpers.corporations.permissions.user_in_team",
            side_effect=lambda user, team: (
                team == PEOPLE_TEAM and user.pk == self.people.pk
            ),
        )
        teams.start()
        self.addCleanup(teams.stop)

    def _user(self, name, character_id, corporation_id=None):
        user = User.objects.create(username=name)
        user.character = EveCharacter.objects.create(
            character_id=character_id,
            character_name=name.title(),
            user=user,
            corporation_id=corporation_id,
        )
        return user

    def _get(self, user, path):
        return self.client.get(
            f"{BASE}{path}", HTTP_AUTHORIZATION=f"Bearer {make_token(user)}"
        )

    def _member_row(self, user):
        response = self._get(user, "/members")
        self.assertEqual(response.status_code, 200, response.content)
        return next(
            row for row in response.json() if row["character_id"] == MEMBER_ID
        )

    def test_ceo_and_director_see_the_figures(self):
        for user in (self.ceo, self.director):
            with self.subTest(user.username):
                row = self._member_row(user)
                self.assertEqual(row["buyback_isk_90d"], 450_000_000)
                self.assertEqual(row["mined_m3_90d"], 12000.0)
                top = self._get(user, "/members/top?metric=buyback").json()
                self.assertEqual(top["metric"], "buyback")
                access = self._get(user, "/members/access").json()
                self.assertTrue(access["can_view_economics"])

    def test_recruiters_and_the_people_team_see_the_tab_without_them(self):
        for user in (self.recruiter, self.people):
            with self.subTest(user.username):
                row = self._member_row(user)
                for field in (
                    "buyback_isk_90d",
                    "buyback_contracts_90d",
                    "weekly_buyback_isk",
                    "mined_m3_90d",
                    "mining_days_90d",
                    "weekly_mined_m3",
                ):
                    self.assertIsNone(row[field], field)
                # Whether the token can read mining isn't a figure.
                self.assertTrue(row["mining_scope"])
                top = self._get(user, "/members/top?metric=buyback").json()
                self.assertEqual(top["metric"], "fleets")
                self.assertNotIn("450000000", str(top))
                access = self._get(user, "/members/access").json()
                self.assertFalse(access["can_view_economics"])

    def test_a_member_and_another_corps_director_are_refused(self):
        for user in (self.member, self.other_director):
            with self.subTest(user.username):
                self.assertEqual(self._get(user, "/members").status_code, 403)
                self.assertEqual(
                    self._get(user, "/members/top?metric=buyback").status_code,
                    403,
                )
