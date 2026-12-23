"""The caller's own application on a corporation's page (#3815): what state
it is in, moving it, and where to go after a no."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.db.models import signals
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.test import TestCase
from applications.models import (
    ApplicationNudge,
    CorporationRequirement,
    EveCorporationApplication,
)
from eveonline.constants import (
    MINMATAR_FLEET_ALLIANCE_ID,
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterCorporationHistory,
    EveCorporation,
    EvePlayer,
)

HERE = 1001
ELSEWHERE = 1002
MOVE_URL = "/api/applications/me/move"


class ViewerApplicationTestCase(TestCase):
    def setUp(self):
        for sender, uid in (
            (EveCharacter, "populate_eve_character_public_data"),
            (
                EveCorporationApplication,
                "eve_corporation_application_post_save",
            ),
            (EveCorporation, "eve_corporation_post_save"),
        ):
            signals.post_save.disconnect(sender=sender, dispatch_uid=uid)
        super().setUp()
        cache.clear()
        self.client = Client()
        self.alliance = EveAlliance.objects.get_or_create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID
        )[0]
        self.here = self._corporation(HERE, "Here")
        self.elsewhere = self._corporation(ELSEWHERE, "Elsewhere")
        self.main = EveCharacter.objects.create(
            character_id=2001, character_name="Main", user=self.user
        )
        EvePlayer.objects.update_or_create(
            user=self.user, defaults={"primary_character": self.main}
        )

    def _corporation(self, corporation_id, name, **fields):
        fields.setdefault("alliance", self.alliance)
        return EveCorporation.objects.create(
            corporation_id=corporation_id, name=name, **fields
        )

    def _application(self, corporation_id, status="pending", **fields):
        updated_at = fields.pop("updated_at", None)
        application = EveCorporationApplication.objects.create(
            user=fields.pop("user", self.user),
            corporation_id=corporation_id,
            status=status,
            description="Hello",
            **fields,
        )
        if updated_at:
            EveCorporationApplication.objects.filter(pk=application.pk).update(
                updated_at=updated_at
            )
        return application

    def _require_age(self, corporation):
        """A required rule nobody here meets."""
        EveCharacterCorporationHistory.objects.get_or_create(
            character=self.main,
            corporation_id=1,
            record_id=1,
            defaults={"start_date": timezone.now()},
        )
        CorporationRequirement.objects.create(
            corporation=corporation,
            kind=CorporationRequirement.KIND_CHARACTER_AGE,
            params={"months": 200},
            importance=CorporationRequirement.IMPORTANCE_REQUIRED,
        )

    def _mine(self, corporation_id=HERE):
        response = self.client.get(
            f"/api/applications/corporations/{corporation_id}/mine",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(200, response.status_code)
        return response.json()


@override_settings(DISCORD_GUILD_ID=77)
class MyApplicationTest(ViewerApplicationTestCase):
    def test_needs_a_sign_in_and_a_known_corporation(self):
        url = "/api/applications/corporations/{}/mine"
        self.assertEqual(401, self.client.get(url.format(HERE)).status_code)
        response = self.client.get(
            url.format(9), HTTP_AUTHORIZATION=f"Bearer {self.token}"
        )
        self.assertEqual(404, response.status_code)

    def test_nothing_sent(self):
        self._application(
            HERE, user=User.objects.create(username="someone else")
        )
        self.assertEqual("none", self._mine()["state"])

    def test_waiting_here_with_the_last_reminder(self):
        application = self._application(HERE, discord_thread_id=55)
        EveCorporationApplication.objects.filter(pk=application.pk).update(
            created_at=timezone.now() - timedelta(days=4)
        )
        self.assertIsNone(self._mine()["reminded_at"])
        for days, corporation_id in ((3, HERE), (1, HERE), (0, ELSEWHERE)):
            nudge = ApplicationNudge.objects.create(
                application=application,
                step=ApplicationNudge.STEP_NO_REPLY,
                quiet_since=timezone.now() - timedelta(days=days),
                corporation_id=corporation_id,
            )
            ApplicationNudge.objects.filter(pk=nudge.pk).update(
                created_at=timezone.now() - timedelta(days=days)
            )
        mine = self._mine()
        self.assertEqual("open", mine["state"])
        self.assertEqual(application.pk, mine["application_id"])
        self.assertEqual("Here", mine["corporation_name"])
        self.assertEqual(
            "https://discord.com/channels/77/55", mine["discord_thread_url"]
        )
        yesterday = (timezone.now() - timedelta(days=1)).date().isoformat()
        self.assertTrue(mine["reminded_at"].startswith(yesterday))
        self.assertFalse(mine["can_move"])

    def test_a_move_starts_the_wait_again(self):
        moved_at = timezone.now() - timedelta(days=1)
        application = self._application(HERE, transferred_at=moved_at)
        nudge = ApplicationNudge.objects.create(
            application=application,
            step=ApplicationNudge.STEP_NO_REPLY,
            quiet_since=moved_at,
            corporation_id=HERE,
        )
        now = timezone.now()
        EveCorporationApplication.objects.filter(pk=application.pk).update(
            created_at=now - timedelta(days=10)
        )
        # From the first time it was here.
        ApplicationNudge.objects.filter(pk=nudge.pk).update(
            created_at=now - timedelta(days=8)
        )
        mine = self._mine()
        self.assertTrue(
            mine["sent_at"].startswith(moved_at.date().isoformat())
        )
        self.assertIsNone(mine["reminded_at"])

    def test_waiting_elsewhere_wins_over_a_no_here(self):
        self._application(HERE, "rejected")
        self._application(ELSEWHERE)
        mine = self._mine()
        self.assertEqual("open_elsewhere", mine["state"])
        self.assertEqual(ELSEWHERE, mine["corporation_id"])
        self.assertTrue(mine["can_move"])
        self.assertEqual([], mine["suggestions"])

    def test_no_move_offered_when_this_corporation_would_refuse(self):
        self._application(ELSEWHERE)
        self._require_age(self.here)
        self.assertFalse(self._mine()["can_move"])

    def test_accepted_until_they_join_or_a_week_passes(self):
        application = self._application(HERE, "accepted")
        self.assertEqual("accepted", self._mine()["state"])
        self.main.corporation_id = HERE
        self.main.save()
        self.assertEqual("none", self._mine()["state"])
        self.main.corporation_id = None
        self.main.save()
        EveCorporationApplication.objects.filter(pk=application.pk).update(
            updated_at=timezone.now() - timedelta(days=8)
        )
        self.assertEqual("none", self._mine()["state"])

    def test_a_no_says_nothing_about_why(self):
        self._application(
            HERE,
            "rejected",
            rejection_reason="security",
            rejection_note="Known spy",
        )
        response = self._mine()
        self.assertEqual("rejected", response["state"])
        self.assertNotIn("security", str(response))
        self.assertNotIn("spy", str(response))

    def test_a_no_stops_showing_after_two_weeks(self):
        self._application(
            HERE,
            "rejected",
            updated_at=timezone.now() - timedelta(days=15),
        )
        self.assertEqual("none", self._mine()["state"])

    def test_after_a_no_suggests_three_that_would_take_them(self):
        self._application(HERE, "rejected")
        # Said no before, however long ago.
        self._application(
            ELSEWHERE,
            "rejected",
            updated_at=timezone.now() - timedelta(days=400),
        )
        associates = EveAlliance.objects.get_or_create(
            alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID
        )[0]
        self._corporation(1, "Closed", recruitment_active=False)
        self._corporation(2, "Associate", alliance=associates)
        self._corporation(3, "Their own", member_count=900)
        self.main.corporation_id = 3
        self.main.save()
        strict = self._corporation(4, "Strict", member_count=800)
        self._require_age(strict)
        self._corporation(5, "On trial", member_count=700, trial=True)
        self._corporation(6, "Small", member_count=5)
        self._corporation(7, "Large", member_count=500)
        self.assertEqual(
            ["Large", "Small", "On trial"],
            [
                suggestion["corporation_name"]
                for suggestion in self._mine()["suggestions"]
            ],
        )

    def test_suggesting_takes_the_same_queries_for_more_corporations(self):
        self._application(HERE, "rejected")
        self._require_age(self.elsewhere)
        with CaptureQueriesContext(connection) as few:
            self._mine()
        for number in range(6):
            self._require_age(self._corporation(10 + number, f"C{number}"))
        with CaptureQueriesContext(connection) as many:
            self.assertEqual([], self._mine()["suggestions"])
        self.assertLessEqual(len(many), len(few))


@patch("applications.endpoints.post_move_application.alert_application")
@patch(
    "applications.endpoints.post_move_application."
    "notify_application_transferred_task"
)
class MoveApplicationTest(ViewerApplicationTestCase):
    def _move(self, corporation_id=HERE):
        return self.client.post(
            MOVE_URL,
            {"corporation_id": corporation_id},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def test_moves_it_and_tells_the_recruiters(self, notify, alert):
        application = self._application(ELSEWHERE)
        self.assertEqual(200, self._move().status_code)
        application.refresh_from_db()
        self.assertEqual(HERE, application.corporation_id)
        self.assertEqual("pending", application.status)
        self.assertEqual("Hello", application.description)
        self.assertIsNotNone(application.transferred_at)
        notify.delay.assert_called_once_with(
            application.pk, ELSEWHERE, self.user.username
        )
        alert.delay.assert_called_once_with(application.pk)

    def test_only_once_an_hour(self, notify, alert):
        application = self._application(ELSEWHERE)
        self._move()
        response = self._move(ELSEWHERE)
        self.assertEqual(400, response.status_code)
        self.assertIn("last hour", response.json()["detail"])
        notify.delay.assert_called_once()
        EveCorporationApplication.objects.filter(pk=application.pk).update(
            transferred_at=timezone.now() - timedelta(minutes=61)
        )
        self.assertEqual(200, self._move(ELSEWHERE).status_code)

    def test_refused(self, notify, alert):
        self.assertEqual(404, self._move().status_code)
        self._application(ELSEWHERE, "accepted")
        self.assertEqual(404, self._move().status_code)
        self._application(ELSEWHERE)
        self.assertEqual(404, self._move(999).status_code)
        self.assertEqual(400, self._move(ELSEWHERE).status_code)
        self._corporation(3, "Closed", recruitment_active=False)
        self._corporation(4, "Public", alliance=None)
        strict = self._corporation(5, "Strict")
        self._require_age(strict)
        for corporation_id in (3, 4, 5):
            with self.subTest(corporation_id):
                self.assertEqual(400, self._move(corporation_id).status_code)
        notify.delay.assert_not_called()
        alert.delay.assert_not_called()

    def test_leaves_other_pilots_applications_alone(self, notify, alert):
        other = self._application(
            ELSEWHERE, user=User.objects.create(username="other")
        )
        self.assertEqual(404, self._move().status_code)
        other.refresh_from_db()
        self.assertEqual(ELSEWHERE, other.corporation_id)
