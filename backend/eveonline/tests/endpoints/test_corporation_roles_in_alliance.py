"""A CEO, director or recruiter gets corporation admin only while the
corporation is in the alliance."""

from django.contrib.auth.models import User
from django.db.models import signals
from django.test import Client

from app.test import TestCase
from app.testing import make_token
from eveonline.helpers.corporations.applications import can_review_applications
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
    can_manage_corporation,
    can_manage_corporation_projects,
    can_promote_corporation_trials,
    can_view_alt_links,
    can_view_corporation_members,
    can_view_member_characters,
    can_view_member_economics,
    user_is_tracked_ceo,
)
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from eveonline.tests.member_alliance import member_alliance

CORP_ID = 98726140
BASE = "/api/eveonline/corporations"
CORP_URL = f"{BASE}/corporations/{CORP_ID}"
LEADER_CHECKS = (
    can_edit_corporation_settings,
    can_manage_corporation,
    can_manage_corporation_projects,
    can_promote_corporation_trials,
    can_review_applications,
    can_view_alt_links,
    can_view_corporation_members,
    can_view_member_characters,
    can_view_member_economics,
)
RECRUITER_CHECKS = (
    can_review_applications,
    can_view_alt_links,
    can_view_corporation_members,
    can_view_member_characters,
)


class RolesInAllianceTestCase(TestCase):
    def setUp(self):
        super().setUp()
        for uid in (
            "populate_eve_character_public_data",
            "populate_eve_character_private_data",
        ):
            signals.post_save.disconnect(sender=EveCharacter, dispatch_uid=uid)
        self.client = Client()
        self.ceo = User.objects.create(username="ceo")
        self.director = User.objects.create(username="director")
        self.recruiter = User.objects.create(username="recruiter")
        self.corporation = EveCorporation.objects.create(
            corporation_id=CORP_ID,
            name="Drifting Corp",
            ceo=self._character(self.ceo, 7001),
        )
        self.corporation.directors.add(self._character(self.director, 7002))
        self.corporation.recruiters.add(self._character(self.recruiter, 7003))

    def _character(self, user, character_id):
        return EveCharacter.objects.create(
            character_id=character_id,
            character_name=user.username,
            user=user,
            corporation_id=CORP_ID,
        )

    def _join(self, alliance):
        self.corporation.alliance = alliance
        self.corporation.save()

    def _status(self, path, user):
        return self.client.get(
            f"{CORP_URL}/{path}",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        ).status_code

    def _managed(self, user):
        return self.client.get(
            f"{BASE}/managed", HTTP_AUTHORIZATION=f"Bearer {make_token(user)}"
        ).json()

    def test_roles_outside_the_alliance_open_nothing(self):
        other = EveAlliance.objects.create(alliance_id=99000001, name="Other")
        for alliance in (None, other):
            self._join(alliance)
            for user in (self.ceo, self.director, self.recruiter):
                for check in LEADER_CHECKS:
                    with self.subTest(alliance, user=user, check=check):
                        self.assertFalse(check(user, self.corporation))
                self.assertEqual(403, self._status("members", user))
                self.assertEqual(403, self._status("admin", user))
                self.assertEqual([], self._managed(user))

    def test_roles_in_the_alliance_open_corporation_admin(self):
        self._join(member_alliance())
        for user in (self.ceo, self.director):
            for check in LEADER_CHECKS:
                with self.subTest(user=user, check=check):
                    self.assertTrue(check(user, self.corporation))
            self.assertEqual(200, self._status("members", user))
            self.assertEqual([CORP_ID], self._managed(user))
        for check in RECRUITER_CHECKS:
            with self.subTest(user=self.recruiter, check=check):
                self.assertTrue(check(self.recruiter, self.corporation))
        self.assertFalse(
            can_edit_corporation_settings(self.recruiter, self.corporation)
        )
        self.assertEqual(200, self._status("members", self.recruiter))
        self.assertEqual([], self._managed(self.recruiter))

    def test_superusers_reach_every_corporation(self):
        admin = User.objects.create(username="admin", is_superuser=True)
        self.assertEqual(200, self._status("members", admin))
        self.assertEqual(200, self._status("admin", admin))

    def test_a_tracked_corporations_ceo_still_answers_its_departures(self):
        self.assertFalse(user_is_tracked_ceo(self.ceo, self.corporation))
        self.corporation.track_exits = True
        self.assertTrue(user_is_tracked_ceo(self.ceo, self.corporation))
        self.assertFalse(user_is_tracked_ceo(self.director, self.corporation))
        self.assertFalse(can_manage_corporation(self.ceo, self.corporation))
