"""Delete an account after a recovery window (#3225)."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import IntegrityError
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from app.testing import make_token
from audit.models import AuditEntry
from eveonline.models import EveCharacter
from users import deletion
from users.models import AccountDeletion
from users.tasks import delete_scheduled_accounts

URL = "/api/users/me/deletion"


class AccountDeletionTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.user = User.objects.create(username="leaving")
        EveCharacter.objects.create(
            character_id=91000001,
            character_name="Leaving Pilot",
            user=self.user,
        )
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {make_token(self.user)}"}

    def test_nothing_pending_shows_what_deleting_removes(self):
        body = self.client.get(URL, **self.auth).json()
        self.assertFalse(body["pending"])
        self.assertIsNone(body["delete_after"])
        self.assertEqual(body["days"], deletion.DELETION_DAYS)
        self.assertEqual(
            body["summary"],
            {
                "characters": 1,
                "srp_requests": 0,
                "discord_tag": None,
                "discord_roles": 0,
            },
        )

    def test_post_schedules_and_keeps_the_account(self):
        body = self.client.post(URL, **self.auth).json()
        self.assertTrue(body["pending"])
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        scheduled = AccountDeletion.objects.get(user=self.user)
        self.assertAlmostEqual(
            scheduled.delete_after,
            timezone.now() + timedelta(days=deletion.DELETION_DAYS),
            delta=timedelta(minutes=1),
        )

    def test_asking_again_keeps_the_first_date(self):
        first = deletion.schedule(self.user)
        again = deletion.schedule(self.user)
        self.assertEqual(first.delete_after, again.delete_after)
        self.assertEqual(AccountDeletion.objects.count(), 1)

    def test_delete_keeps_the_account(self):
        deletion.schedule(self.user)
        body = self.client.delete(URL, **self.auth).json()
        self.assertFalse(body["pending"])
        self.assertFalse(AccountDeletion.objects.exists())
        self.assertTrue(
            AuditEntry.objects.filter(
                summary__startswith="Account deletion cancelled"
            ).exists()
        )

    def test_the_old_delete_route_schedules_instead_of_deleting(self):
        response = self.client.delete("/api/users/delete", **self.auth)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        self.assertTrue(
            AccountDeletion.objects.filter(user=self.user).exists()
        )

    def test_anonymous_is_refused(self):
        self.assertEqual(self.client.get(URL).status_code, 401)
        self.assertEqual(self.client.post(URL).status_code, 401)

    def test_the_task_deletes_only_accounts_past_their_window(self):
        waiting = User.objects.create(username="waiting")
        deletion.schedule(waiting)
        deletion.schedule(self.user)
        AccountDeletion.objects.filter(user=self.user).update(
            delete_after=timezone.now() - timedelta(minutes=1)
        )
        self.assertEqual(delete_scheduled_accounts(), 1)
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())
        self.assertTrue(User.objects.filter(pk=waiting.pk).exists())
        self.assertTrue(
            AuditEntry.objects.filter(
                category="user_deleted", summary="User self-deleted: leaving"
            ).exists()
        )

    def test_a_cancelled_deletion_is_not_carried_out(self):
        deletion.schedule(self.user)
        deletion.cancel(self.user)
        self.assertEqual(
            deletion.delete_due(timezone.now() + timedelta(days=30)), 0
        )
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_keep_pressed_during_the_run_wins(self):
        deletion.schedule(self.user)
        AccountDeletion.objects.filter(user=self.user).update(
            delete_after=timezone.now() - timedelta(minutes=1)
        )
        # The run read its list, then the pilot pressed "Keep my account".
        stale = deletion.due_deletions(timezone.now())
        deletion.cancel(self.user)
        with patch("users.deletion.due_deletions", return_value=stale):
            self.assertEqual(deletion.delete_due(), 0)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_the_sweep_goes_through_offboard_user(self):
        deletion.schedule(self.user)
        AccountDeletion.objects.filter(user=self.user).update(
            delete_after=timezone.now() - timedelta(minutes=1)
        )
        with patch(
            "users.deletion.offboard_user", wraps=deletion.offboard_user
        ) as offboard:
            self.assertEqual(deletion.delete_due(), 1)
        offboard.assert_called_once_with(self.user.pk)

    def test_a_double_submit_returns_the_first_row(self):
        first = deletion.schedule(self.user)
        with patch(
            "users.deletion.AccountDeletion.objects.get_or_create",
            side_effect=IntegrityError,
        ):
            self.assertEqual(deletion.schedule(self.user), first)
