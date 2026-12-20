"""A pilot refused a campaign management action is told why."""

import json

from django.contrib.auth.models import Group, User
from django.db.models import signals

from app.test import TestCase
from campaigns.tests.helpers import auth_headers, make_campaign
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import UserCommunityStatus

BASE = "/api/campaigns"

# (method, path under the campaign, body) for every endpoint that refuses
# through campaigns.endpoints.manage._denied. Bodies are just valid enough
# to reach the permission check.
DENIED_ROUTES = [
    ("patch", "/systems/1", {}),
    ("post", "/areas", {"scope": "constellation", "name": "Area"}),
    ("delete", "/areas/1", None),
    ("post", "/week/propose", None),
    ("patch", "/week/1", {"target": 1}),
    ("post", "/commander-order", {"text": "Hold Kamela"}),
    (
        "post",
        "/structures",
        {
            "name": "Astra",
            "structure_type": "astrahus",
            "system_name": "Kamela",
        },
    ),
    ("post", "/structures/timers", {"timer_id": 1}),
    ("post", "/parties", {"name": "Enemy"}),
    ("delete", "/parties/1", None),
    ("delete", "/structures/1", None),
    ("delete", "/fittings/1", None),
    ("post", "/fittings", {"fitting_id": 1}),
    ("get", "/coordination", None),
    ("put", "/coordination", {}),
    ("get", "/roles/suggestions", None),
    ("patch", "/roles/recon", {}),
    ("post", "/roles/recon/members", {}),
    ("delete", "/roles/recon/members/1", None),
    ("post", "/systems", {"solar_system_id": 30003068}),
]


class CampaignDenialReasonTestCase(TestCase):
    def setUp(self):
        super().setUp()
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        clear_feature_cache()
        SyncCommand().handle()
        self.addCleanup(clear_feature_cache)
        self.campaign = make_campaign()
        self.pilot = User.objects.create(username="away")
        UserCommunityStatus.objects.create(
            user=self.pilot, status=UserCommunityStatus.STATUS_ON_LEAVE
        )

    def _call(self, method, path, body):
        kwargs = auth_headers(self.pilot)
        if body is not None:
            kwargs.update(
                data=json.dumps(body), content_type="application/json"
            )
        return getattr(self.client, method)(
            f"{BASE}/{self.campaign.slug}{path}", **kwargs
        )

    def test_on_leave_non_manager_is_not_sent_to_their_ceo(self):
        # Set back to active they still couldn't manage the campaign, so the
        # reason is not their leave.
        for method, path, body in DENIED_ROUTES:
            with self.subTest(f"{method} {path}"):
                response = self._call(method, path, body)
                self.assertEqual(response.status_code, 403, response.content)
                body = response.json()
                self.assertEqual(body["detail"], "feature_denied")
                self.assertIn(
                    body["feature"],
                    ("campaigns.manage", "campaigns.coordination"),
                )
                self.assertEqual(body["reason"], "not_eligible")
