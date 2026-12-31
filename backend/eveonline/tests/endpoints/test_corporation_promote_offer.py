"""The Members tab offers Promote only where the promote endpoints allow it
(#4093)."""

from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.db import connection
from django.test.utils import CaptureQueriesContext

from alliance.tests.test_bulk_status import (
    CORP_ID,
    OTHER_CORP_ID,
    MembersTabTestCase,
    setUpModule,
    tearDownModule,
)
from alliance.tasks import apply_status_change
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
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncFeatures,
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

    def _people_member(self):
        """Holding alliance.health.executor, which leave and restore use."""
        people = self._pilot("people", 3050, "People", OTHER_CORP_ID)
        people.groups.add(Group.objects.get_or_create(name="People Team")[0])
        SyncFeatures().handle()
        clear_feature_cache()
        return people

    def _executor(self):
        """The CEO of the alliance's executor corporation."""
        executor = self._pilot("executor", 3060, "Executor", OTHER_CORP_ID)
        self.other.ceo = executor.eveplayer.primary_character
        self.other.save()
        EveAlliance.objects.filter(pk=self.other.alliance_id).update(
            executor_corporation_id=OTHER_CORP_ID
        )
        return executor

    def test_the_people_team_does_not_promote(self):
        user = self._trial("here", 4001, "Main Here")
        people = self._people_member()
        self.assertFalse(self._rows(people)[4001]["can_promote"])
        opened = self.client.get(
            f"{MEMBERS_URL}/4001/insights",
            HTTP_AUTHORIZATION=f"Bearer {make_token(people)}",
        )
        self.assertFalse(opened.json()["can_promote"])
        self.assertEqual(self._single(people, 4001), 403)
        self.assertEqual(self._post(people, "promote", 4001).status_code, 403)
        self.assertEqual(
            apply_status_change(people.pk, user.pk, "promote", CORP_ID),
            "skipped",
        )
        self.assertEqual(self._status(user), "trial")

    def test_the_people_team_still_takes_pilots_off_leave(self):
        people = self._people_member()
        away = self._pilot("away", 4006, "Away", status="on_leave")
        self.assertEqual(
            self._outcomes(self._post(people, "restore", 4006)), ["queued"]
        )
        self.assertEqual(self._status(away), "active")

    def test_an_executor_promotes_in_any_corporation(self):
        executor = self._executor()
        single = self._trial("single", 4001, "Single")
        self.assertEqual(self._single(executor, 4001), 200)
        self.assertEqual(self._status(single), "active")
        task = self._trial("task", 4003, "Task")
        self.assertEqual(
            apply_status_change(executor.pk, task.pk, "promote", CORP_ID),
            "updated",
        )

    def test_an_executor_bulk_promotes_from_a_list_they_can_open(self):
        executor = self._executor()
        self.corporation.recruiters.add(executor.eveplayer.primary_character)
        users = [
            self._trial("listed", 4001, "Listed"),
            self._trial("adrift", 4005, "No Main"),
        ]
        EvePlayer.objects.filter(user=users[1]).update(primary_character=None)
        self.assertTrue(self._rows(executor)[4005]["can_promote"])
        self.assertEqual(
            self._outcomes(self._post(executor, "promote", 4001, 4005)),
            ["queued", "queued"],
        )
        for user in users:
            self.assertEqual(self._status(user), "active")

    def test_an_executor_does_not_end_their_own_trial(self):
        executor = self._executor()
        UserCommunityStatus.objects.create(user=executor, status="trial")
        response = self.client.post(
            f"/api/eveonline/corporations/corporations/{OTHER_CORP_ID}"
            "/members/3060/promote",
            HTTP_AUTHORIZATION=f"Bearer {make_token(executor)}",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self._status(executor), "trial")

    def test_a_pilot_with_no_main_is_for_executors_and_superusers(self):
        user = self._trial("adrift", 4005, "No Main")
        EvePlayer.objects.filter(user=user).update(primary_character=None)
        self.assertEqual(self._single(self.director, 4005), 403)
        self.assertEqual(self._status(user), "trial")
        self.assertEqual(self._single(self._people_member(), 4005), 403)
        self.assertEqual(self._single(self._executor(), 4005), 200)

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
