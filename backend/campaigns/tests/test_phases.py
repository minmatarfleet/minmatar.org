"""The Overview's timeline phases and first-visit notice."""

import json
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client, TestCase

from audit.models import AuditEntry
from campaigns.tests.helpers import auth_headers, grant, make_campaign

BASE = "/api/campaigns"


class CampaignPhasesTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.campaign = make_campaign()
        self.manager = User.objects.create(username="director")
        grant(self.manager, "change_campaign", "view_campaign")
        self.pilot = User.objects.create(username="pilot")
        grant(self.pilot, "view_campaign")
        self.url = f"{BASE}/{self.campaign.slug}"

    def _send(self, method, path, user, body=None):
        kwargs = auth_headers(user)
        if body is not None:
            kwargs["data"] = json.dumps(body)
            kwargs["content_type"] = "application/json"
        return getattr(self.client, method)(path, **kwargs)

    def _phase(self, title, days_before_start, days_long):
        start = self.campaign.start_at - timedelta(days=days_before_start)
        return {
            "title": title,
            "description": f"{title} happened.",
            "start_at": start.isoformat(),
            "end_at": (start + timedelta(days=days_long)).isoformat(),
        }

    def test_no_phases_keeps_plain_dates(self):
        response = self._send("get", self.url, self.pilot)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["phases"], [])
        self.assertEqual(response.json()["notice_title"], "")

    def test_save_phases_and_read_them_in_order(self):
        response = self._send(
            "patch",
            f"{self.url}/settings",
            self.manager,
            {
                "phases": [
                    self._phase("Probing", 28, 28),
                    self._phase("Overstepping", 180, 150),
                ],
                "phase_title": "War declared",
                "phase_description": "The holy war.",
                "notice_title": "Still in development",
                "notice_md": "Check back for new features!",
            },
        )
        self.assertEqual(response.status_code, 200)
        settings = response.json()
        self.assertEqual(
            [row["title"] for row in settings["phases"]],
            ["Overstepping", "Probing"],
        )
        self.assertEqual(settings["phase_title"], "War declared")
        # Admin › Changes lists each of them.
        [entry] = AuditEntry.objects.filter(screen="campaigns")
        self.assertLessEqual(
            {
                "phases",
                "phase_title",
                "phase_description",
                "notice_title",
                "notice_md",
            },
            {row["field"] for row in entry.changes},
        )

        detail = self._send("get", self.url, self.pilot).json()
        phases = detail["phases"]
        self.assertEqual(
            [row["title"] for row in phases],
            ["Overstepping", "Probing", "War declared"],
        )
        # The campaign's own phase runs on the campaign's dates.
        self.assertTrue(phases[-1]["campaign_dates"])
        self.assertEqual(
            phases[-1]["start_at"][:16],
            self.campaign.start_at.isoformat()[:16],
        )
        self.assertEqual(detail["notice_title"], "Still in development")

    def test_campaign_phase_follows_new_dates(self):
        self._send(
            "patch",
            f"{self.url}/settings",
            self.manager,
            {"phase_title": "War declared"},
        )
        new_end = self.campaign.end_at + timedelta(days=10)
        self._send(
            "patch",
            f"{self.url}/settings",
            self.manager,
            {"end_at": new_end.isoformat()},
        )
        phases = self._send("get", self.url, self.pilot).json()["phases"]
        self.assertEqual(len(phases), 1)
        self.assertEqual(phases[0]["end_at"][:16], new_end.isoformat()[:16])

    def test_phase_must_end_after_it_starts(self):
        bad = self._phase("Backwards", 10, 5)
        bad["end_at"], bad["start_at"] = bad["start_at"], bad["end_at"]
        response = self._send(
            "patch", f"{self.url}/settings", self.manager, {"phases": [bad]}
        )
        self.assertEqual(response.status_code, 400)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.phases, [])

    def test_only_managers_save_phases(self):
        response = self._send(
            "patch",
            f"{self.url}/settings",
            self.pilot,
            {"phases": [self._phase("Probing", 28, 28)]},
        )
        self.assertEqual(response.status_code, 403)
