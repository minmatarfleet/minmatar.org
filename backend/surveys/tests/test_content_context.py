"""The recent fleets a survey names are ones that have flown."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from app.test import TestCase
from fleets.tests import (
    disconnect_fleet_signals,
    make_test_fleet,
    setup_fleet_reference_data,
)
from surveys.helpers.content import content_bracket_context


class RecentFleetsTestCase(TestCase):
    def setUp(self):
        super().setUp()
        disconnect_fleet_signals()
        setup_fleet_reference_data()
        self.fc = User.objects.create(username="fc")
        now = timezone.now()
        self.flown = make_test_fleet("Flown", self.fc, now - timedelta(days=2))
        self.ahead = make_test_fleet("Ahead", self.fc, now + timedelta(days=2))
        self.cancelled = make_test_fleet(
            "Cancelled", self.fc, now - timedelta(days=3)
        )
        self.cancelled.status = "cancelled"
        self.cancelled.save(update_fields=["status"])

    def test_only_fleets_that_started_and_were_not_cancelled(self):
        context = content_bracket_context("training")
        titles = [row["title"] for row in context["recent_fleets"]]
        self.assertEqual(len(titles), 1)
        self.assertEqual(
            [row["objective"] for row in context["recent_fleets"]], ["Flown"]
        )
