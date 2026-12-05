"""Bulk promote / On Leave / restore on Alliance Health, and a pilot's
status history (#3000)."""

from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.db.models import signals as django_signals
from django.test import Client

from alliance.helpers import health_snapshot_patch
from alliance.helpers.bulk_status import BULK_MAX, parse_lines
from alliance.models import AllianceHealthSnapshot
from alliance.tasks import apply_status_change
from app.test import TestCase
from app.testing import make_token
from discord.exceptions import DiscordRoleAssignmentError
from discord.models import DiscordUser
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from groups.models import UserCommunityStatus, UserCommunityStatusHistory

BULK_URL = "/api/alliance/health/status/bulk"
TASK = "alliance.tasks.change_community_status"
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
        self.assertEqual(body["queued"], 2)
        self.assertEqual(
            [row["outcome"] for row in body["results"]],
            ["queued", "queued"],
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
            # The pasted row brings its own reason; the selected row doesn't.
            self.assertEqual(
                change.reason,
                (
                    "Fleets"
                    if user == second
                    else "Earned it on the trial review"
                ),
            )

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
                str(trial.pk): "queued",
                "Vosk Alt": "duplicate",
                "Nobody Here": "not_found",
                "Already Member": "skipped",
            },
        )
        self.assertEqual(response.json()["queued"], 1)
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
            [row["outcome"] for row in results], ["queued", "denied"]
        )
        # A pilot the CEO can't change: no name or id comes back.
        self.assertEqual(results[1]["pilot"], "")
        self.assertIsNone(results[1]["user_id"])
        self.assertEqual(self._status(own), "on_leave")
        self.assertEqual(self._status(outside), "active")

        response = self._post(self.ceo, action="restore", names=["Own Pilot"])
        self.assertEqual(response.json()["queued"], 1)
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
        self.assertEqual(response.json()["results"][0]["outcome"], "queued")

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

    def test_a_batch_returns_before_anything_changes(self):
        trial = self._trial("first", 4001, "Vosk Arran")
        with patch.object(apply_status_change, "apply_async") as queued:
            with patch(TASK) as change:
                response = self._post(
                    self.admin, action="promote", user_ids=[trial.pk]
                )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["outcome"], "queued")
        self.assertEqual(self._status(trial), "trial")
        change.assert_not_called()
        self.assertEqual(
            list(queued.call_args.args[0]),
            [
                self.admin.pk,
                trial.pk,
                "promote",
                "Earned it on the trial review",
            ],
        )

    def test_refused_and_skipped_lines_queue_nothing(self):
        outside = self._pilot(
            "outside", 4002, "Outside Pilot", OTHER_CORP_ID, "active"
        )
        away = self._pilot("away", 4003, "Away Pilot", status="on_leave")
        with patch.object(apply_status_change, "apply_async") as queued:
            response = self._post(
                self.ceo,
                action="leave",
                user_ids=[outside.pk, away.pk],
                names=["Nobody Here"],
            )
        outcomes = [row["outcome"] for row in response.json()["results"]]
        self.assertEqual(outcomes, ["denied", "skipped", "not_found"])
        self.assertEqual(response.json()["queued"], 0)
        queued.assert_not_called()

    def test_the_task_checks_the_right_again_when_it_runs(self):
        own = self._pilot("own", 4001, "Own Pilot", status="active")
        self.corporation.ceo = None
        self.corporation.save()
        apply_status_change(self.ceo.pk, own.pk, "leave", "Gone quiet")
        self.assertEqual(self._status(own), "active")

    def test_the_task_is_safe_to_run_twice(self):
        own = self._pilot("own", 4001, "Own Pilot", status="active")
        apply_status_change(self.ceo.pk, own.pk, "leave", "Gone quiet")
        apply_status_change(self.ceo.pk, own.pk, "leave", "Run again")
        self.assertEqual(self._status(own), "on_leave")
        latest = UserCommunityStatusHistory.objects.filter(user=own).first()
        self.assertEqual(latest.reason, "Gone quiet")

    def test_a_failing_change_rolls_that_pilot_back(self):
        trial = self._trial("first", 4001, "Vosk Arran")

        def fails_after_saving(actor, user, action, reason):
            UserCommunityStatus.objects.filter(user=user).update(
                status="active"
            )
            raise DiscordRoleAssignmentError("Discord said no")

        with patch(TASK, fails_after_saving):
            with self.assertRaises(DiscordRoleAssignmentError):
                apply_status_change.run(
                    self.admin.pk, trial.pk, "promote", "Ready"
                )
        self.assertEqual(self._status(trial), "trial")
        self.assertIn(
            DiscordRoleAssignmentError, apply_status_change.autoretry_for
        )

    def test_nobody_promotes_their_own_account(self):
        officer = self.director
        UserCommunityStatus.objects.create(user=officer, status="trial")
        with patch.object(apply_status_change, "apply_async") as queued:
            response = self._post(
                officer, action="promote", user_ids=[officer.pk]
            )
        self.assertEqual(response.json()["results"][0]["outcome"], "denied")
        queued.assert_not_called()

    def test_a_pilot_without_discord_is_not_told_to_try_again(self):
        own = self._pilot(
            "own", 4001, "Own Pilot", status="active", discord=False
        )
        with patch.object(apply_status_change, "apply_async") as queued:
            response = self._post(self.ceo, action="leave", user_ids=[own.pk])
        row = response.json()["results"][0]
        self.assertEqual(row["outcome"], "no_discord")
        self.assertEqual(row["detail"], "No Discord linked")
        queued.assert_not_called()

    def test_each_csv_row_keeps_its_own_reason(self):
        first = self._trial("first", 4001, "Vosk Arran")
        second = self._trial("second", 4002, "Teysha Redblade")
        self._post(
            self.admin,
            action="promote",
            names=[
                "username,community_status,reason",
                'Vosk Arran,active,"12 fleets, 3 kills"',
                "Teysha Redblade,active,",
            ],
        )
        reasons = {
            user.pk: UserCommunityStatusHistory.objects.filter(user=user)
            .first()
            .reason
            for user in (first, second)
        }
        self.assertEqual(reasons[first.pk], "12 fleets, 3 kills")
        self.assertEqual(reasons[second.pk], "Earned it on the trial review")

    def test_a_csv_reason_over_the_limit_skips_that_row(self):
        trial = self._trial("first", 4001, "Vosk Arran")
        response = self._post(
            self.admin,
            action="promote",
            names=["name,reason", "Vosk Arran," + "x" * 256],
        )
        row = response.json()["results"][0]
        self.assertEqual(row["outcome"], "skipped")
        self.assertIn("255", row["detail"])
        self.assertEqual(self._status(trial), "trial")

    def test_the_cap_counts_pilots_not_the_csv_header(self):
        names = ["username,community_status,reason"]
        names += [f"Pilot {i},active," for i in range(BULK_MAX)]
        response = self._post(self.admin, action="promote", names=names)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(response.json()["results"]), BULK_MAX)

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


class ParseLinesTestCase(TestCase):
    def test_reads_name_and_reason_and_skips_headers_and_blanks(self):
        self.assertEqual(
            parse_lines(
                [
                    "username,community_status,reason",
                    "  Vosk Arran ",
                    "",
                    "'Teysha Redblade',on_leave,\"quiet\"",
                ]
            ),
            [("Vosk Arran", ""), ("Teysha Redblade", "quiet")],
        )
