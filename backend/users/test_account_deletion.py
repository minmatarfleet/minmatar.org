"""Deleting your own account: the summary and the typed-name check (#3225)."""

import json

from django.contrib.auth.models import User
from django.test import Client

from app.test import TestCase
from audit.models import AuditEntry
from eveonline.helpers.characters import set_primary_character
from django.utils import timezone

from eveonline.models import EveCharacter
from fleets.models import EveFleet
from srp.models import EveFleetShipReimbursement
from users import deletion

DELETE_URL = "/api/users/delete"
SUMMARY_URL = "/api/users/me/deletion"


class AccountDeletionTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.main = EveCharacter.objects.create(
            character_id=2120000001,
            character_name="Kel'dar Atram",
            user=self.user,
        )
        EveCharacter.objects.create(
            character_id=2120000002,
            character_name="Sneak Alt",
            user=self.user,
        )
        set_primary_character(self.user, self.main)

    def _auth(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}

    def _delete(self, body):
        return self.client.delete(
            DELETE_URL,
            data=json.dumps(body),
            content_type="application/json",
            **self._auth(),
        )

    def test_summary_lists_what_goes_and_the_name_to_type(self):
        response = self.client.get(SUMMARY_URL, **self._auth())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "has_main": True,
                "characters": 2,
                "srp_requests": 0,
                "discord_tag": None,
                "discord_roles": 0,
                "confirm_name": "Kel'dar Atram",
            },
        )

    def test_summary_requires_auth(self):
        self.assertEqual(self.client.get(SUMMARY_URL).status_code, 401)

    def test_wrong_name_keeps_the_account(self):
        response = self._delete({"confirm_name": "Sneak Alt"})
        self.assertEqual(response.status_code, 400)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        self.assertFalse(
            AuditEntry.objects.filter(category="user_deleted").exists()
        )

    def test_missing_name_keeps_the_account(self):
        response = self.client.delete(DELETE_URL, **self._auth())
        self.assertIn(response.status_code, (400, 422))
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_main_name_deletes_at_once(self):
        response = self._delete({"confirm_name": "  kel'dar atram "})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())
        self.assertTrue(
            AuditEntry.objects.filter(category="user_deleted").exists()
        )

    def test_deleting_unlinks_characters_and_keeps_srp_requests(self):
        """The summary's wording: characters are unlinked, SRP requests kept."""
        fleet = EveFleet.objects.create(
            created_by=self.user, start_time=timezone.now()
        )
        EveFleetShipReimbursement.objects.create(
            fleet=fleet,
            user=self.user,
            character_id=self.main.character_id,
            character_name=self.main.character_name,
            primary_character_id=self.main.character_id,
            primary_character_name=self.main.character_name,
            ship_type_id=587,
            ship_name="Rifter",
            killmail_id=1,
            amount=1,
        )
        summary = self.client.get(SUMMARY_URL, **self._auth()).json()
        self.assertEqual(summary["srp_requests"], 1)

        self._delete({"confirm_name": "Kel'dar Atram"})

        self.assertEqual(
            EveCharacter.objects.filter(
                character_id=self.main.character_id, user__isnull=True
            ).count(),
            1,
        )
        self.assertEqual(
            EveFleetShipReimbursement.objects.filter(
                character_name="Kel'dar Atram", user__isnull=True
            ).count(),
            1,
        )

    def test_without_a_main_the_word_is_delete(self):
        user = User.objects.create(username="no-main")
        self.assertEqual(deletion.confirmation_name(user), "DELETE")
        self.assertTrue(deletion.confirmation_matches(user, "delete"))
        self.assertFalse(deletion.confirmation_matches(user, ""))
        self.assertFalse(deletion.summary(user)["has_main"])
