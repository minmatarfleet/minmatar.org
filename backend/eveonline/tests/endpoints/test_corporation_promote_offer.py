"""The Members tab offers Promote only where the promote endpoints allow it
(#4093)."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext

from alliance.tests.test_bulk_status import (
    CORP_ID,
    OTHER_CORP_ID,
    MembersTabTestCase,
    setUpModule,
    tearDownModule,
)
from app.testing import make_token
from eveonline.constants import (
    HOLDING_CORPORATION_TICKER,
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)
from eveonline.endpoints.corporations.get_corp_member_details import (
    promotable_user_ids,
)
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCorporation,
    EvePlayer,
)
from groups.models import UserCommunityStatus

__all__ = ["setUpModule", "tearDownModule"]

MEMBERS_URL = f"/api/eveonline/corporations/corporations/{CORP_ID}/members"


class PromoteOfferTestCase(MembersTabTestCase):
    def _parked(self, username="elsewhere", character_id=4002):
        """A trial pilot whose main is in another corporation, with an alt
        in this one."""
        user = self._trial(username, character_id, "Main Away", OTHER_CORP_ID)
        EveCharacter.objects.create(
            character_id=character_id + 100,
            character_name="Alt Here",
            user=user,
            corporation_id=CORP_ID,
        )
        return user

    def _rows(self, viewer):
        response = self.client.get(
            MEMBERS_URL, HTTP_AUTHORIZATION=f"Bearer {make_token(viewer)}"
        )
        self.assertEqual(response.status_code, 200, response.content)
        return {row["character_id"]: row for row in response.json()}

    def test_a_trial_pilot_with_their_main_here_can_be_promoted(self):
        self._trial("here", 4001, "Main Here")
        self.assertTrue(self._rows(self.director)[4001]["can_promote"])

    def test_a_trial_pilot_with_their_main_elsewhere_cannot(self):
        self._parked()
        self.assertFalse(self._rows(self.director)[4102]["can_promote"])
        self.assertFalse(self._rows(self.ceo)[4102]["can_promote"])

    def test_an_officer_of_the_mains_corporation_can(self):
        self._parked()
        self.other.directors.add(self.director.eveplayer.primary_character)
        self.assertTrue(self._rows(self.director)[4102]["can_promote"])

    def test_a_trial_pilot_with_no_main_is_not_offered(self):
        user = self._trial("adrift", 4005, "No Main")
        EvePlayer.objects.filter(user=user).update(primary_character=None)
        self.assertFalse(self._rows(self.director)[4005]["can_promote"])
        self.assertEqual(
            self._outcomes(self._post(self.director, "promote", 4005)),
            ["denied"],
        )

    def test_a_superuser_can(self):
        self._parked()
        self.assertTrue(self._rows(self.admin)[4102]["can_promote"])

    def test_nobody_promotes_themselves(self):
        UserCommunityStatus.objects.update_or_create(
            user=self.director, defaults={"status": "trial"}
        )
        self.assertFalse(self._rows(self.director)[3002]["can_promote"])

    def test_a_member_who_is_not_on_trial_cannot_be_promoted(self):
        self._pilot("full", 4003, "Full Member", status="active")
        self.assertFalse(self._rows(self.director)[4003]["can_promote"])

    def test_the_offer_matches_what_bulk_promote_does(self):
        self._trial("here", 4001, "Main Here")
        self._parked()
        offered = self._rows(self.director)
        outcomes = self._outcomes(
            self._post(self.director, "promote", 4001, 4102)
        )
        self.assertEqual(outcomes, ["queued", "denied"])
        self.assertEqual(
            [offered[i]["can_promote"] for i in (4001, 4102)], [True, False]
        )

    def test_the_opened_pilot_does_not_offer_what_would_be_refused(self):
        self._parked()
        response = self.client.get(
            f"{MEMBERS_URL}/4102/insights",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.director)}",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(response.json()["can_promote"])

    def test_a_row_folded_to_the_person_keeps_the_offer(self):
        self._trial("here", 4001, "Main Here")
        with patch(
            "eveonline.endpoints.corporations.get_corp_member_details"
            ".can_view_member_characters",
            return_value=False,
        ):
            row = self._rows(self.director)[4001]
        self.assertTrue(row["characters_hidden"])
        self.assertTrue(row["can_promote"])

    def _single(self, viewer, character_id):
        return self.client.post(
            f"{MEMBERS_URL}/{character_id}/promote",
            HTTP_AUTHORIZATION=f"Bearer {make_token(viewer)}",
        ).status_code

    def test_an_officer_of_the_mains_corporation_uses_either_button(self):
        """Both buttons follow one rule (#4101)."""
        user = self._parked()
        self.other.directors.add(self.director.eveplayer.primary_character)
        opened = self.client.get(
            f"{MEMBERS_URL}/4102/insights",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.director)}",
        )
        self.assertTrue(opened.json()["can_promote"])
        self.assertEqual(self._single(self.director, 4102), 200)
        self.assertEqual(self._status(user), "active")

    def test_associate_and_holding_leaders_promote_their_own_members(self):
        """The bulk button and the task behind it, as the single one."""
        build, _ = EveAlliance.objects.get_or_create(
            alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
            defaults={"name": "Associates"},
        )
        for number, fields in enumerate(
            ({"alliance": build}, {"ticker": HOLDING_CORPORATION_TICKER})
        ):
            with self.subTest(fields=fields):
                EveCorporation.objects.filter(pk=self.corporation.pk).update(
                    **fields
                )
                character_id = 4200 + number
                user = self._trial(
                    f"theirs{number}", character_id, f"Theirs {number}"
                )
                rows = self._rows(self.director)
                self.assertTrue(rows[character_id]["can_promote"])
                self.assertEqual(
                    self._outcomes(
                        self._post(self.director, "promote", character_id)
                    ),
                    ["queued"],
                )
                self.assertEqual(self._status(user), "active")

    def test_a_pilot_with_no_main_is_for_the_people_team(self):
        user = self._trial("adrift", 4005, "No Main")
        EvePlayer.objects.filter(user=user).update(primary_character=None)
        self.assertEqual(self._single(self.director, 4005), 403)
        self.assertEqual(self._status(user), "trial")
        self.assertEqual(self._single(self.admin, 4005), 200)

    def test_the_offer_takes_no_query_per_trial_pilot(self):
        def queries():
            with CaptureQueriesContext(connection) as captured:
                promotable_user_ids(
                    self.director,
                    self.corporation,
                    list(User.objects.values_list("pk", flat=True)),
                )
            return len(captured)

        self._trial("first", 4001, "First")
        queries()  # the viewer's rights are cached after the first call
        one = queries()
        for number in range(2, 7):
            self._trial(f"trial{number}", 4000 + number, f"Trial {number}")
        self.assertEqual(queries(), one)
