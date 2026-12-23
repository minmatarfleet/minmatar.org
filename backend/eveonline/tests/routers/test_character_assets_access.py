"""Who can open another pilot's ships: GET /characters/{id}/assets."""

from django.contrib.auth.models import Permission, User
from django.test import Client

from app.test import TestCase
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterAsset,
    EveCorporation,
)


class CharacterAssetsAccessTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.alliance = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            name="FL33T",
            ticker="FL33T",
        )
        self.ours = self._corporation(3001, self.alliance)
        self.other = self._corporation(3002, self.alliance)
        self.mine = self._character(1, self.ours, self.user)
        pilot = User.objects.create(username="pilot")
        self.corp_mate = self._character(2, self.ours, pilot)
        self.stranger = self._character(3, self.other, pilot)

    def _corporation(self, corporation_id, alliance):
        return EveCorporation.objects.create(
            corporation_id=corporation_id,
            name=f"Corp {corporation_id}",
            alliance=alliance,
        )

    def _character(self, character_id, corporation, user):
        character = EveCharacter.objects.create(
            character_id=character_id,
            character_name=f"Pilot {character_id}",
            corporation_id=corporation.corporation_id if corporation else None,
            user=user,
        )
        EveCharacterAsset.objects.create(
            type_id=587,
            type_name="Rifter",
            location_id=1,
            location_name="Hangar",
            character=character,
        )
        return character

    def _make_staff(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                codename="view_evecharacter",
                content_type__app_label="eveonline",
            )
        )

    def _status(self, character):
        return self.client.get(
            f"/api/eveonline/characters/{character.character_id}/assets",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        ).status_code

    def test_director_sees_own_corporation_only(self):
        self._make_staff()
        self.ours.directors.add(self.mine)
        self.assertEqual(self._status(self.corp_mate), 200)
        self.assertEqual(self._status(self.stranger), 403)

    def test_ceo_sees_own_corporation_only(self):
        self._make_staff()
        self.ours.ceo = self.mine
        self.ours.save()
        self.assertEqual(self._status(self.corp_mate), 200)
        self.assertEqual(self._status(self.stranger), 403)

    def test_staff_who_lead_no_corporation_see_nobody_else(self):
        self._make_staff()
        self.assertEqual(self._status(self.corp_mate), 403)

    def test_director_without_the_staff_permission_is_refused(self):
        self.ours.directors.add(self.mine)
        self.assertEqual(self._status(self.corp_mate), 403)

    def test_corporation_outside_the_alliance_gives_nothing(self):
        self._make_staff()
        outside = self._corporation(3003, None)
        outside.directors.add(self.mine)
        self.assertEqual(self._status(self._character(4, outside, None)), 403)

    def test_pilot_with_no_corporation_is_refused(self):
        self._make_staff()
        self.ours.directors.add(self.mine)
        self.assertEqual(self._status(self._character(5, None, None)), 403)

    def test_own_ships_and_superusers(self):
        self.assertEqual(self._status(self.mine), 200)
        self.assertEqual(self._status(self.stranger), 403)
        self.user.is_superuser = True
        self.user.save()
        self.assertEqual(self._status(self.stranger), 200)
