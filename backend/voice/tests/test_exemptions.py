"""Personal voice exemptions: community voice for one named pilot."""

import json
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import RequestFactory
from django.contrib.admin.sites import AdminSite
from django.utils import timezone

from voice import channels, store
from voice.access import REASON_BANNED, REASON_NOT_MAIN, voice_record
from voice.admin import VoiceExemptionAdmin
from voice.models import (
    VoiceAuditEvent,
    VoiceBan,
    VoiceExemption,
    VoiceGrant,
)
from voice.publisher import publish_character
from voice.tasks import expire_grants
from voice.tests.helpers import VoiceTestCase


class ExemptionAccessTest(VoiceTestCase):
    def test_an_exempt_pilot_joins_the_community(self):
        _, site_guest = self.pilot("site guest", "Guest")
        _, no_account = self.pilot("no account", user=False)
        for character in (site_guest, no_account):
            with self.subTest(character=character.character_name):
                self.assertFalse(voice_record(character.character_id).admitted)
                VoiceExemption.objects.create(
                    character_id=character.character_id
                )
                record = voice_record(character.character_id)
                self.assertTrue(record.admitted)
                self.assertEqual(
                    record.server_groups, [channels.GROUP_COMMUNITY]
                )

    def test_an_exemption_gives_no_fleet_branch(self):
        _, character = self.pilot("exempt", user=False)
        self.lease(self.fleet(), branch=2)
        VoiceExemption.objects.create(character_id=character.character_id)
        self.assertEqual(voice_record(character.character_id).branches, {})

    def test_a_ban_beats_an_exemption(self):
        _, character = self.pilot("banned", user=False)
        VoiceExemption.objects.create(character_id=character.character_id)
        VoiceBan.objects.create(character_id=character.character_id)
        record = voice_record(character.character_id)
        self.assertFalse(record.admitted)
        self.assertEqual(record.reason, REASON_BANNED)

    def test_an_exemption_does_not_let_an_alt_in(self):
        user, _ = self.pilot("main", "Guest")
        alt = self.alt(user, "alt")
        VoiceExemption.objects.create(character_id=alt.character_id)
        record = voice_record(alt.character_id)
        self.assertFalse(record.admitted)
        self.assertEqual(record.reason, REASON_NOT_MAIN)

    def test_expired_or_lifted_exemptions_give_nothing(self):
        _, character = self.pilot("was exempt", user=False)
        VoiceExemption.objects.create(
            character_id=character.character_id,
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        VoiceExemption.objects.create(
            character_id=character.character_id, lifted_at=timezone.now()
        )
        self.assertFalse(voice_record(character.character_id).admitted)
        VoiceExemption.objects.create(
            character_id=character.character_id,
            expires_at=timezone.now() + timedelta(days=1),
        )
        self.assertTrue(voice_record(character.character_id).admitted)

    def test_fleet_grants_still_work_alongside_an_exemption(self):
        _, character = self.pilot("exempt pilot", user=False)
        fleet = self.fleet()
        self.lease(fleet, branch=2)
        VoiceGrant.objects.create(
            character_id=character.character_id,
            fleet=fleet,
            source=VoiceGrant.SOURCE_VOLUNTEER,
        )
        VoiceExemption.objects.create(character_id=character.character_id)
        record = voice_record(character.character_id)
        self.assertEqual(record.server_groups, [channels.GROUP_COMMUNITY])
        self.assertIn("2", record.branches)


class ExemptionRepublishTest(VoiceTestCase):
    def republished(self, change) -> bool:
        with patch(
            "voice.signals.publish_character_task"
        ) as task, self.captureOnCommitCallbacks(execute=True):
            change()
        return task.apply_async.called

    def test_adding_changing_or_removing_republishes_the_pilot(self):
        _, character = self.pilot("exempt", user=False)
        self.identity(character)
        row = {}

        def add():
            row["exemption"] = VoiceExemption.objects.create(
                character_id=character.character_id
            )

        def lift():
            row["exemption"].lifted_at = timezone.now()
            row["exemption"].save()

        self.assertTrue(self.republished(add))
        self.assertTrue(self.republished(lift))
        self.assertTrue(self.republished(row["exemption"].delete))

    def test_a_pilot_who_never_signed_in_to_voice_is_not_republished(self):
        _, character = self.pilot("never signed in", user=False)
        self.assertFalse(
            self.republished(
                lambda: VoiceExemption.objects.create(
                    character_id=character.character_id
                )
            )
        )

    def test_the_minute_task_republishes_an_exemption_that_just_expired(self):
        _, character = self.pilot("expiring", user=False)
        self.identity(character)
        exemption = VoiceExemption.objects.create(
            character_id=character.character_id,
            expires_at=timezone.now() + timedelta(minutes=5),
        )
        publish_character(character.character_id)
        key = store.CHAR_KEY.format(character.character_id)
        self.assertTrue(json.loads(store.memory_store().get(key))["admitted"])

        VoiceExemption.objects.filter(pk=exemption.pk).update(
            expires_at=timezone.now() - timedelta(seconds=30)
        )
        expire_grants()
        self.assertFalse(json.loads(store.memory_store().get(key))["admitted"])


class ExemptionAdminTest(VoiceTestCase):
    def test_admin_records_who_added_it_and_audits_the_change(self):
        _, character = self.pilot("exempt", user=False)
        admin_user = User.objects.create_superuser("ops", password="x")
        request = RequestFactory().post("/")
        request.user = admin_user
        model_admin = VoiceExemptionAdmin(VoiceExemption, AdminSite())
        exemption = VoiceExemption(
            character_id=character.character_id, reason="guest FC"
        )
        model_admin.save_model(request, exemption, form=None, change=False)
        exemption.refresh_from_db()
        self.assertEqual(exemption.created_by, admin_user)
        event = VoiceAuditEvent.objects.get(
            kind=VoiceAuditEvent.KIND_EXEMPTION
        )
        self.assertEqual(event.character_id, character.character_id)
        self.assertEqual(event.actor, admin_user)
        self.assertEqual(event.detail["action"], "added")

    def _admin(self):
        admin_user = User.objects.create_superuser("ops", password="x")
        request = RequestFactory().post("/")
        request.user = admin_user
        return request, VoiceExemptionAdmin(VoiceExemption, AdminSite())

    def test_the_pilot_cannot_be_changed_on_an_existing_exemption(self):
        _, character = self.pilot("exempt", user=False)
        request, model_admin = self._admin()
        exemption = VoiceExemption.objects.create(
            character_id=character.character_id, reason="guest FC"
        )
        self.assertNotIn(
            "character_id", model_admin.get_readonly_fields(request)
        )
        self.assertIn(
            "character_id",
            model_admin.get_readonly_fields(request, exemption),
        )

    def test_lifting_and_deleting_are_audited(self):
        _, first = self.pilot("first", user=False)
        _, second = self.pilot("second", user=False)
        request, model_admin = self._admin()
        exemption = VoiceExemption.objects.create(
            character_id=first.character_id, reason="guest FC"
        )
        exemption.lifted_at = timezone.now()
        model_admin.save_model(request, exemption, form=None, change=True)
        changed = VoiceAuditEvent.objects.get(
            kind=VoiceAuditEvent.KIND_EXEMPTION, detail__action="changed"
        )
        self.assertTrue(changed.detail["lifted"])
        VoiceExemption.objects.create(
            character_id=second.character_id, reason="guest FC"
        )
        model_admin.delete_queryset(request, VoiceExemption.objects.all())
        self.assertFalse(VoiceExemption.objects.exists())
        deleted = VoiceAuditEvent.objects.filter(
            kind=VoiceAuditEvent.KIND_EXEMPTION, detail__action="deleted"
        )
        self.assertEqual(
            set(deleted.values_list("character_id", flat=True)),
            {first.character_id, second.character_id},
        )
