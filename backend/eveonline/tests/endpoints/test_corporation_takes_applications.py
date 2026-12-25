"""Opening and closing a corporation to new applications."""

import json

from django.contrib.auth.models import User
from django.db.models import signals
from django.test import Client

from app.test import TestCase
from app.testing import make_token
from audit.models import AuditEntry
from eveonline.models import EveCharacter, EveCorporation
from eveonline.tests.member_alliance import member_alliance

BASE = "/api/eveonline/corporations/corporations/98726134"


class CorporationTakesApplicationsTestCase(TestCase):
    def setUp(self):
        super().setUp()
        for uid in (
            "populate_eve_character_public_data",
            "populate_eve_character_private_data",
        ):
            signals.post_save.disconnect(sender=EveCharacter, dispatch_uid=uid)
        self.client = Client()
        self.corporation = EveCorporation.objects.create(
            corporation_id=98726134,
            name="Rattini Tribe",
            alliance=member_alliance(),
        )
        self.director_user = User.objects.create(username="director")
        director = EveCharacter.objects.create(
            character_id=2002,
            character_name="Director",
            user=self.director_user,
        )
        self.corporation.directors.add(director)
        self.member_user = User.objects.create(username="member")

    def _put(self, user, value):
        return self.client.put(
            f"{BASE}/takes_applications",
            data=json.dumps({"recruitment_active": value}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )

    def _access(self):
        return self.client.get(
            f"{BASE}/members/access",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.director_user)}",
        ).json()

    def test_a_director_closes_and_reopens(self):
        self.assertTrue(self._access()["recruitment_active"])
        for value in (False, True):
            response = self._put(self.director_user, value)
            self.assertEqual(200, response.status_code, response.content)
            self.assertEqual({"recruitment_active": value}, response.json())
            self.assertEqual(value, self._access()["recruitment_active"])

    def test_a_closed_corporation_refuses_an_application(self):
        self._put(self.director_user, False)
        response = self.client.post(
            "/api/applications/corporations/98726134/applications",
            data=json.dumps({"description": "Let me in"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.member_user)}",
        )
        self.assertEqual(400, response.status_code, response.content)
        self.assertIn("not taking applications", response.json()["detail"])

    def test_the_change_is_in_the_change_log(self):
        self._put(self.director_user, False)
        entry = AuditEntry.objects.latest("id")
        self.assertIn("takes applications", str(entry.changes))

    def test_a_member_is_refused(self):
        self.assertEqual(403, self._put(self.member_user, False).status_code)
        self.corporation.refresh_from_db()
        self.assertTrue(self.corporation.recruitment_active)
