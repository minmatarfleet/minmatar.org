"""Bulk promote / On Leave / restore from a corporation's Members tab
(#3000)."""

from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.db import connection
from django.db.models import signals as django_signals
from django.test import Client
from django.test.utils import CaptureQueriesContext

from alliance.helpers import health_snapshot_patch
from alliance.helpers.bulk_status import BULK_MAX
from alliance.helpers.status_change import change_community_status
from alliance.models import AllianceHealthSnapshot
from alliance.tasks import apply_status_change
from app.test import TestCase
from app.testing import make_token
from discord.exceptions import DiscordRoleAssignmentError
from discord.models import DiscordUser
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from groups.models import UserCommunityStatus, UserCommunityStatusHistory

TASK = "alliance.tasks.change_community_status"
CORP_ID = 98000001
OTHER_CORP_ID = 98000002
BULK_URL = (
    f"/api/eveonline/corporations/corporations/{CORP_ID}/members/status/bulk"
)


def _discord_signals():
    # pylint: disable-next=import-outside-toplevel
    from discord.signals import group_post_save, user_group_changed

    return (
        (
            django_signals.m2m_changed,
            user_group_changed,
            User.groups.through,
            "user_group_changed",
        ),
        (django_signals.post_save, group_post_save, Group, "group_post_save"),
    )


def setUpModule():
    # A status change syncs community groups, which would create Discord roles.
    for signal, receiver, sender, uid in _discord_signals():
        signal.disconnect(receiver, sender=sender, dispatch_uid=uid)


def tearDownModule():
    for signal, receiver, sender, uid in _discord_signals():
        signal.connect(receiver, sender=sender, dispatch_uid=uid)


class MembersTabTestCase(TestCase):
    """A corp with a CEO and a director, and helpers to add members and
    call the bulk endpoint. No tests of its own."""

    def setUp(self):
        super().setUp()
        for name in ("Trial", "On Leave"):
            Group.objects.get_or_create(name=name)
        alliance = EveAlliance.objects.create(
            alliance_id=99011978, name="Minmatar Fleet Alliance", ticker="MFA"
        )
        self.corporation = EveCorporation.objects.create(
            corporation_id=CORP_ID,
            name="Fosfo Test",
            ticker="FOSFO",
            alliance=alliance,
        )
        self.other = EveCorporation.objects.create(
            corporation_id=OTHER_CORP_ID,
            name="Other Test",
            ticker="OTHR",
            alliance=alliance,
        )
        self.admin = User.objects.create(username="admin", is_superuser=True)
        self.ceo = self._pilot("ceo", 3001, "Boss")
        self.corporation.ceo = self.ceo.eveplayer.primary_character
        self.corporation.save()
        self.director = self._pilot("director", 3002, "Second")
        self.corporation.directors.add(
            self.director.eveplayer.primary_character
        )
        self.client = Client()

    def _pilot(
        self,
        username,
        character_id,
        name,
        corp=CORP_ID,
        status="",
        discord=True,
    ):
        user = User.objects.create(username=username)
        if discord:
            DiscordUser.objects.create(
                id=character_id, discord_tag=username, user=user
            )
        character = EveCharacter.objects.create(
            character_id=character_id,
            character_name=name,
            user=user,
            corporation_id=corp,
        )
        set_primary_character(user, character)
        if status:
            UserCommunityStatus.objects.create(user=user, status=status)
        return user

    def _trial(self, username, character_id, name, corp=CORP_ID):
        return self._pilot(
            username,
            character_id,
            name,
            corp,
            UserCommunityStatus.STATUS_TRIAL,
        )

    def _post(self, user, action, *ids):
        return self.client.post(
            BULK_URL,
            data={"action": action, "character_ids": list(ids)},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )

    def _outcomes(self, response):
        self.assertEqual(response.status_code, 200, response.content)
        return [row["outcome"] for row in response.json()["results"]]

    def _status(self, user):
        return UserCommunityStatus.objects.get(user=user).status

    def _latest(self, user):
        return UserCommunityStatusHistory.objects.filter(user=user).first()


class BulkStatusTestCase(MembersTabTestCase):

    def test_directors_promote_the_picked_members(self):
        first = self._trial("first", 4001, "Vosk Arran")
        second = self._trial("second", 4002, "Teysha Redblade")
        response = self._post(self.director, "promote", 4001, 4002)
        self.assertEqual(self._outcomes(response), ["queued", "queued"])
        self.assertEqual(response.json()["queued"], 2)
        for user in (first, second):
            self.assertEqual(self._status(user), "active")
            self.assertEqual(self._latest(user).changed_by, self.director)
            self.assertEqual(
                self._latest(user).reason,
                "Promoted from trial on the FOSFO Members tab",
            )

    def test_reports_outsiders_alts_and_members_not_on_trial(self):
        trial = self._trial("trial", 4001, "Vosk Arran")
        EveCharacter.objects.create(
            character_id=4009,
            character_name="Vosk Alt",
            user=trial,
            corporation_id=CORP_ID,
        )
        self._pilot("active", 4002, "Already Member", status="active")
        self._trial("outside", 4003, "Outside Pilot", OTHER_CORP_ID)
        response = self._post(
            self.admin, "promote", 4001, 4009, 4002, 4003, 999999
        )
        self.assertEqual(
            self._outcomes(response),
            ["queued", "duplicate", "skipped", "not_found", "not_found"],
        )

    def test_an_alt_parked_in_the_corp_does_not_hand_over_the_pilot(self):
        trial = self._trial("trial", 4001, "Vosk Arran", OTHER_CORP_ID)
        EveCharacter.objects.create(
            character_id=4009,
            character_name="Vosk Alt",
            user=trial,
            corporation_id=CORP_ID,
        )
        response = self._post(self.director, "promote", 4009)
        self.assertEqual(self._outcomes(response), ["denied"])
        self.assertEqual(self._status(trial), "trial")

        single = self.client.post(
            f"/api/eveonline/corporations/corporations/{CORP_ID}"
            "/members/4009/promote",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.director)}",
        )
        self.assertEqual(single.status_code, 403)
        self.assertEqual(self._status(trial), "trial")

    def test_the_corps_own_director_still_promotes_one_endpoint(self):
        trial = self._trial("trial", 4001, "Vosk Arran")
        single = self.client.post(
            f"/api/eveonline/corporations/corporations/{CORP_ID}"
            "/members/4001/promote",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.director)}",
        )
        self.assertEqual(single.status_code, 200, single.content)
        self.assertEqual(self._status(trial), "active")

    def test_leave_is_the_ceos_call(self):
        own = self._pilot("own", 4001, "Own Pilot", status="active")

        response = self._post(self.director, "leave", 4001)
        self.assertEqual(self._outcomes(response), ["denied"])
        self.assertEqual(self._status(own), "active")

        response = self._post(self.ceo, "leave", 4001)
        self.assertEqual(self._outcomes(response), ["queued"])
        self.assertEqual(self._status(own), "on_leave")
        self.assertEqual(
            self._latest(own).reason, "Put on leave on the FOSFO Members tab"
        )

        response = self._post(self.director, "restore", 4001)
        self.assertEqual(self._outcomes(response), ["queued"])
        self.assertEqual(self._status(own), "active")

    def test_a_refused_members_row_says_nothing_about_them(self):
        self._pilot("away", 4001, "Away Pilot", status="on_leave")
        row = self._post(self.director, "leave", 4001).json()["results"][0]
        # Not "Already on leave", which would give their status away.
        self.assertEqual(row["outcome"], "denied")
        self.assertNotIn("leave", row["detail"])

    def test_alumni_are_not_put_on_leave_in_bulk(self):
        gone = self._pilot("gone", 4001, "Gone Pilot", status="alumni")
        response = self._post(self.ceo, "leave", 4001)
        self.assertEqual(self._outcomes(response), ["skipped"])
        self.assertEqual(self._status(gone), "alumni")

    def test_a_second_leave_keeps_the_first_reason(self):
        own = self._pilot("own", 4001, "Own Pilot", status="active")
        change_community_status(self.ceo, own, "leave", "Deployed")
        again = change_community_status(self.ceo, own, "leave", "Again")
        self.assertEqual(again.code, 400)
        self.assertEqual(again.error, "Already on leave")
        self.assertEqual(self._latest(own).reason, "Deployed")
        row = self._post(self.ceo, "leave", 4001).json()["results"][0]
        self.assertEqual(
            (row["outcome"], row["detail"]), ("skipped", "Already on leave")
        )

    def test_nobody_promotes_their_own_account(self):
        UserCommunityStatus.objects.create(user=self.director, status="trial")
        with patch.object(apply_status_change, "apply_async") as queued:
            response = self._post(self.director, "promote", 3002)
        self.assertEqual(self._outcomes(response), ["denied"])
        queued.assert_not_called()

    def test_a_pilot_without_discord_is_named(self):
        self._pilot("own", 4001, "Own Pilot", status="active", discord=False)
        with patch.object(apply_status_change, "apply_async") as queued:
            row = self._post(self.ceo, "leave", 4001).json()["results"][0]
        self.assertEqual(
            (row["outcome"], row["detail"]),
            ("no_discord", "No Discord linked"),
        )
        queued.assert_not_called()

    def test_a_batch_returns_before_anything_changes(self):
        trial = self._trial("first", 4001, "Vosk Arran")
        with patch.object(apply_status_change, "apply_async") as queued:
            response = self._post(self.admin, "promote", 4001)
        self.assertEqual(self._outcomes(response), ["queued"])
        self.assertEqual(self._status(trial), "trial")
        self.assertEqual(
            list(queued.call_args.args[0]),
            [self.admin.pk, trial.pk, "promote", CORP_ID],
        )

    def test_the_queries_do_not_grow_with_members(self):
        for number in range(1, 6):
            self._pilot(
                f"p{number}", 4000 + number, f"P {number}", status="active"
            )
        with patch.object(apply_status_change, "apply_async"):
            self._post(self.ceo, "leave", 4001)
            with CaptureQueriesContext(connection) as one:
                self._post(self.ceo, "leave", 4001)
            with CaptureQueriesContext(connection) as five:
                response = self._post(
                    self.ceo, "leave", 4001, 4002, 4003, 4004, 4005
                )
        self.assertEqual(self._outcomes(response), ["queued"] * 5)
        self.assertEqual(len(five), len(one))

    def test_the_task_checks_the_right_again_when_it_runs(self):
        own = self._pilot("own", 4001, "Own Pilot", status="active")
        trial = self._trial("trial", 4002, "Vosk Arran")
        self.corporation.ceo = None
        self.corporation.save()
        self.corporation.directors.clear()
        apply_status_change(self.ceo.pk, own.pk, "leave", CORP_ID)
        apply_status_change(self.director.pk, trial.pk, "promote", CORP_ID)
        self.assertEqual(self._status(own), "active")
        self.assertEqual(self._status(trial), "trial")

    def test_the_task_is_safe_to_run_twice(self):
        own = self._pilot("own", 4001, "Own Pilot", status="active")
        apply_status_change(self.ceo.pk, own.pk, "leave", CORP_ID)
        first = self._latest(own)
        apply_status_change(self.ceo.pk, own.pk, "leave", CORP_ID)
        self.assertEqual(self._latest(own).pk, first.pk)
        self.assertEqual(self._status(own), "on_leave")

    def test_a_failing_change_rolls_that_member_back(self):
        own = self._pilot("own", 4001, "Own Pilot", status="active")

        def fails_after_saving(actor, user, action, reason, **kwargs):
            UserCommunityStatus.objects.filter(user=user).update(
                status="on_leave"
            )
            raise DiscordRoleAssignmentError("Discord said no")

        with patch(TASK, fails_after_saving):
            with self.assertRaises(DiscordRoleAssignmentError):
                apply_status_change.run(self.ceo.pk, own.pk, "leave", CORP_ID)
        self.assertEqual(self._status(own), "active")
        self.assertIn(
            DiscordRoleAssignmentError, apply_status_change.autoretry_for
        )

    def test_a_stale_snapshot_read_does_not_undo_another_change(self):
        rows = [{"user_id": 1}, {"user_id": 2}]
        AllianceHealthSnapshot.objects.create(
            payload={"attention": {"fading": rows}}
        )
        stale = AllianceHealthSnapshot.objects.get()
        health_snapshot_patch.apply_status_change_to_latest_snapshot(
            1, "leave", "active"
        )
        with patch.object(
            health_snapshot_patch, "latest_snapshot", return_value=stale
        ):
            health_snapshot_patch.apply_status_change_to_latest_snapshot(
                2, "leave", "active"
            )
        payload = AllianceHealthSnapshot.objects.get().payload
        self.assertEqual(payload["attention"]["fading"], [])

    def test_the_list_is_bounded(self):
        for ids in ((), range(1, BULK_MAX + 2)):
            response = self._post(self.admin, "promote", *ids)
            self.assertEqual(response.status_code, 422)
        # Alumni needs a write-up per pilot: not a bulk action.
        response = self._post(self.admin, "alumni", 4001)
        self.assertEqual(response.status_code, 422)

    def test_refuses_pilots_who_may_not(self):
        trial = self._trial("trial", 4001, "Vosk Arran")
        nobody = self._pilot("nobody", 4002, "Line Pilot", OTHER_CORP_ID)
        for action in ("promote", "leave", "restore"):
            self.assertEqual(
                self._post(nobody, action, 4001).status_code, 403, action
            )
        recruiter = self._pilot("recruiter", 4003, "Recruiter")
        self.corporation.recruiters.add(recruiter.eveplayer.primary_character)
        # Sees the Members tab, but trial review isn't theirs.
        self.assertEqual(
            self._post(recruiter, "promote", 4001).status_code, 403
        )
        self.assertEqual(self._status(trial), "trial")

    def test_the_tab_learns_which_buttons_to_offer(self):
        recruiter = self._pilot("recruiter", 4003, "Recruiter")
        self.corporation.recruiters.add(recruiter.eveplayer.primary_character)
        url = (
            f"/api/eveonline/corporations/corporations/{CORP_ID}"
            "/members/access"
        )
        expected = {
            self.ceo: (True, True, True),
            self.director: (True, False, True),
            recruiter: (False, False, False),
        }
        for user, flags in expected.items():
            body = self.client.get(
                url, HTTP_AUTHORIZATION=f"Bearer {make_token(user)}"
            ).json()
            self.assertEqual(
                (
                    body["can_promote_trials"],
                    body["can_put_on_leave"],
                    body["can_restore_members"],
                ),
                flags,
                user.username,
            )
