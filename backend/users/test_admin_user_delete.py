"""Deleting a user in the admin confirms first and is audited (#3014)."""

from django.contrib.auth.models import User
from django.test import Client

from app.test import TestCase
from audit.models import AuditEntry


class AdminUserDeleteTest(TestCase):
    def setUp(self):
        super().setUp()
        self.root = User.objects.create(
            username="root", is_superuser=True, is_staff=True
        )
        self.client = Client()
        self.client.force_login(self.root)
        self.victim = User.objects.create(username="leaving")
        self.url = f"/admin/auth/user/{self.victim.pk}/delete/"

    def test_the_confirmation_page_comes_first(self):
        response = self.client.get(self.url)
        self.assertEqual(200, response.status_code)
        self.assertContains(response, "leaving")
        self.assertTrue(User.objects.filter(pk=self.victim.pk).exists())

    def test_confirming_deletes_and_writes_an_audit_entry(self):
        response = self.client.post(self.url, {"post": "yes"})
        self.assertEqual(302, response.status_code)
        self.assertFalse(User.objects.filter(pk=self.victim.pk).exists())
        entry = AuditEntry.objects.get(category="user_deleted")
        self.assertEqual(entry.user, self.root)
        self.assertEqual(
            "User deleted in admin by root: leaving", entry.summary
        )

    def test_bulk_delete_audits_each_user(self):
        other = User.objects.create(username="also-leaving")
        response = self.client.post(
            "/admin/auth/user/",
            {
                "action": "delete_selected",
                "_selected_action": [self.victim.pk, other.pk],
                "post": "yes",
            },
        )
        self.assertEqual(302, response.status_code)
        self.assertEqual(
            2, AuditEntry.objects.filter(category="user_deleted").count()
        )
