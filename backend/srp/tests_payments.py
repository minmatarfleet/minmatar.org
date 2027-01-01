"""Who approved and who paid an SRP claim (#4222)."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from app.testing import make_token
from eveonline.client import EsiResponse
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter
from groups.helpers.feature_access import clear_feature_cache
from onboarding.seed import ensure_onboarding_programs
from srp.helpers import recalculate_outstanding
from srp.models import EveFleetShipReimbursement
from srp.tests import acknowledge_srp_onboarding_for_user
from users.helpers import add_user_permission

V2 = "/api/srp/v2/requests"


class SrpPaymentTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        ensure_onboarding_programs()
        self.pilot = self.user
        self._named(self.pilot, 1, "Rens Runner")
        self.ayla = self._processor("ayla", 2, "Ayla Ren")
        self.brin = self._processor("brin", 3, "Brin Oko")
        acknowledge_srp_onboarding_for_user(self.pilot)
        esi = patch("srp.helpers.EsiClient")
        self.mail = esi.start().return_value.send_evemail
        self.mail.return_value = EsiResponse(201, data=1)
        self.addCleanup(esi.stop)

    def _named(self, user, character_id, name):
        character = EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=user
        )
        set_primary_character(user, character)

    def _processor(self, username, character_id, name):
        user = User.objects.create(username=username)
        self._named(user, character_id, name)
        for permission in (
            "view_evefleetshipreimbursement",
            "change_evefleetshipreimbursement",
        ):
            add_user_permission(user, permission)
        acknowledge_srp_onboarding_for_user(user)
        clear_feature_cache()
        return user

    def _claim(self, status="pending", user=None, **values):
        return EveFleetShipReimbursement.objects.create(
            user=user or self.pilot,
            status=status,
            killmail_id=9,
            external_killmail_link="x",
            character_id=1,
            character_name="Rens Runner",
            primary_character_id=1,
            primary_character_name="Rens Runner",
            amount=10_000_000,
            ship_name="Jaguar",
            ship_type_id=11400,
            **values,
        )

    def _patch(self, user, path, payload):
        return self.client.patch(
            f"{V2}/{path}",
            payload,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )

    def _decide(self, user, claim, status, reason="Not a doctrine fit"):
        return self._patch(
            user, claim.id, {"status": status, "reason": reason}
        )

    def _pay(self, user, claim, paid=True):
        return self._patch(user, f"{claim.id}/paid", {"paid": paid})

    def _get(self, user, claim):
        return self.client.get(
            f"{V2}/{claim.id}",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        ).json()

    def _refused(self, response, detail, code=400):
        self.assertEqual(code, response.status_code, response.content)
        self.assertEqual(detail, response.json()["detail"])

    def test_approving_keeps_who_did(self):
        claim = self._claim()
        self.assertEqual(
            200, self._decide(self.ayla, claim, "approved").status_code
        )
        shown = self._get(self.brin, claim)
        self.assertEqual("Ayla Ren", shown["approved_by_name"])
        self.assertIsNotNone(shown["approved_at"])

    def test_approving_again_is_refused_and_sends_no_second_mail(self):
        claim = self._claim()
        self._decide(self.ayla, claim, "approved")
        for user in (self.brin, self.ayla):
            self._refused(
                self._decide(user, claim, "approved"),
                "Already approved by Ayla Ren",
            )
        claim.refresh_from_db()
        self.assertEqual(self.ayla, claim.approved_by)
        self.assertEqual(1, self.mail.call_count)

    def test_rejecting_again_is_refused_and_sends_no_second_mail(self):
        claim = self._claim()
        self._decide(self.ayla, claim, "rejected")
        self._refused(
            self._decide(self.brin, claim, "rejected"),
            "Already rejected by Ayla Ren",
        )
        self.assertEqual(1, self.mail.call_count)

    def test_an_old_approval_is_refused_without_a_name(self):
        claim = self._claim("approved", approved_at=timezone.now())
        self._refused(
            self._decide(self.ayla, claim, "approved"), "Already approved"
        )
        self.assertIsNone(self._get(self.ayla, claim)["approved_by_name"])

    def test_a_reversed_approval_can_be_approved_again_by_someone_else(self):
        claim = self._claim()
        self._decide(self.ayla, claim, "approved")
        self._decide(self.ayla, claim, "pending")
        self.assertEqual(
            200, self._decide(self.brin, claim, "approved").status_code
        )
        claim.refresh_from_db()
        self.assertEqual(self.brin, claim.approved_by)

    def test_a_claim_is_paid_once_before_or_after_approval(self):
        for status in ("pending", "approved"):
            claim = self._claim(status)
            paid = self._pay(self.ayla, claim)
            self.assertEqual(200, paid.status_code, paid.content)
            self.assertEqual("Ayla Ren", paid.json()["paid_by_name"])
            self._refused(
                self._pay(self.brin, claim), "Already paid by Ayla Ren"
            )
            claim.refresh_from_db()
            self.assertEqual(status, claim.status)
            self.assertEqual(self.ayla, claim.paid_by)
            claim.delete()

    def test_a_wrong_press_is_taken_back(self):
        claim = self._claim("approved")
        self._pay(self.ayla, claim)
        undone = self._pay(self.brin, claim, paid=False)
        self.assertEqual(200, undone.status_code)
        self.assertIsNone(undone.json()["paid_at"])
        self.assertEqual(200, self._pay(self.brin, claim).status_code)

    def test_a_turned_down_claim_cannot_be_paid(self):
        for status in ("rejected", "withdrawn"):
            self._refused(
                self._pay(self.ayla, self._claim(status)),
                f"This request is {status}",
            )

    def test_a_paid_claim_cannot_be_turned_down_or_withdrawn(self):
        claim = self._claim()
        self._pay(self.ayla, claim)
        self._refused(
            self._decide(self.brin, claim, "rejected"),
            "Already paid by Ayla Ren",
        )
        # The pilot isn't told who.
        self._refused(
            self._decide(self.pilot, claim, "withdrawn"), "Already paid"
        )
        claim.refresh_from_db()
        self.assertEqual("pending", claim.status)
        self.assertEqual(
            200, self._decide(self.brin, claim, "approved").status_code
        )

    def test_a_paid_claim_keeps_its_amount(self):
        claim = self._claim(paid_at=timezone.now())
        self.assertEqual(0, recalculate_outstanding(self.ayla)["updated"])
        claim.refresh_from_db()
        self.assertEqual(10_000_000, claim.amount)

    def test_only_the_srp_team_marks_a_claim_paid(self):
        claim = self._claim()
        self.assertEqual(403, self._pay(self.pilot, claim).status_code)
        own = self._claim(user=self.ayla)
        self._refused(
            self._pay(self.ayla, own),
            "You cannot decide your own request",
            403,
        )
        self.ayla.is_superuser = True
        self.ayla.save()
        self.assertEqual(200, self._pay(self.ayla, own).status_code)
        missing = self._patch(self.brin, "999999/paid", {"paid": True})
        self.assertEqual(404, missing.status_code)

    def test_the_pilot_sees_when_but_not_who(self):
        claim = self._claim(
            "approved",
            approved_by=self.ayla,
            approved_at=timezone.now() - timedelta(hours=1),
            paid_by=self.ayla,
            paid_at=timezone.now(),
        )
        add_user_permission(self.pilot, "view_evefleetshipreimbursement")
        clear_feature_cache()
        shown = self._get(self.pilot, claim)
        self.assertIsNotNone(shown["paid_at"])
        self.assertIsNone(shown["paid_by_name"])
        self.assertIsNone(shown["approved_by_name"])

    def test_a_payment_outlives_the_account_that_made_it(self):
        claim = self._claim("approved", paid_by=self.ayla)
        claim.paid_at = timezone.now()
        claim.save()
        self.ayla.delete()
        self._refused(self._pay(self.brin, claim), "Already paid")
