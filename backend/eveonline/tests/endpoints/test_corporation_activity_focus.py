"""What a corporation's Members tab measures: PvP, mining or both (#3266)."""

import json

from django.contrib.auth.models import User
from django.db.models import signals
from django.test import Client

from app.test import TestCase
from app.testing import make_token
from eveonline.models import EveCharacter, EveCorporation
from eveonline.tests.member_alliance import member_alliance

BASE = "/api/eveonline/corporations/corporations/98726134"


class CorporationActivityFocusTestCase(TestCase):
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

    def _put(self, user, focus):
        return self.client.put(
            f"{BASE}/activity_focus",
            data=json.dumps({"activity_focus": focus}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )

    def _access(self, user):
        return self.client.get(
            f"{BASE}/members/access",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        ).json()

    def test_a_new_corporation_measures_pvp(self):
        self.assertEqual(
            "pvp", self._access(self.director_user)["activity_focus"]
        )

    def test_a_director_switches_to_mining(self):
        response = self._put(self.director_user, "mining")
        self.assertEqual(200, response.status_code, response.content)
        self.assertEqual({"activity_focus": "mining"}, response.json())
        self.assertEqual(
            "mining", self._access(self.director_user)["activity_focus"]
        )

    def test_a_member_is_refused(self):
        self.assertEqual(
            403, self._put(self.member_user, "mining").status_code
        )
        self.corporation.refresh_from_db()
        self.assertEqual("pvp", self.corporation.activity_focus)

    def test_an_unknown_focus_is_refused(self):
        self.assertEqual(
            422, self._put(self.director_user, "carebear").status_code
        )

    def test_another_corporations_director_is_refused(self):
        other = EveCorporation.objects.create(
            corporation_id=98726199, name="Other Corp"
        )
        other_user = User.objects.create(username="otherdirector")
        other.directors.add(
            EveCharacter.objects.create(
                character_id=2099,
                character_name="Other Director",
                user=other_user,
            )
        )
        self.assertEqual(403, self._put(other_user, "mining").status_code)
        self.corporation.refresh_from_db()
        self.assertEqual("pvp", self.corporation.activity_focus)

    def test_anonymous_is_refused(self):
        response = self.client.put(
            f"{BASE}/activity_focus",
            data=json.dumps({"activity_focus": "mining"}),
            content_type="application/json",
        )
        self.assertEqual(401, response.status_code)
        self.corporation.refresh_from_db()
        self.assertEqual("pvp", self.corporation.activity_focus)
