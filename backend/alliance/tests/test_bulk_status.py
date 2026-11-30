"""Bulk promote / On Leave / restore on Alliance Health, and a pilot's
status history (#3000)."""

from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.db.models import signals as django_signals
from django.test import Client

from alliance.helpers import bulk_status
from alliance.helpers.bulk_status import BULK_MAX, clean_names
from app.test import TestCase
from app.testing import make_token
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from groups.models import UserCommunityStatus, UserCommunityStatusHistory

BULK_URL = "/api/alliance/health/status/bulk"
HISTORY_URL = "/api/alliance/health/status/history"
CORP_ID = 98000001
OTHER_CORP_ID = 98000002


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


class BulkStatusTestCase(TestCase):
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

    def _pilot(self, username, character_id, name, corp=CORP_ID, status=""):
        user = User.objects.create(username=username)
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

    def _post(self, user, **data):
        data.setdefault("reason", "Earned it on the trial review")
        return self.client.post(
            BULK_URL,
            data=data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )

    def _status(self, user):
        return UserCommunityStatus.objects.get(user=user).status

    def test_promotes_selected_rows_and_pasted_names(self):
        first = self._trial("first", 4001, "Vosk Arran")
        second = self._trial("second", 4002, "Teysha Redblade")
        response = self._post(
            self.admin,
            action="promote",
            user_ids=[first.pk],
            # The old admin upload CSV pastes as is.
            names=[
                "username,community_status,reason",
                '"teysha redblade",active,"Fleets"',
            ],
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["updated"], 2)
        self.assertEqual(
            [row["outcome"] for row in body["results"]],
            ["updated", "updated"],
        )
        self.assertEqual(body["results"][1]["pilot"], "Teysha Redblade")
        for user in (first, second):
            self.assertEqual(
                self._status(user), UserCommunityStatus.STATUS_ACTIVE
            )
            change = UserCommunityStatusHistory.objects.filter(
                user=user, to_status=UserCommunityStatus.STATUS_ACTIVE
            ).first()
            self.assertEqual(change.changed_by, self.admin)
            self.assertEqual(change.reason, "Earned it on the trial review")

    def test_reports_unknown_duplicate_and_wrong_status_rows(self):
        trial = self._trial("trial", 4001, "Vosk Arran")
        EveCharacter.objects.create(
            character_id=4009, character_name="Vosk Alt", user=trial
        )
        active = self._pilot("active", 4002, "Already Member", status="active")
        response = self._post(
            self.admin,
            action="promote",
            user_ids=[trial.pk],
            names=["Vosk Alt", "Nobody Here", "Already Member"],
        )
        self.assertEqual(response.status_code, 200)
        outcomes = {
            row["entry"]: row["outcome"] for row in response.json()["results"]
        }
        self.assertEqual(
            outcomes,
            {
                str(trial.pk): "updated",
                "Vosk Alt": "duplicate",
                "Nobody Here": "not_found",
                "Already Member": "skipped",
            },
        )
        self.assertEqual(response.json()["updated"], 1)
        self.assertEqual(self._status(active), "active")

    def test_leave_is_the_ceos_call_per_pilot(self):
        own = self._pilot("own", 4001, "Own Pilot", status="active")
        outside = self._pilot(
            "outside", 4002, "Outside Pilot", OTHER_CORP_ID, "active"
        )

        response = self._post(self.director, action="leave", user_ids=[own.pk])
        self.assertEqual(response.json()["results"][0]["outcome"], "denied")
        self.assertEqual(self._status(own), "active")

        response = self._post(
            self.ceo, action="leave", user_ids=[own.pk, outside.pk]
        )
        results = response.json()["results"]
        self.assertEqual(
            [row["outcome"] for row in results], ["updated", "denied"]
        )
        # A pilot the CEO can't change: no name or id comes back.
        self.assertEqual(results[1]["pilot"], "")
        self.assertIsNone(results[1]["user_id"])
        self.assertEqual(self._status(own), "on_leave")
        self.assertEqual(self._status(outside), "active")

        response = self._post(self.ceo, action="restore", names=["Own Pilot"])
        self.assertEqual(response.json()["updated"], 1)
        self.assertEqual(self._status(own), "active")

    def _assert_redacted(self, row):
        self.assertEqual(row["outcome"], "denied")
        self.assertIsNone(row["user_id"])
        self.assertEqual(row["pilot"], "")

    def test_denied_pilot_listed_twice_stays_redacted(self):
        outside = self._pilot(
            "outside", 4002, "Outside Pilot", OTHER_CORP_ID, "active"
        )
        EveCharacter.objects.create(
            character_id=4003,
            character_name="Outside Alt",
            user=outside,
            corporation_id=OTHER_CORP_ID,
        )
        response = self._post(
            self.ceo, action="leave", names=["Outside Alt", "Outside Pilot"]
        )
        results = response.json()["results"]
        self.assertEqual(len(results), 2)
        for row in results:
            # No "duplicate" row that would tie the alt to its main.
            self._assert_redacted(row)

    def test_denied_pilot_already_on_leave_stays_redacted(self):
        outside = self._pilot(
            "outside",
            4002,
            "Outside Pilot",
            OTHER_CORP_ID,
            UserCommunityStatus.STATUS_ON_LEAVE,
        )
        response = self._post(
            self.ceo, action="leave", names=["Outside Pilot"]
        )
        # Not "skipped: Already on leave", which would reveal the status.
        self._assert_redacted(response.json()["results"][0])
        self.assertEqual(self._status(outside), "on_leave")

    def test_username_matches_whatever_its_case(self):
        trial = User.objects.create(username="NoCharacter")
        UserCommunityStatus.objects.create(
            user=trial, status=UserCommunityStatus.STATUS_TRIAL
        )
        response = self._post(
            self.admin, action="promote", names=["nocharacter"]
        )
        self.assertEqual(response.json()["results"][0]["outcome"], "updated")

    def test_already_on_leave_is_skipped_and_history_kept(self):
        own = self._pilot("own", 4001, "Own Pilot", status="active")
        self._post(self.ceo, action="leave", user_ids=[own.pk])
        first = UserCommunityStatusHistory.objects.filter(user=own).first()

        response = self._post(
            self.ceo,
            action="leave",
            user_ids=[own.pk],
            reason="A second, different reason",
        )
        row = response.json()["results"][0]
        self.assertEqual(row["outcome"], "skipped")
        self.assertEqual(row["detail"], "Already on leave")
        first.refresh_from_db()
        self.assertEqual(first.reason, "Earned it on the trial review")

    def test_one_failing_pilot_rolls_back_alone(self):
        first = self._trial("first", 4001, "Vosk Arran")
        second = self._trial("second", 4002, "Teysha Redblade")
        real = bulk_status.change_community_status

        def flaky(actor, user, action, reason):
            result = real(actor, user, action, reason)
            if user == first:
                raise RuntimeError("Cannot add user to group: no DiscordUser")
            return result

        with patch(
            "alliance.helpers.bulk_status.change_community_status", flaky
        ):
            response = self._post(
                self.admin, action="promote", user_ids=[first.pk, second.pk]
            )
        self.assertEqual(response.status_code, 200)
        outcomes = [row["outcome"] for row in response.json()["results"]]
        self.assertEqual(outcomes, ["failed", "updated"])
        # The error goes to the log, not to the caller.
        self.assertNotIn(
            "no DiscordUser", response.json()["results"][0]["detail"]
        )
        # The failed pilot's status change was rolled back.
        self.assertEqual(self._status(first), "trial")
        self.assertEqual(self._status(second), "active")

    def test_refuses_bad_requests(self):
        trial = self._trial("trial", 4001, "Vosk Arran")
        cases = [
            {"action": "promote", "user_ids": [trial.pk], "reason": "  "},
            {"action": "promote", "reason": "Why"},
            {
                "action": "promote",
                "names": [f"Pilot {n}" for n in range(BULK_MAX + 1)],
            },
        ]
        for data in cases:
            with self.subTest(data=data):
                self.assertEqual(
                    self._post(self.admin, **data).status_code, 400
                )
        # Alumni needs a write-up per pilot: not a bulk action.
        response = self._post(self.admin, action="alumni", user_ids=[trial.pk])
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self._status(trial), "trial")

    def test_refuses_pilots_without_health_access(self):
        trial = self._trial("trial", 4001, "Vosk Arran")
        nobody = self._pilot("nobody", 4002, "Line Pilot", OTHER_CORP_ID)
        response = self._post(nobody, action="promote", user_ids=[trial.pk])
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self._status(trial), "trial")

    def _history(self, viewer, user):
        return self.client.get(
            HISTORY_URL,
            {"user_id": user.pk},
            HTTP_AUTHORIZATION=f"Bearer {make_token(viewer)}",
        )

    def test_history_shows_who_changed_what_and_why(self):
        trial = self._trial("trial", 4001, "Vosk Arran")
        self._post(self.ceo, action="promote", user_ids=[trial.pk])

        response = self._history(self.director, trial)
        self.assertEqual(response.status_code, 200)
        latest = response.json()["entries"][0]
        self.assertEqual(latest["from_status"], "trial")
        self.assertEqual(latest["to_status"], "active")
        self.assertEqual(latest["changed_by"], "Boss")
        self.assertEqual(latest["reason"], "Earned it on the trial review")

    def test_history_is_for_the_viewers_own_pilots(self):
        outside = self._trial("outside", 4002, "Outside", OTHER_CORP_ID)
        nobody = self._pilot("nobody", 4003, "Line Pilot", OTHER_CORP_ID)
        self.assertEqual(self._history(self.ceo, outside).status_code, 403)
        self.assertEqual(self._history(nobody, outside).status_code, 403)
        self.assertEqual(self._history(self.admin, outside).status_code, 200)
        response = self.client.get(
            HISTORY_URL,
            {"user_id": 999999},
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.admin)}",
        )
        self.assertEqual(response.status_code, 404)


class CleanNamesTestCase(TestCase):
    def test_reads_the_first_column_and_skips_headers_and_blanks(self):
        self.assertEqual(
            clean_names(
                [
                    "username,community_status,reason",
                    "  Vosk Arran ",
                    "",
                    "'Teysha Redblade',on_leave,\"quiet\"",
                ]
            ),
            ["Vosk Arran", "Teysha Redblade"],
        )
