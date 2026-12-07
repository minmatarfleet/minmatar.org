"""Survey managers can read results; nobody else gains access (owner
decision, 2026-12-07)."""

from django.contrib.auth.models import Permission, User
from django.test import Client, TestCase
from django.utils import timezone

from app.testing import make_token
from groups.helpers.feature_access import (
    can_use_feature,
    clear_feature_cache,
)
from surveys.constants import STATUS_OPEN
from surveys.models import SurveyCampaign

BASE = "/api/surveys"


class ResultsAccessTests(TestCase):
    def setUp(self):
        clear_feature_cache()
        self.client = Client()
        self.campaign = SurveyCampaign.objects.create(
            year=2027,
            quarter=1,
            definition_key="community",
            title="2027 Q1",
            status=STATUS_OPEN,
            opens_at=timezone.now(),
        )

    def _get(self, user, path):
        auth = {"HTTP_AUTHORIZATION": f"Bearer {make_token(user)}"}
        return self.client.get(f"{BASE}/{self.campaign.pk}/{path}", **auth)

    def test_survey_manager_can_view_results(self):
        manager = User.objects.create(username="survey_lead")
        manager.user_permissions.add(
            Permission.objects.get(
                codename="change_surveycampaign",
                content_type__app_label="surveys",
            )
        )
        self.assertTrue(can_use_feature(manager, "surveys.results.view"))
        self.assertEqual(self._get(manager, "results").status_code, 200)
        self.assertEqual(self._get(manager, "report").status_code, 200)
        self.assertEqual(self._get(manager, "corp-report").status_code, 200)

    def test_pilot_without_survey_management_cannot_view_results(self):
        pilot = User.objects.create(username="pilot")
        self.assertFalse(can_use_feature(pilot, "surveys.results.view"))
        self.assertEqual(self._get(pilot, "results").status_code, 403)
        self.assertEqual(self._get(pilot, "report").status_code, 403)
        self.assertEqual(self._get(pilot, "corp-report").status_code, 403)
