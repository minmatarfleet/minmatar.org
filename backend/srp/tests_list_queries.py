"""The SRP request list costs the same number of queries for any page size."""

from django.contrib.auth.models import User
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.test import TestCase
from fleets.tests import make_test_fleet
from onboarding.seed import ensure_onboarding_programs
from srp.models import EveFleetShipReimbursement
from srp.tests import acknowledge_srp_onboarding_for_user

URL = "/api/srp/v2/requests"


class SrpRequestListQueriesTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        ensure_onboarding_programs()
        acknowledge_srp_onboarding_for_user(self.user)
        self.make_superuser()
        self.fleet = make_test_fleet("Roam", self.user, start=timezone.now())

    def _rows(self, count):
        for index in range(count):
            serial = EveFleetShipReimbursement.objects.count()
            rejecter = User.objects.create(username=f"rejecter-{serial}")
            EveFleetShipReimbursement.objects.create(
                user=self.user,
                fleet=self.fleet,
                status="rejected" if index % 2 else "pending",
                killmail_id=9_000_000 + serial,
                character_id=1,
                character_name="Pilot",
                primary_character_id=1,
                primary_character_name="Pilot",
                amount=1_000_000,
                ship_name="Jaguar",
                ship_type_id=11400,
                denied_by=rejecter if index % 2 else None,
                denial_reversed_by=rejecter if index % 2 else None,
            )

    def _get(self):
        return self.client.get(URL, HTTP_AUTHORIZATION=f"Bearer {self.token}")

    def test_query_count_does_not_grow_with_the_rows(self):
        self._rows(2)  # one pending, one rejected and reversed
        self._get()
        with CaptureQueriesContext(connection) as two_rows:
            self.assertEqual(2, len(self._get().json()["items"]))
        self._rows(6)
        with self.assertNumQueries(len(two_rows)):
            response = self._get()
        items = response.json()["items"]
        self.assertEqual(8, len(items))
        self.assertTrue(any(i["denied_at"] is None for i in items))
        self.assertTrue(any(i["can_deny"] for i in items))
