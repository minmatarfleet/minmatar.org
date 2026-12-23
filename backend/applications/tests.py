import importlib
from datetime import timedelta
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth.models import Group, Permission, User
from django.db import connection
from django.db.models import signals
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from esi.models import Token

from app.test import TestCase
from applications.discord import (
    application_rejected_message,
    notify_application_transferred,
)
from applications.joined import accept_applications_of_members
from applications.l3arn import (
    L3ARN_APPLICATION_DESCRIPTION_MAX_LENGTH,
    L3ARN_CORPORATION_NAME,
    application_discord_description,
    validate_l3arn_application_description,
)
from applications.models import EveCorporationApplication
from applications.prime_time import (
    apply_application_prime_time,
    parse_application_prime_time,
)
from applications.signals import eve_corporation_application_post_save
from applications.tasks import (
    accept_applications_of_members_task,
    notify_application_transferred_task,
    sync_application_thread_task,
)
from discord.models import DiscordUser
from discord.testing import without_discord_group_sync
from eveonline.helpers.characters import set_primary_character, user_player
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
from taskboard.signals import other_callbacks
from timezones.tasks import assess_user_timezone

restore_deleted_applications = importlib.import_module(
    "applications.migrations.0005_restore_deleted_corporation_applications"
).restore_deleted_applications
remove_alliance_application_permissions = importlib.import_module(
    "applications.migrations.0007_remove_alliance_application_permissions"
).remove_alliance_application_permissions

BASE_URL = "/api/applications/"
# What the website sends when a reviewer rejects (#3539).
REJECT_BODY = {"reason": "no_reply", "note": ""}


def _recruiting_corporation(**fields):
    """An alliance corp that takes applications (#3453)."""
    alliance, _ = EveAlliance.objects.get_or_create(
        alliance_id=MINMATAR_FLEET_ALLIANCE_ID
    )
    return EveCorporation.objects.create(alliance=alliance, **fields)


def _give_main(user, character_id=900001):
    """The API refuses an applicant without a main (#3453)."""
    character = EveCharacter.objects.create(
        character_id=character_id, character_name="Applicant", user=user
    )
    player = EvePlayer.objects.filter(user=user).first()
    if player is None:
        player = EvePlayer(user=user, nickname=user.username)
    player.primary_character = character
    player.save()
    return character


# Create your tests here.
class EveCorporationApplicationTestCase(TestCase):
    """Test case for the application endpoints."""

    def setUp(self):
        # disconnect signals
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        signals.post_save.disconnect(
            sender=EveCorporation,
            dispatch_uid="eve_corporation_post_save",
        )

        # create test client
        self.client = Client()

        super().setUp()
        self.applicant = User.objects.create(username="some_applicant")

    def test_get_eve_corporation_applications_success(self):
        corporation = EveCorporation.objects.create(
            corporation_id=123,
            name="Test Corporation",
        )
        application = EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=corporation.corporation_id,
            description="Test application",
        )

        response = self.client.get(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        rows = response.json()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(
            {
                key: row[key]
                for key in (
                    "application_id",
                    "status",
                    "user_id",
                    "corporation_id",
                )
            },
            {
                "application_id": application.id,
                "status": application.status,
                "user_id": application.user.id,
                "corporation_id": application.corporation_id,
            },
        )
        # The records page shows when each application was made and decided
        # (the JSON keeps milliseconds).
        for key in ("created_at", "updated_at"):
            self.assertLess(
                abs(
                    parse_datetime(row[key]) - getattr(application, key)
                ).total_seconds(),
                0.001,
            )

    def test_corporation_applications_query_count_does_not_grow(self):
        """The corporation page waits on this list; one query per row made it slow."""
        corporation = EveCorporation.objects.create(
            corporation_id=123,
            name="Test Corporation",
        )
        url = (
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications"
        )
        self.user.user_permissions.add(
            Permission.objects.get(codename="view_evecorporationapplication")
        )

        def query_count():
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(
                    url, HTTP_AUTHORIZATION=f"Bearer {self.token}"
                )
            self.assertEqual(response.status_code, 200)
            return len(queries), len(response.json())

        EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=corporation.corporation_id,
            description="First",
        )
        one_query_count, one_rows = query_count()
        for index in range(5):
            EveCorporationApplication.objects.create(
                user=User.objects.create(username=f"applicant-{index}"),
                corporation_id=corporation.corporation_id,
                description="More",
                status="rejected",
            )
        many_query_count, many_rows = query_count()

        self.assertEqual((one_rows, many_rows), (1, 6))
        self.assertEqual(many_query_count, one_query_count)

    def _application_permissions(self):
        return Permission.objects.filter(
            content_type__app_label="applications",
            codename__in=[
                "add_evecorporationapplication",
                "change_evecorporationapplication",
                "delete_evecorporationapplication",
                "view_evecorporationapplication",
            ],
        )

    def test_alliance_group_cannot_see_or_decide_other_applications(self):
        with without_discord_group_sync():
            self._alliance_group_cannot_see_or_decide_other_applications()

    def _alliance_group_cannot_see_or_decide_other_applications(self):
        alliance = Group.objects.create(name="Alliance")
        alliance.permissions.set(self._application_permissions())
        self.user.groups.add(alliance)
        corporation = EveCorporation.objects.create(
            corporation_id=123,
            name="Test Corporation",
        )
        other = User.objects.create(username="applicant")
        theirs = EveCorporationApplication.objects.create(
            user=other,
            corporation_id=corporation.corporation_id,
            description="Please let me in",
        )
        mine = EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=corporation.corporation_id,
            description="Mine",
            status="rejected",
        )

        listed = self.client.get(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(
            [row["application_id"] for row in listed.json()],
            [mine.id],
        )
        detail = self.client.get(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications/{theirs.id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(detail.status_code, 403)
        accept = self.client.post(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications/{theirs.id}/accept",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(accept.status_code, 403)
        theirs.refresh_from_db()
        self.assertEqual(theirs.status, "pending")

    def test_recruiter_group_still_sees_the_application_queue(self):
        with without_discord_group_sync():
            self._recruiter_group_still_sees_the_application_queue()

    def _recruiter_group_still_sees_the_application_queue(self):
        alliance = Group.objects.create(name="Alliance")
        recruiter = Group.objects.create(name="Corp L3ARN Recruiter")
        permissions = self._application_permissions()
        alliance.permissions.set(permissions)
        recruiter.permissions.set(permissions)
        self.user.groups.add(alliance, recruiter)
        corporation = EveCorporation.objects.create(
            corporation_id=123,
            name="Test Corporation",
        )
        other = User.objects.create(username="applicant")
        theirs = EveCorporationApplication.objects.create(
            user=other,
            corporation_id=corporation.corporation_id,
            description="Please let me in",
        )

        listed = self.client.get(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(
            [row["application_id"] for row in listed.json()],
            [theirs.id],
        )

    def test_remove_alliance_application_permissions_migration(self):
        with without_discord_group_sync():
            self._remove_alliance_application_permissions_migration()

    def _remove_alliance_application_permissions_migration(self):
        alliance = Group.objects.create(name="Alliance")
        recruiter = Group.objects.create(name="Corp L3ARN Recruiter")
        permissions = list(self._application_permissions())
        alliance.permissions.set(permissions)
        recruiter.permissions.set(permissions)

        remove_alliance_application_permissions(apps, None)

        self.assertFalse(alliance.permissions.exists())
        self.assertEqual(recruiter.permissions.count(), len(permissions))

    def test_create_corporation_application_blocked_while_one_is_open(self):
        _give_main(self.user)
        first_corporation = _recruiting_corporation(
            corporation_id=123,
            name="First Corporation",
        )
        second_corporation = _recruiting_corporation(
            corporation_id=456,
            name="Second Corporation",
        )
        EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=first_corporation.corporation_id,
            description="Already waiting",
        )

        response = self.client.post(
            f"{BASE_URL}corporations/{second_corporation.corporation_id}/applications",
            data={"description": "I want this one too."},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["detail"],
            "You already have an open application to First Corporation. "
            "Wait for a decision before applying again.",
        )
        self.assertEqual(
            EveCorporationApplication.objects.filter(user=self.user).count(),
            1,
        )

    def test_create_corporation_application_allowed_after_decision(self):
        _give_main(self.user)
        corporation = _recruiting_corporation(
            corporation_id=123,
            name="Test Corporation",
        )
        decided = EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=corporation.corporation_id,
            description="Earlier application",
            status="rejected",
        )

        response = self.client.post(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications",
            data={"description": "Trying again."},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            EveCorporationApplication.objects.filter(user=self.user).count(),
            2,
        )
        self.assertEqual(decided.status, "rejected")

    def test_create_corporation_application_ignores_another_users_open_application(
        self,
    ):
        _give_main(self.user)
        corporation = _recruiting_corporation(
            corporation_id=123,
            name="Test Corporation",
        )
        other = User.objects.create(username="someone-else")
        EveCorporationApplication.objects.create(
            user=other,
            corporation_id=corporation.corporation_id,
            description="Not mine",
        )

        response = self.client.post(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications",
            data={"description": "My application."},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)

    def test_get_my_open_application(self):
        corporation = EveCorporation.objects.create(
            corporation_id=123,
            name="Test Corporation",
        )
        application = EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=corporation.corporation_id,
            description="Waiting",
        )

        response = self.client.get(
            f"{BASE_URL}me/open",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "application_id": application.id,
                "corporation_id": corporation.corporation_id,
                "corporation_name": corporation.name,
                "status": "pending",
            },
        )

    def test_get_my_open_application_when_none_is_open(self):
        corporation = EveCorporation.objects.create(
            corporation_id=123,
            name="Test Corporation",
        )
        EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=corporation.corporation_id,
            description="Already decided",
            status="accepted",
        )

        response = self.client.get(
            f"{BASE_URL}me/open",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")

    def test_accept_corporation_application_success(self):
        corporation = EveCorporation.objects.create(
            corporation_id=123, name="Test Corporation"
        )
        application = EveCorporationApplication.objects.create(
            user=self.applicant,
            corporation_id=corporation.corporation_id,
            description="Test application",
        )

        permission = Permission.objects.get(
            codename="change_evecorporationapplication"
        )
        self.user.user_permissions.add(permission)
        response = self.client.post(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications/{application.id}/accept",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        application = EveCorporationApplication.objects.get(id=application.id)
        self.assertEqual(application.status, "accepted")

    def test_nobody_reviews_their_own_application(self):
        for corporation_id in (123, 456):
            EveCorporation.objects.create(
                corporation_id=corporation_id,
                name=f"Corporation {corporation_id}",
                alliance=EveAlliance.objects.get_or_create(
                    alliance_id=MINMATAR_FLEET_ALLIANCE_ID
                )[0],
            )
        self.user.user_permissions.add(
            Permission.objects.get(codename="change_evecorporationapplication")
        )
        application = EveCorporationApplication.objects.create(
            user=self.user, corporation_id=123, description="Mine"
        )

        def decide(verb, body):
            return self.client.post(
                f"{BASE_URL}corporations/123/applications/{application.id}/{verb}",
                body,
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )

        for verb, body in (
            ("accept", {}),
            ("reject", REJECT_BODY),
            ("transfer", {"corporation_id": 456}),
        ):
            with self.subTest(verb=verb):
                self.assertEqual(decide(verb, body).status_code, 403)
                application.refresh_from_db()
                self.assertEqual(application.status, "pending")
                self.assertEqual(application.corporation_id, 123)

        self.make_superuser()
        self.assertEqual(decide("accept", {}).status_code, 200)

    def test_deciding_an_already_decided_application_is_refused(self):
        application = EveCorporationApplication.objects.create(
            user=self.applicant,
            corporation_id=123,
            description="Test application",
            status="accepted",
        )
        permission = Permission.objects.get(
            codename="change_evecorporationapplication"
        )
        self.user.user_permissions.add(permission)
        for verb in ("accept", "reject"):
            response = self.client.post(
                f"{BASE_URL}corporations/123/applications/{application.id}/{verb}",
                REJECT_BODY,
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
            self.assertEqual(response.status_code, 400)
        application.refresh_from_db()
        self.assertEqual(application.status, "accepted")

    def test_accept_corporation_application_failure_unauthorized(self):
        corporation = EveCorporation.objects.create(
            corporation_id=123, name="Test Corporation"
        )
        application = EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=corporation.corporation_id,
            description="Test application",
        )

        response = self.client.post(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications/{application.id}/accept",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 403)
        application = EveCorporationApplication.objects.get(id=application.id)
        self.assertEqual(application.status, "pending")

    def test_reject_corporation_application_success(self):
        corporation = EveCorporation.objects.create(
            corporation_id=123, name="Test Corporation"
        )
        application = EveCorporationApplication.objects.create(
            user=self.applicant,
            corporation_id=corporation.corporation_id,
            description="Test application",
        )

        permission = Permission.objects.get(
            codename="change_evecorporationapplication"
        )
        self.user.user_permissions.add(permission)
        response = self.client.post(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications/{application.id}/reject",
            REJECT_BODY,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 200)
        application = EveCorporationApplication.objects.get(id=application.id)
        self.assertEqual(application.status, "rejected")

    def test_reject_corporation_application_failure_unauthorized(self):
        corporation = EveCorporation.objects.create(
            corporation_id=123, name="Test Corporation"
        )
        application = EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=corporation.corporation_id,
            description="Test application",
        )

        response = self.client.post(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications/{application.id}/reject",
            REJECT_BODY,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 403)
        application = EveCorporationApplication.objects.get(id=application.id)
        self.assertEqual(application.status, "pending")

    @patch("applications.router.notify_application_transferred_task")
    def test_transfer_corporation_application_success(self, task_mock):
        source_corporation = EveCorporation.objects.create(
            corporation_id=123, name="Source Corporation"
        )
        target_corporation = EveCorporation.objects.create(
            corporation_id=456,
            name="Target Corporation",
            alliance=EveAlliance.objects.get_or_create(
                alliance_id=MINMATAR_FLEET_ALLIANCE_ID
            )[0],
        )
        application = EveCorporationApplication.objects.create(
            user=self.applicant,
            corporation_id=source_corporation.corporation_id,
            description="Test application",
            discord_thread_id=999,
        )

        permission = Permission.objects.get(
            codename="change_evecorporationapplication"
        )
        self.user.user_permissions.add(permission)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f"{BASE_URL}corporations/{source_corporation.corporation_id}/applications/{application.id}/transfer",
                data={"corporation_id": target_corporation.corporation_id},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        self.assertEqual(response.status_code, 200)
        application = EveCorporationApplication.objects.get(id=application.id)
        self.assertEqual(
            application.corporation_id, target_corporation.corporation_id
        )
        self.assertEqual(application.status, "pending")
        # Restarts the receiving corporation's stall-nudge clock (#3446).
        self.assertIsNotNone(application.transferred_at)
        self.assertEqual(
            response.json(),
            {
                "application_id": application.id,
                "status": "pending",
                "user_id": application.user.id,
                "corporation_id": target_corporation.corporation_id,
            },
        )
        task_mock.delay.assert_called_once_with(
            application.id,
            source_corporation.corporation_id,
            self.user.username,
        )

    def test_transfer_needs_a_recruiting_corporation(self):
        source = EveCorporation.objects.create(
            corporation_id=123, name="Source Corporation"
        )
        EveCorporation.objects.create(
            corporation_id=456, name="Public Corporation"
        )
        application = EveCorporationApplication.objects.create(
            user=self.applicant,
            corporation_id=source.corporation_id,
            description="Test application",
        )
        self.user.user_permissions.add(
            Permission.objects.get(codename="change_evecorporationapplication")
        )
        response = self.client.post(
            f"{BASE_URL}corporations/{source.corporation_id}/applications/{application.id}/transfer",
            data={"corporation_id": 456},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 404)
        application.refresh_from_db()
        self.assertEqual(application.corporation_id, 123)

    @patch("applications.tasks.notify_application_transferred")
    def test_transfer_notice_task_posts_and_survives_errors(self, notify_mock):
        corporation = EveCorporation.objects.create(
            corporation_id=456, name="Target Corporation"
        )
        application = EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=corporation.corporation_id,
            description="Test application",
            discord_thread_id=999,
        )
        notify_application_transferred_task(application.id, 123, "Recruiter")
        notify_mock.assert_called_once_with(
            application,
            previous_corporation_id=123,
            transferred_by_username="Recruiter",
        )

        notify_mock.side_effect = RuntimeError("discord down")
        with self.assertLogs("applications.tasks", level="ERROR"):
            notify_application_transferred_task(
                application.id, 123, "Recruiter"
            )
        notify_application_transferred_task(987654, 123, "Recruiter")

    def test_transfer_corporation_application_failure_unauthorized(self):
        source_corporation = EveCorporation.objects.create(
            corporation_id=123, name="Source Corporation"
        )
        target_corporation = EveCorporation.objects.create(
            corporation_id=456, name="Target Corporation"
        )
        application = EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=source_corporation.corporation_id,
            description="Test application",
        )

        response = self.client.post(
            f"{BASE_URL}corporations/{source_corporation.corporation_id}/applications/{application.id}/transfer",
            data={"corporation_id": target_corporation.corporation_id},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 403)
        application = EveCorporationApplication.objects.get(id=application.id)
        self.assertEqual(
            application.corporation_id, source_corporation.corporation_id
        )

    def test_transfer_corporation_application_rejects_non_pending(self):
        source_corporation = EveCorporation.objects.create(
            corporation_id=123, name="Source Corporation"
        )
        target_corporation = EveCorporation.objects.create(
            corporation_id=456, name="Target Corporation"
        )
        application = EveCorporationApplication.objects.create(
            user=self.applicant,
            corporation_id=source_corporation.corporation_id,
            description="Test application",
            status="accepted",
        )

        permission = Permission.objects.get(
            codename="change_evecorporationapplication"
        )
        self.user.user_permissions.add(permission)
        response = self.client.post(
            f"{BASE_URL}corporations/{source_corporation.corporation_id}/applications/{application.id}/transfer",
            data={"corporation_id": target_corporation.corporation_id},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 400)
        application = EveCorporationApplication.objects.get(id=application.id)
        self.assertEqual(
            application.corporation_id, source_corporation.corporation_id
        )


class L3arnCorporationApplicationValidationTest(TestCase):
    """L3ARN application description length validation."""

    def setUp(self):
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        signals.post_save.disconnect(
            sender=EveCorporation,
            dispatch_uid="eve_corporation_post_save",
        )
        self.client = Client()
        super().setUp()

    def test_validate_l3arn_application_description_rejects_over_limit(self):
        over_limit = "x" * (L3ARN_APPLICATION_DESCRIPTION_MAX_LENGTH + 1)
        self.assertIsNotNone(
            validate_l3arn_application_description(over_limit)
        )

        within_limit = "x" * L3ARN_APPLICATION_DESCRIPTION_MAX_LENGTH
        self.assertIsNone(validate_l3arn_application_description(within_limit))

    def test_validate_l3arn_application_description_ignores_web_only_how_found_line(
        self,
    ):
        how_found_line = (
            "\n- How I found you: I saw a Reddit post by Minmatar Fleet"
        )
        within_limit = (
            "x"
            * (L3ARN_APPLICATION_DESCRIPTION_MAX_LENGTH - len(how_found_line))
            + how_found_line
        )
        self.assertIsNone(validate_l3arn_application_description(within_limit))

        over_limit = (
            "x" * (L3ARN_APPLICATION_DESCRIPTION_MAX_LENGTH + 1)
            + how_found_line
        )
        self.assertIsNotNone(
            validate_l3arn_application_description(over_limit)
        )

    def test_application_discord_description_strips_how_found_line(self):
        description = (
            "Questionnaire:\n"
            "- Goals in EVE: FW\n"
            "- How I found you: Other (friend)\n"
            "- Other corps considered: none"
        )
        self.assertEqual(
            application_discord_description(description),
            "Questionnaire:\n"
            "- Goals in EVE: FW\n"
            "- Other corps considered: none",
        )

    def test_create_l3arn_application_rejects_over_limit_description(self):
        corporation = EveCorporation.objects.create(
            corporation_id=98696436,
            name=L3ARN_CORPORATION_NAME,
        )
        over_limit = "x" * (L3ARN_APPLICATION_DESCRIPTION_MAX_LENGTH + 1)

        response = self.client.post(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications",
            data={"description": over_limit},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            EveCorporationApplication.objects.filter(
                corporation_id=corporation.corporation_id
            ).count(),
            0,
        )


@override_settings(WEB_LINK_URL="https://my.minmatar.org")
class EveCorporationApplicationSignalTest(TestCase):
    """Test case for the application signal handlers."""

    def setUp(self):
        super().setUp()
        signals.post_save.connect(
            eve_corporation_application_post_save,
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCorporation,
            dispatch_uid="eve_corporation_post_save",
        )
        self.corporation = EveCorporation.objects.create(
            corporation_id=123, name="Test Corporation"
        )
        char = EveCharacter.objects.create(
            character_id=1234,
            character_name="Mr User",
            user=self.user,
        )
        set_primary_character(self.user, char)
        DiscordUser.objects.create(
            id=1,
            discord_tag="MrUser",
            user=self.user,
        )
        discord_patch = patch("applications.discord.discord")
        self.discord_mock = discord_patch.start()
        self.addCleanup(discord_patch.stop)
        self.discord_mock.create_forum_thread.return_value.json.return_value = {
            "id": "555"
        }

    def _create(self, **fields):
        return EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=self.corporation.corporation_id,
            description="Test application",
            **fields,
        )

    def test_application_post_save_signal(self):
        with self.captureOnCommitCallbacks(execute=True):
            self._create(status="accepted")

        self.discord_mock.create_message.assert_called()
        message = self.discord_mock.create_message.call_args.kwargs["message"]
        self.assertIn("https://my.minmatar.org/learning/", message)
        self.assertIn("Learning Center", message)
        self.assertNotIn("wiki.minmatar.org", message)

    def test_save_queues_thread_instead_of_calling_discord(self):
        with patch(
            "applications.signals.sync_application_thread_task"
        ) as task_mock, patch(
            "applications.signals.alert_application"
        ) as alert_mock:
            with self.captureOnCommitCallbacks(execute=False) as callbacks:
                application = self._create()

            self.assertEqual([], self.discord_mock.mock_calls)
            task_mock.delay.assert_not_called()
            callbacks = other_callbacks(callbacks)
            # The thread, and the recruiter alert check (#3198).
            self.assertEqual(2, len(callbacks))

            for callback in callbacks:
                callback()
        task_mock.delay.assert_called_once_with(application.pk, "pending")
        alert_mock.delay.assert_called_once_with(application.pk)

    def test_thread_is_created_once_with_the_same_starter_message(self):
        with self.captureOnCommitCallbacks(execute=True):
            application = self._create()

        application.refresh_from_db()
        self.assertEqual(555, application.discord_thread_id)
        self.discord_mock.create_forum_thread.assert_called_once()
        kwargs = self.discord_mock.create_forum_thread.call_args.kwargs
        self.assertEqual("Mr User - Test Corporation", kwargs["title"])
        self.assertEqual(
            "<@1>\n\n"
            "Main Character: Mr User\n"
            "Applying to: Test Corporation\n"
            "Description: Test application\n"
            "https://my.minmatar.org/alliance/corporations/application/"
            f"123/{application.pk}\n",
            kwargs["message"],
        )
        self.discord_mock.create_message.assert_not_called()
        self.discord_mock.close_thread.assert_not_called()

    def test_pending_save_with_thread_queues_nothing(self):
        with self.captureOnCommitCallbacks(execute=True):
            application = self._create(discord_thread_id=777)
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            application.description = "edited"
            application.save()

        self.assertEqual([], other_callbacks(callbacks))
        self.assertEqual([], self.discord_mock.mock_calls)

    def test_reject_posts_notice_after_commit(self):
        application = self._create(discord_thread_id=777)
        application.status = "rejected"
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            application.save()
        self.assertEqual([], self.discord_mock.mock_calls)

        for callback in callbacks:
            callback()
        self.discord_mock.create_message.assert_called_once_with(
            channel_id=777,
            message=application_rejected_message(),
        )
        self.discord_mock.close_thread.assert_called_once_with(channel_id=777)
        self.discord_mock.create_forum_thread.assert_not_called()

    def test_discord_failure_does_not_fail_the_save(self):
        self.discord_mock.create_forum_thread.side_effect = RuntimeError(
            "discord down"
        )
        with patch(
            "applications.signals.sync_application_thread_task"
        ) as task_mock:
            with self.captureOnCommitCallbacks(execute=True):
                application = self._create()
        (application_id, status), _ = task_mock.delay.call_args

        with self.assertLogs("applications.tasks", level="ERROR"):
            result = sync_application_thread_task.apply(
                args=(application_id, status), retries=3
            )

        self.assertTrue(result.successful())
        self.discord_mock.create_forum_thread.assert_called_once()
        application.refresh_from_db()
        self.assertIsNone(application.discord_thread_id)
        self.assertEqual("pending", application.status)

    def test_broker_outage_does_not_fail_the_save(self):
        with patch(
            "applications.signals.sync_application_thread_task"
        ) as task_mock:
            task_mock.delay.side_effect = ConnectionError("broker down")
            with self.assertLogs("applications.signals", level="ERROR"):
                with self.captureOnCommitCallbacks(execute=True):
                    application = self._create()

        self.assertTrue(
            EveCorporationApplication.objects.filter(
                pk=application.pk
            ).exists()
        )
        self.assertEqual([], self.discord_mock.mock_calls)

    def test_delete_queues_thread_close(self):
        application = self._create(discord_thread_id=777)
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            application.delete()
        self.assertEqual([], self.discord_mock.mock_calls)

        for callback in callbacks:
            callback()
        self.discord_mock.create_message.assert_called_once_with(
            channel_id=777,
            message=":bangbang: This application has been deleted",
        )
        self.discord_mock.close_thread.assert_called_once_with(channel_id=777)


class NotifyApplicationTransferredTest(TestCase):
    def test_notify_application_transferred_updates_thread(self):
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCorporation,
            dispatch_uid="eve_corporation_post_save",
        )
        signals.post_save.disconnect(
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )

        source_corporation = EveCorporation.objects.create(
            corporation_id=123, name="Source Corporation"
        )
        target_corporation = EveCorporation.objects.create(
            corporation_id=456, name="Target Corporation"
        )
        char = EveCharacter.objects.create(
            character_id=1234,
            character_name="Mr User",
            user=self.user,
        )
        set_primary_character(self.user, char)
        DiscordUser.objects.create(
            id=1,
            discord_tag="MrUser",
            user=self.user,
        )
        application = EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=target_corporation.corporation_id,
            description="Test application",
            discord_thread_id=999,
        )

        with patch("applications.discord.discord") as discord_mock, patch(
            "applications.discord.recruiter_role_id", return_value=4242
        ):
            notify_application_transferred(
                application,
                previous_corporation_id=source_corporation.corporation_id,
                transferred_by_username="Recruiter",
            )

            discord_mock.rename_thread.assert_called_once_with(
                channel_id=999,
                name="Mr User - Target Corporation",
            )
            discord_mock.update_message.assert_called_once()
            discord_mock.create_message.assert_called_once()
            payload = discord_mock.create_message.call_args.kwargs["payload"]
            message = payload["content"]
            # The new corporation's recruiters are pinged, and only they.
            self.assertIn("<@&4242>", message)
            self.assertEqual(
                payload["allowed_mentions"],
                {"parse": ["users"], "roles": ["4242"]},
            )
            self.assertIn("Source Corporation", message)
            self.assertIn("Target Corporation", message)
            self.assertIn("Recruiter", message)


class ApplicationPrimeTimeTest(TestCase):
    """Parse application timezone lines onto EvePlayer.prime_time."""

    def setUp(self):
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        signals.post_save.disconnect(
            sender=EveCorporation,
            dispatch_uid="eve_corporation_post_save",
        )
        self.client = Client()
        super().setUp()

    def tearDown(self):
        signals.post_save.connect(
            eve_corporation_application_post_save,
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        super().tearDown()

    def test_parse_application_prime_time_from_ustz_label(self):
        description = (
            "Questionnaire:\n"
            "- Timezone: America/New_York (EDT) — US region, evenings → USTZ\n"
            "- Roles interested in: Fleet damage"
        )
        self.assertEqual(parse_application_prime_time(description), "US")

    def test_parse_application_prime_time_compound_labels(self):
        cases = (
            ("USTZ - AUTZ", "US_AP"),
            ("AUTZ - EUTZ", "AP_EU"),
            ("EUTZ - USTZ", "EU_US"),
            ("AUTZ", "AP"),
            ("EUTZ", "EU"),
        )
        for label, code in cases:
            description = f"Questionnaire:\n- Timezone: Asia/Tokyo — AP region, evenings → {label}\n"
            self.assertEqual(
                parse_application_prime_time(description),
                code,
                msg=label,
            )

    def test_parse_application_prime_time_missing_line(self):
        self.assertIsNone(
            parse_application_prime_time("Please accept my application.")
        )

    def test_apply_application_prime_time_sets_player(self):
        EvePlayer.objects.create(user=self.user, nickname="Player One")
        apply_application_prime_time(
            self.user,
            "Questionnaire:\n- Timezone: Europe/London — EU region, evenings → EUTZ\n",
        )
        self.assertEqual(user_player(self.user).prime_time, "EU")

    def test_apply_application_prime_time_skips_missing_player(self):
        apply_application_prime_time(
            self.user,
            "Questionnaire:\n- Timezone: Europe/London — EU region, evenings → EUTZ\n",
        )
        self.assertIsNone(user_player(self.user))

    def test_create_corporation_application_sets_prime_time(self):
        EvePlayer.objects.create(user=self.user, nickname="Player One")
        _give_main(self.user)
        corporation = _recruiting_corporation(
            corporation_id=123,
            name="Test Corporation",
        )
        description = (
            "I want to join.\n\n"
            "Questionnaire:\n"
            "- Timezone: America/New_York (EDT) — US region, evenings → USTZ\n"
            "- Roles interested in: Fleet damage\n"
        )

        response = self.client.post(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications",
            data={"description": description},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(user_player(self.user).prime_time, "US")

    def test_application_timezone_reassesses_the_pilot_timezone(self):
        """The declared fallback reaches PilotTimezone straight away."""
        EvePlayer.objects.create(user=self.user, nickname="Player One")
        _give_main(self.user)
        corporation = _recruiting_corporation(
            corporation_id=123,
            name="Test Corporation",
        )
        description = (
            "Questionnaire:\n"
            "- Timezone: Europe/London — EU region, evenings → EUTZ\n"
        )

        with patch.object(
            assess_user_timezone, "delay"
        ) as delay, self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f"{BASE_URL}corporations/{corporation.corporation_id}"
                "/applications",
                data={"description": description},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )

        self.assertEqual(response.status_code, 200)
        delay.assert_called_once_with(self.user.id)

    def test_create_corporation_application_without_timezone_leaves_prime_time(
        self,
    ):
        player = EvePlayer.objects.create(
            user=self.user,
            nickname="Player One",
            prime_time="AP",
        )
        _give_main(self.user)
        corporation = _recruiting_corporation(
            corporation_id=123,
            name="Test Corporation",
        )

        response = self.client.post(
            f"{BASE_URL}corporations/{corporation.corporation_id}/applications",
            data={"description": "Please accept me."},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

        self.assertEqual(response.status_code, 200)
        player.refresh_from_db()
        self.assertEqual(player.prime_time, "AP")


class ProcessedByDeleteTest(TestCase):
    """processed_by is cleared when that user is deleted; the applicant is not."""

    def setUp(self):
        signals.post_save.disconnect(
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        super().setUp()

    def test_deleting_processor_keeps_the_application(self):
        recruiter = User.objects.create(username="recruiter")
        application = EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=98838663,
            description="keep me",
            status="accepted",
            processed_by=recruiter,
            discord_thread_id=1,
        )

        recruiter.delete()

        application.refresh_from_db()
        self.assertIsNone(application.processed_by_id)
        self.assertEqual(application.status, "accepted")
        self.assertEqual(application.user_id, self.user.id)

    def test_deleting_applicant_still_removes_the_application(self):
        applicant = User.objects.create(username="applicant")
        application = EveCorporationApplication.objects.create(
            user=applicant,
            corporation_id=98838663,
            description="gone",
        )
        application_id = application.id

        applicant.delete()

        self.assertFalse(
            EveCorporationApplication.objects.filter(
                pk=application_id
            ).exists()
        )

    def test_restore_migration_inserts_missing_application(self):
        applicant = User.objects.create(id=3094, username="maurdakar")

        restore_deleted_applications(apps, None)

        application = EveCorporationApplication.objects.get(pk=1958)
        self.assertEqual(application.user_id, applicant.id)
        self.assertEqual(application.corporation_id, 98838663)
        self.assertEqual(application.status, "accepted")
        self.assertEqual(application.discord_thread_id, 1533166091159867522)
        self.assertIsNone(application.processed_by_id)
        self.assertTrue(
            application.description.startswith("Mining with MRECK")
        )
        self.assertEqual(
            application.created_at,
            parse_datetime("2026-08-01T17:34:40.981000+00:00"),
        )
        self.assertEqual(
            EveCorporationApplication.objects.filter(
                discord_thread_id=1533166091159867522
            ).count(),
            1,
        )

        restore_deleted_applications(apps, None)

        self.assertEqual(
            EveCorporationApplication.objects.filter(pk=1958).count(), 1
        )


class AcceptApplicationsOfMembersTest(TestCase):
    """Pending applications close once the applicant joins in game."""

    def setUp(self):
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        super().setUp()
        self.character = EveCharacter.objects.create(
            character_id=1234,
            character_name="Mr User",
            user=self.user,
            corporation_id=1,
        )

    def _apply(self, corporation_id=123, **fields):
        return EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=corporation_id,
            description="Test application",
            **fields,
        )

    def _join(self, character, corporation_id=123, days=0):
        """Move the character into the corporation, joined `days` from now
        (negative: in the past)."""
        joined_at = timezone.now() + timedelta(days=days)
        EveCharacterCorporationHistory.objects.create(
            character=character,
            record_id=character.corporation_history.count() + 1,
            corporation_id=corporation_id,
            start_date=joined_at,
        )
        character.corporation_id = corporation_id
        character.save()
        return joined_at

    @patch("applications.tasks.sync_application_thread_task")
    def test_joining_accepts_and_posts_the_joined_notice(self, sync_mock):
        application = self._apply(discord_thread_id=555)
        accept_applications_of_members_task()
        application.refresh_from_db()
        self.assertEqual(application.status, "pending")

        joined_at = self._join(self.character, days=1)
        accept_applications_of_members_task()

        application.refresh_from_db()
        self.assertEqual(application.status, "accepted")
        self.assertIsNone(application.processed_by_id)
        self.assertEqual(application.updated_at, joined_at)
        sync_mock.delay.assert_called_once_with(application.id, "joined")

    @patch("applications.tasks.sync_application_thread_task")
    def test_no_thread_means_no_discord_post(self, sync_mock):
        application = self._apply()
        self._join(self.character, days=1)

        accept_applications_of_members_task()

        application.refresh_from_db()
        self.assertEqual(application.status, "accepted")
        sync_mock.delay.assert_not_called()

    @patch("applications.tasks.sync_application_thread_task")
    def test_queue_failure_does_not_stop_the_other_notices(self, sync_mock):
        first = self._apply(discord_thread_id=555)
        other_user = User.objects.create(username="other")
        second = EveCorporationApplication.objects.create(
            user=other_user,
            corporation_id=123,
            description="x",
            discord_thread_id=556,
        )
        self._join(self.character, days=1)
        self._join(
            EveCharacter.objects.create(
                character_id=999, character_name="Other", user=other_user
            ),
            days=1,
        )
        sync_mock.delay.side_effect = [Exception("broker down"), None]

        accept_applications_of_members_task()

        self.assertEqual(sync_mock.delay.call_count, 2)
        for application in (first, second):
            application.refresh_from_db()
            self.assertEqual(application.status, "accepted")

    def test_an_alt_that_joins_counts(self):
        alt = EveCharacter.objects.create(
            character_id=5678, character_name="Mr Alt", user=self.user
        )
        application = self._apply()
        self._join(alt, days=1)

        self.assertEqual(accept_applications_of_members(), [application.id])

    def test_a_token_linked_character_counts(self):
        legacy = EveCharacter.objects.create(
            character_id=5678,
            character_name="Mr Legacy",
            token=Token.objects.create(character_id=5678, user=self.user),
        )
        application = self._apply()
        self._join(legacy, days=1)

        self.assertEqual(accept_applications_of_members(), [application.id])

    def test_a_character_already_in_the_corporation_does_not_count(self):
        alt = EveCharacter.objects.create(
            character_id=5678, character_name="Mr Alt", user=self.user
        )
        self._join(alt, days=-365)
        application = self._apply()

        self.assertEqual(accept_applications_of_members(), [])
        application.refresh_from_db()
        self.assertEqual(application.status, "pending")

    def test_a_biomassed_character_does_not_count(self):
        application = self._apply()
        self._join(self.character, days=1)
        self.character.esi_deleted = True
        self.character.save()

        self.assertEqual(accept_applications_of_members(), [])
        application.refresh_from_db()
        self.assertEqual(application.status, "pending")

    def test_a_character_that_joined_and_left_does_not_count(self):
        application = self._apply()
        self._join(self.character, days=1)
        self._join(self.character, corporation_id=1, days=2)

        self.assertEqual(accept_applications_of_members(), [])
        application.refresh_from_db()
        self.assertEqual(application.status, "pending")

    def test_decided_and_other_corporation_applications_stay(self):
        rejected = self._apply(status="rejected")
        elsewhere = self._apply(corporation_id=456)
        self._join(self.character, days=1)

        self.assertEqual(accept_applications_of_members(), [])
        for application, status in (
            (rejected, "rejected"),
            (elsewhere, "pending"),
        ):
            application.refresh_from_db()
            self.assertEqual(application.status, status)

    def test_joined_notice_closes_the_thread(self):
        application = self._apply(discord_thread_id=555)
        with patch("applications.discord.discord") as discord_mock:
            sync_application_thread_task(application.id, "joined")
        message = discord_mock.create_message.call_args.kwargs["message"]
        self.assertIn("joined the corporation", message)
        self.assertNotIn("Apply in-game", message)
        discord_mock.close_thread.assert_called_once_with(channel_id=555)

    def test_late_thread_is_not_opened_for_a_decided_application(self):
        application = self._apply(status="accepted")
        with patch("applications.discord.discord") as discord_mock:
            sync_application_thread_task(application.id, "pending")
        discord_mock.create_forum_thread.assert_not_called()
        application.refresh_from_db()
        self.assertIsNone(application.discord_thread_id)


class ApplicationCrawlFindingsTest(TestCase):
    """The API refuses what the website already stops (#3453)."""

    def setUp(self):
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        signals.post_save.disconnect(
            sender=EveCorporation,
            dispatch_uid="eve_corporation_post_save",
        )
        self.client = Client()
        super().setUp()
        self.corporation = _recruiting_corporation(
            corporation_id=123, name="Test Corporation"
        )

    def tearDown(self):
        signals.post_save.connect(
            eve_corporation_application_post_save,
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        super().tearDown()

    def _apply(self, corporation_id=123, description="Please have me."):
        return self.client.post(
            f"{BASE_URL}corporations/{corporation_id}/applications",
            data={"description": description},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def _assert_refused(self, response, detail):
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], detail)
        self.assertFalse(EveCorporationApplication.objects.exists())

    # PPL-3
    def test_user_without_a_main_is_refused(self):
        self._assert_refused(
            self._apply(),
            "Add a character and set your main before applying.",
        )

    def test_blank_description_is_refused(self):
        _give_main(self.user)
        self._assert_refused(
            self._apply(description="   \n "),
            "Write a few words about yourself before applying.",
        )

    def test_long_description_without_questionnaire_is_refused(self):
        _give_main(self.user)
        response = self._apply(
            description="x" * (L3ARN_APPLICATION_DESCRIPTION_MAX_LENGTH + 1)
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(EveCorporationApplication.objects.exists())

    # PPL-4
    def test_corporation_outside_the_alliance_is_refused(self):
        _give_main(self.user)
        EveCorporation.objects.create(corporation_id=456, name="Elsewhere")
        self._assert_refused(
            self._apply(corporation_id=456),
            "This corporation is not taking applications.",
        )

    def test_corporation_not_recruiting_is_refused(self):
        _give_main(self.user)
        self.corporation.recruitment_active = False
        self.corporation.save()
        self._assert_refused(
            self._apply(), "This corporation is not taking applications."
        )

    def test_associate_corporation_takes_applications(self):
        _give_main(self.user)
        associates = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID
        )
        EveCorporation.objects.create(
            corporation_id=789, name="Builders", alliance=associates
        )
        self.assertEqual(self._apply(corporation_id=789).status_code, 200)

    # PPL-8
    def test_accept_and_reject_unknown_application_are_404(self):
        self.make_superuser()
        for action in ("accept", "reject"):
            response = self.client.post(
                f"{BASE_URL}corporations/123/applications/999999/{action}",
                REJECT_BODY,
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
            self.assertEqual(response.status_code, 404, action)
            self.assertEqual(
                response.json()["detail"], "Application not found."
            )

    def test_accept_and_reject_lock_the_application_row(self):
        self.make_superuser()
        applicant = User.objects.create(username="applicant")
        for action in ("accept", "reject"):
            application = EveCorporationApplication.objects.create(
                user=applicant, corporation_id=123, description="Hi"
            )
            with patch(
                "applications.router.EveCorporationApplication.objects."
                "select_for_update",
                wraps=EveCorporationApplication.objects.select_for_update,
            ) as select_for_update:
                response = self.client.post(
                    f"{BASE_URL}corporations/123/applications/"
                    f"{application.id}/{action}",
                    REJECT_BODY,
                    content_type="application/json",
                    HTTP_AUTHORIZATION=f"Bearer {self.token}",
                )
            self.assertEqual(response.status_code, 200, action)
            select_for_update.assert_called_once()
