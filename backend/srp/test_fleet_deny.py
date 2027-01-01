"""FCs see and reject SRP on fleets they created, never approve (FLT-60..64)."""

from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.db.models import signals
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from app.testing import make_token
from fleets.tests import (
    disconnect_fleet_signals,
    make_test_fleet,
    setup_fleet_reference_data,
)
from groups.helpers.feature_access import (
    can_use_feature,
    clear_feature_cache,
)
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import AffiliationType, UserAffiliation
from notifications.models import NotificationChannel, NotificationDelivery
from onboarding.seed import ensure_onboarding_programs
from srp.models import EveFleetShipReimbursement
from srp.tests import (
    BASE_URL,
    BASE_URL_V2_REQUESTS,
    KM_CHAR,
    KM_LINK,
    acknowledge_srp_onboarding_for_user,
)

REASON = "Flew an unapproved fit"


class FleetDenyTestCase(TestCase):
    def setUp(self):
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        super().setUp()  # self.user is the FC
        self.client = Client()
        ensure_onboarding_programs()
        disconnect_fleet_signals()
        setup_fleet_reference_data()

        alliance_group = Group.objects.create(name="Alliance")
        self.alliance = AffiliationType.objects.create(
            name="Alliance", group=alliance_group, priority=10, default=False
        )
        self.fc = self.user
        self.fc_token = self.token
        self.pilot = self._alliance_user("pilot")
        self.other_fc = self._alliance_user("other_fc")
        self.member = self._alliance_user("member")
        self._affiliate(self.fc)
        SyncCommand().handle()
        clear_feature_cache()

        self.fleet = make_test_fleet("Mine", self.fc)
        self.other_fleet = make_test_fleet("Theirs", self.other_fc)
        self.request_row = self._request(self.pilot, self.fleet)

    def _affiliate(self, user):
        UserAffiliation.objects.get_or_create(
            user=user, affiliation=self.alliance
        )
        acknowledge_srp_onboarding_for_user(user)

    def _alliance_user(self, name):
        user = User.objects.create(username=name)
        user.token = make_token(user)
        self._affiliate(user)
        return user

    def _request(self, user, fleet, status="pending", killmail_id=1):
        return EveFleetShipReimbursement.objects.create(
            user=user,
            fleet=fleet,
            status=status,
            killmail_id=killmail_id,
            external_killmail_link=KM_LINK,
            character_id=KM_CHAR,
            character_name="Pilot",
            primary_character_id=KM_CHAR,
            primary_character_name="Pilot",
            amount=10_000_000,
            ship_name="Jaguar",
            ship_type_id=11400,
        )

    def _auth(self, user):
        return {"HTTP_AUTHORIZATION": f"Bearer {make_token(user)}"}

    def _patch(self, row, payload, user=None, url=BASE_URL_V2_REQUESTS):
        auth = self._auth(user) if user else {}
        return self.client.patch(
            f"{url}/{row.id}",
            payload,
            content_type="application/json",
            **auth,
        )

    def _list(self, user, query=""):
        return self.client.get(
            f"{BASE_URL_V2_REQUESTS}{query}", **self._auth(user)
        )

    def _processor(self):
        user = User.objects.create(username="processor", is_superuser=True)
        acknowledge_srp_onboarding_for_user(user)
        return user

    def test_feature_defaults_to_alliance_pilots(self):
        self.assertTrue(can_use_feature(self.fc, "srp.fleet_deny"))
        stranger = User.objects.create(username="stranger")
        self.assertFalse(can_use_feature(stranger, "srp.fleet_deny"))

    # FLT-60
    def test_fc_lists_every_request_on_their_fleet(self):
        self._request(self.member, self.fleet, killmail_id=2)
        self._request(self.member, self.other_fleet, killmail_id=3)

        response = self._list(self.fc, f"?fleet_id={self.fleet.id}")

        self.assertEqual(200, response.status_code, response.content)
        items = response.json()["items"]
        self.assertEqual(2, len(items))
        self.assertTrue(all(i["fleet_id"] == self.fleet.id for i in items))
        self.assertTrue(all(i["can_deny"] for i in items))

    def test_list_says_whether_the_caller_reviews_the_fleet(self):
        mine = self._list(self.fc, f"?fleet_id={self.fleet.id}").json()
        theirs = self._list(self.fc, f"?fleet_id={self.other_fleet.id}").json()
        plain = self._list(self.fc).json()
        self.assertTrue(mine["can_review_fleet"])
        self.assertFalse(theirs["can_review_fleet"])
        self.assertFalse(plain["can_review_fleet"])

    def test_fc_cannot_list_a_fleet_they_did_not_create(self):
        self._request(self.member, self.other_fleet, killmail_id=3)

        response = self._list(self.fc, f"?fleet_id={self.other_fleet.id}")

        self.assertEqual([], response.json()["items"])

    def test_fc_without_fleet_filter_still_sees_only_their_own(self):
        response = self._list(self.fc)
        self.assertEqual([], response.json()["items"])

    def test_member_cannot_list_an_fcs_fleet(self):
        response = self._list(self.member, f"?fleet_id={self.fleet.id}")
        self.assertEqual([], response.json()["items"])

    def test_anonymous_cannot_list(self):
        response = self.client.get(
            f"{BASE_URL_V2_REQUESTS}?fleet_id={self.fleet.id}"
        )
        self.assertIn(response.status_code, (401, 403))

    # FLT-61
    def test_fc_rejects_a_pending_request_with_a_reason(self):
        with patch("notifications.service._enqueue_delivery"):
            response = self._patch(
                self.request_row,
                {"status": "rejected", "reason": REASON},
                self.fc,
            )

        self.assertEqual(200, response.status_code, response.content)
        self.request_row.refresh_from_db()
        self.assertEqual("rejected", self.request_row.status)
        self.assertEqual(self.fc, self.request_row.denied_by)
        self.assertIsNotNone(self.request_row.denied_at)
        self.assertEqual(REASON, self.request_row.denial_reason)

    def test_fc_cannot_reject_a_paid_request(self):
        self.request_row.paid_at = timezone.now()
        self.request_row.save()
        items = self._list(self.fc, f"?fleet_id={self.fleet.id}").json()[
            "items"
        ]
        self.assertFalse(
            any(i["can_deny"] for i in items if i["id"] == self.request_row.id)
        )
        response = self._patch(
            self.request_row, {"status": "rejected", "reason": REASON}, self.fc
        )
        self.assertEqual(400, response.status_code)
        self.assertEqual("Already paid", response.json()["detail"])

    def test_legacy_patch_route_follows_the_same_rules(self):
        with patch("notifications.service._enqueue_delivery"):
            response = self._patch(
                self.request_row,
                {"status": "rejected", "reason": REASON},
                self.fc,
                url=BASE_URL,
            )
        self.assertEqual(200, response.status_code, response.content)
        response = self._patch(
            self._request(self.pilot, self.fleet, killmail_id=9),
            {"status": "approved"},
            self.fc,
            url=BASE_URL,
        )
        self.assertEqual(403, response.status_code)

    @patch("notifications.service._web_push_configured", return_value=True)
    def test_pilot_is_notified_on_the_website_not_discord(self, push_mock):
        with patch("notifications.service._enqueue_delivery"):
            self._patch(
                self.request_row,
                {"status": "rejected", "reason": REASON},
                self.fc,
            )

        rows = NotificationDelivery.objects.filter(
            notification_type="srp.fleet_denied"
        )
        self.assertEqual({self.pilot.id}, {r.user_id for r in rows})
        self.assertEqual({NotificationChannel.WEB}, {r.channel for r in rows})
        self.assertIn(REASON, rows[0].payload["body"])
        self.assertEqual(
            0,
            NotificationDelivery.objects.filter(
                notification_type="srp.fleet_denied",
                channel=NotificationChannel.DISCORD,
            ).count(),
        )

    def test_pilot_sees_the_reason_but_not_who_denied(self):
        with patch("notifications.service._enqueue_delivery"):
            self._patch(
                self.request_row,
                {"status": "rejected", "reason": REASON},
                self.fc,
            )

        response = self._list(self.pilot)

        item = response.json()["items"][0]
        self.assertEqual(REASON, item["denial_reason"])
        self.assertIsNotNone(item["denied_at"])
        self.assertIsNone(item["denied_by_name"])
        self.assertFalse(item["can_deny"])

    def test_missing_or_short_reason_is_refused(self):
        for payload in (
            {"status": "rejected"},
            {"status": "rejected", "reason": "   "},
            {"status": "rejected", "reason": "too short"},
        ):
            response = self._patch(self.request_row, payload, self.fc)
            self.assertEqual(400, response.status_code, payload)
        self.request_row.refresh_from_db()
        self.assertEqual("pending", self.request_row.status)

    def test_overlong_reason_is_refused(self):
        response = self._patch(
            self.request_row,
            {"status": "rejected", "reason": "x" * 501},
            self.fc,
        )
        self.assertEqual(422, response.status_code)

    def test_fc_cannot_reject_on_a_fleet_they_did_not_create(self):
        row = self._request(self.pilot, self.other_fleet, killmail_id=4)

        response = self._patch(
            row, {"status": "rejected", "reason": REASON}, self.fc
        )

        self.assertEqual(403, response.status_code)
        row.refresh_from_db()
        self.assertEqual("pending", row.status)

    def test_fc_cannot_reject_a_non_pending_request(self):
        for status in ("approved", "rejected", "withdrawn"):
            row = self._request(self.pilot, self.fleet, status, killmail_id=7)
            response = self._patch(
                row, {"status": "rejected", "reason": REASON}, self.fc
            )
            self.assertEqual(403, response.status_code, status)
            row.refresh_from_db()
            self.assertEqual(status, row.status)
            self.assertIsNone(row.denied_by)

    def test_fc_without_the_feature_cannot_reject(self):
        with patch(
            "srp.endpoints.requests.helpers.can_use_feature",
            side_effect=lambda user, code: False,
        ):
            response = self._patch(
                self.request_row,
                {"status": "rejected", "reason": REASON},
                self.fc,
            )
        self.assertEqual(403, response.status_code)

    def test_member_cannot_reject_someone_elses_request(self):
        response = self._patch(
            self.request_row,
            {"status": "rejected", "reason": REASON},
            self.member,
        )
        self.assertEqual(403, response.status_code)

    def test_pilot_cannot_reject_their_own_request(self):
        response = self._patch(
            self.request_row,
            {"status": "rejected", "reason": REASON},
            self.pilot,
        )
        self.assertEqual(403, response.status_code)

    def test_anonymous_cannot_reject(self):
        response = self._patch(
            self.request_row, {"status": "rejected", "reason": REASON}
        )
        self.assertIn(response.status_code, (401, 403))
        self.request_row.refresh_from_db()
        self.assertEqual("pending", self.request_row.status)

    # FLT-62
    def test_fc_can_never_approve_or_set_another_status(self):
        for status in ("approved", "pending", "withdrawn"):
            response = self._patch(
                self.request_row,
                {"status": status, "reason": REASON},
                self.fc,
            )
            self.assertEqual(403, response.status_code, status)
        self.request_row.refresh_from_db()
        self.assertEqual("pending", self.request_row.status)
        self.assertIsNone(self.request_row.approved_at)

    def test_fc_cannot_reverse_a_denial(self):
        with patch("notifications.service._enqueue_delivery"):
            self._patch(
                self.request_row,
                {"status": "rejected", "reason": REASON},
                self.fc,
            )
        response = self._patch(
            self.request_row, {"status": "pending"}, self.fc
        )
        self.assertEqual(403, response.status_code)
        self.request_row.refresh_from_db()
        self.assertEqual("rejected", self.request_row.status)

    # FLT-63 and FLT-64
    @patch("srp.helpers.EsiClient")
    def test_processor_keeps_full_rights_on_any_fleet(self, esi_mock):
        esi_mock.return_value.send_evemail.return_value.success.return_value = (
            True
        )
        processor = self._processor()
        row = self._request(self.pilot, self.other_fleet, killmail_id=5)

        response = self._patch(row, {"status": "approved"}, processor)

        self.assertEqual(200, response.status_code, response.content)
        row.refresh_from_db()
        self.assertEqual("approved", row.status)

    @patch("srp.helpers.EsiClient")
    def test_processor_sees_who_denied_and_can_reverse(self, esi_mock):
        processor = self._processor()
        with patch("notifications.service._enqueue_delivery"):
            self._patch(
                self.request_row,
                {"status": "rejected", "reason": REASON},
                self.fc,
            )

        listed = self._list(processor).json()["items"][0]
        self.assertEqual(REASON, listed["denial_reason"])
        self.assertIn("denied_by_name", listed)

        response = self._patch(
            self.request_row, {"status": "pending"}, processor
        )

        self.assertEqual(200, response.status_code, response.content)
        self.request_row.refresh_from_db()
        self.assertEqual("pending", self.request_row.status)
        self.assertEqual(processor, self.request_row.denial_reversed_by)
        self.assertIsNotNone(self.request_row.denial_reversed_at)
        # The denial stays on the row as history.
        self.assertEqual(self.fc, self.request_row.denied_by)

    @patch("srp.helpers.EsiClient")
    def test_processor_rejection_is_recorded_too(self, esi_mock):
        processor = self._processor()

        self._patch(
            self.request_row,
            {"status": "rejected", "reason": "Not covered"},
            processor,
        )

        self.request_row.refresh_from_db()
        self.assertEqual(processor, self.request_row.denied_by)
        self.assertEqual("Not covered", self.request_row.denial_reason)
