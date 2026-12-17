"""Rejection reasons on corporation applications (#3539).

A reviewer picks why they rejected an application and may add a note.
Both are for reviewers only: the applicant's own view and the Discord
notice in their thread never carry them.
"""

from django.contrib.auth.models import User
from django.db.models import signals
from django.test import Client

from app.test import TestCase
from applications.discord import application_rejected_message
from applications.models import EveCorporationApplication
from applications.signals import eve_corporation_application_post_save
from eveonline.models import EveCorporation

BASE_URL = "/api/applications/corporations/123/applications/"


class RejectionReasonTest(TestCase):
    def setUp(self):
        signals.post_save.disconnect(
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        self.addCleanup(
            signals.post_save.connect,
            eve_corporation_application_post_save,
            sender=EveCorporationApplication,
            dispatch_uid="eve_corporation_application_post_save",
        )
        self.client = Client()
        super().setUp()
        EveCorporation.objects.create(corporation_id=123, name="Test Corp")
        self.applicant = User.objects.create(username="applicant")
        self.application = EveCorporationApplication.objects.create(
            user=self.applicant, corporation_id=123, description="Hi"
        )

    def _reject(self, body, application=None):
        application = application or self.application
        return self.client.post(
            f"{BASE_URL}{application.id}/reject",
            body,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def _detail(self, application=None):
        application = application or self.application
        return self.client.get(
            f"{BASE_URL}{application.id}",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def test_reject_stores_reason_and_trimmed_note(self):
        self.make_superuser()
        response = self._reject(
            {"reason": "no_reply", "note": "  Went quiet after day 2.  "}
        )
        self.assertEqual(response.status_code, 200)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, "rejected")
        self.assertEqual(self.application.rejection_reason, "no_reply")
        self.assertEqual(
            self.application.rejection_note, "Went quiet after day 2."
        )

    def test_reject_without_a_note_is_fine(self):
        self.make_superuser()
        response = self._reject({"reason": "requirements"})
        self.assertEqual(response.status_code, 200)
        self.application.refresh_from_db()
        self.assertEqual(self.application.rejection_reason, "requirements")
        self.assertEqual(self.application.rejection_note, "")

    def test_reject_needs_a_known_reason(self):
        self.make_superuser()
        for body in ({}, {"reason": ""}, {"reason": "rude"}):
            response = self._reject(body)
            self.assertEqual(response.status_code, 422, body)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, "pending")
        self.assertEqual(self.application.rejection_reason, "")

    def test_reject_refuses_a_note_over_the_limit(self):
        self.make_superuser()
        limit = EveCorporationApplication.REJECTION_NOTE_MAX_LENGTH
        response = self._reject({"reason": "other", "note": "x" * (limit + 1)})
        self.assertEqual(response.status_code, 422)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, "pending")

        response = self._reject({"reason": "other", "note": "x" * limit})
        self.assertEqual(response.status_code, 200)

    def test_every_listed_reason_is_accepted(self):
        self.make_superuser()
        for code, _ in EveCorporationApplication.REJECTION_REASON_CHOICES:
            application = EveCorporationApplication.objects.create(
                user=self.applicant, corporation_id=123, description="Hi"
            )
            response = self._reject({"reason": code}, application)
            self.assertEqual(response.status_code, 200, code)

    def test_reviewer_sees_reason_and_note(self):
        self.make_superuser()
        self._reject({"reason": "security", "note": "Spy alt."})
        data = self._detail().json()
        self.assertEqual(data["rejection_reason"], "security")
        self.assertEqual(data["rejection_note"], "Spy alt.")

    def test_pending_application_has_no_reason(self):
        self.make_superuser()
        data = self._detail().json()
        self.assertIsNone(data["rejection_reason"])
        self.assertIsNone(data["rejection_note"])

    def test_applicant_never_sees_reason_or_note(self):
        self.application.status = "rejected"
        self.application.rejection_reason = "security"
        self.application.rejection_note = "Spy alt."
        self.application.user = self.user
        self.application.save()
        # Even an applicant who also reviews this corporation's applications.
        for superuser in (False, True):
            if superuser:
                self.make_superuser()
            response = self._detail()
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["status"], "rejected")
            self.assertIsNone(data["rejection_reason"])
            self.assertIsNone(data["rejection_note"])
            self.assertNotIn("Spy alt.", response.content.decode())

    def test_applicant_notice_points_to_other_corporations(self):
        message = application_rejected_message()
        self.assertIn("/alliance/corporations/list/", message)
        self.assertNotIn("contact your recruiter", message)
        for code, label in EveCorporationApplication.REJECTION_REASON_CHOICES:
            self.assertNotIn(label, message, code)
