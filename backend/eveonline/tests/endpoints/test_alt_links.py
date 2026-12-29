"""Which alt belongs to which main is shown only to the people who need it."""

from django.contrib.auth.models import User
from django.db.models import signals
from django.test import Client
from esi.models import Token

from app.test import TestCase
from app.testing import make_community_member, make_token
from eveonline.helpers.characters import set_primary_character
from eveonline.helpers.corporations.about import activity_pilots
from eveonline.helpers.corporations.kills import RecentKills
from eveonline.models import EveCharacter, EveCorporation
from eveonline.tests.member_alliance import member_alliance
from tribes.models import Tribe, TribeGroup, TribeGroupMembership

CORP_ID = 98726135
CORP_URL = f"/api/eveonline/corporations/corporations/{CORP_ID}"
CHARACTERS_URL = "/api/eveonline/characters/"


class AltLinksTestCase(TestCase):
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
            name="Scout Corp",
            alliance=member_alliance(),
        )
        self.owner = User.objects.create(username="owner")
        self.main = self._character(self.owner, 5001, "Victim Main", 1)
        self.alt = self._character(
            self.owner, 5002, "Secret Scout Alt", CORP_ID
        )
        set_primary_character(self.owner, self.main)

    def _character(self, user, character_id, name, corporation_id):
        token = Token.objects.create(user=user, character_id=character_id)
        return EveCharacter.objects.create(
            character_id=character_id,
            character_name=name,
            user=user,
            token=token,
            corporation_id=corporation_id,
        )

    def _get(self, url, user):
        return self.client.get(
            url, HTTP_AUTHORIZATION=f"Bearer {make_token(user)}"
        )

    def test_an_unknown_corporation_is_not_found(self):
        response = self._get(f"{CORP_URL}9", self.owner)
        self.assertEqual(404, response.status_code)

    def test_a_login_outside_the_community_sees_no_roster(self):
        stranger = User.objects.create(username="stranger")
        self.assertEqual([], self._get(CORP_URL, stranger).json()["members"])

    def test_a_community_member_sees_names_only(self):
        pilot = User.objects.create(username="pilot")
        make_community_member(pilot)
        self.alt.exempt = True
        self.alt.save()
        (row,) = self._get(CORP_URL, pilot).json()["members"]
        self.assertEqual("Secret Scout Alt", row["character_name"])
        self.assertFalse(row["registered"])
        self.assertFalse(row["exempt"])
        self.assertIsNone(row["primary_character_id"])
        self.assertIsNone(row["primary_character_name"])

    def test_a_recruiter_sees_who_signed_up(self):
        recruiter = User.objects.create(username="recruiter")
        self.corporation.recruiters.add(
            self._character(recruiter, 5004, "Scout Recruiter", 1)
        )
        (row,) = self._get(CORP_URL, recruiter).json()["members"]
        self.assertTrue(row["registered"])

    def test_corp_leadership_sees_the_main(self):
        ceo = User.objects.create(username="ceo")
        self.corporation.ceo = self._character(ceo, 5003, "Boss", 1)
        self.corporation.save()
        members = self._get(CORP_URL, ceo).json()["members"]
        self.assertEqual("Victim Main", members[0]["primary_character_name"])

    def test_holders_of_the_alliance_wide_member_lists_see_the_main(self):
        admin = User.objects.create(username="admin", is_superuser=True)
        members = self._get(CORP_URL, admin).json()["members"]
        self.assertEqual(5001, members[0]["primary_character_id"])

    def test_primary_character_id_only_resolves_to_the_callers_account(self):
        stranger = User.objects.create(username="stranger")
        response = self._get(
            f"{CHARACTERS_URL}?primary_character_id=5001", stranger
        )
        self.assertEqual(404, response.status_code)
        response = self._get(
            f"{CHARACTERS_URL}?primary_character_id=5002", stranger
        )
        self.assertEqual(404, response.status_code)

    def test_primary_character_id_still_lists_your_own_characters(self):
        response = self._get(
            f"{CHARACTERS_URL}?primary_character_id=5001", self.owner
        )
        self.assertEqual(200, response.status_code)
        self.assertEqual(
            {"Victim Main", "Secret Scout Alt"},
            {row["character_name"] for row in response.json()},
        )

    def test_public_leadership_names_the_role_holder_not_its_main(self):
        self.corporation.directors.add(self.alt)
        payload = self.client.get(f"{CORP_URL}/info").json()
        names = [row["character_name"] for row in payload["leadership"]]
        self.assertEqual(["Secret Scout Alt"], names)

    def test_a_hidden_roster_group_is_not_counted_per_corporation(self):
        tribe = Tribe.objects.create(name="Pulse", slug="pulse-alt-links")
        visible = TribeGroup.objects.create(
            tribe=tribe, name="Mining", code="mining", is_active=True
        )
        hidden = TribeGroup.objects.create(
            tribe=tribe,
            name="Dreads",
            code="dreads",
            is_active=True,
            roster_hidden=True,
        )
        for group in (visible, hidden):
            TribeGroupMembership.objects.create(
                user=self.owner,
                tribe_group=group,
                status=TribeGroupMembership.STATUS_ACTIVE,
            )
        counted = activity_pilots([self.alt], RecentKills([]))
        self.assertEqual((1, 0), (counted["mining"], counted["capitals"]))
