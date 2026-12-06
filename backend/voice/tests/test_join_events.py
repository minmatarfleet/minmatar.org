"""Voice joins recorded server-side when a Mumble login spends a token."""

import io
import json
from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, SimpleTestCase, override_settings
from django.utils import timezone

from app import posthog
from voice import connect, join_events
from voice.models import (
    VoiceAuditEvent,
    VoiceCertificate,
    VoiceConnectToken,
    VoiceGrant,
)
from voice.tests.helpers import VoiceTestCase

SECRET = {"HTTP_X_VOICE_SECRET": "voice-test-secret"}
CAPTURE = "app.posthog.requests.post"
KEY = "phc_test"


def ok_response():
    return MagicMock(status_code=200)


class JoinEventsTest(VoiceTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.user, self.character = self.pilot("pilot", "Alliance")
        self.identity_ = self.identity(self.character)
        fc_user, _ = self.pilot("fc", "Alliance")
        self.fleet_ = self.fleet(fc_user)
        self.lease(self.fleet_, branch=2)
        VoiceGrant.objects.create(
            character_id=self.character.character_id,
            fleet=self.fleet_,
            source=VoiceGrant.SOURCE_IN_FLEET,
        )

    def redeem(self, password, cert_hash=""):
        # The PostHog task is queued on commit.
        with self.captureOnCommitCallbacks(execute=True):
            return Client().post(
                "/api/voice/internal/redeem",
                data=json.dumps(
                    {"password": password, "cert_hash": cert_hash}
                ),
                content_type="application/json",
                **SECRET,
            )

    def sent(self, post):
        """The JSON bodies sent to PostHog."""
        return [c.kwargs["json"] for c in post.call_args_list]

    @override_settings(POSTHOG_PROJECT_KEY=KEY)
    def test_a_redeem_records_voice_connected_with_character_and_fleet(self):
        token = connect.mint_token(self.identity_)
        with patch(CAPTURE, return_value=ok_response()) as post:
            response = self.redeem(token, "cert-1")
        self.assertEqual(response.status_code, 200)

        [body] = self.sent(post)
        self.assertEqual(body["event"], "voice_connected")
        self.assertEqual(body["api_key"], KEY)
        # The same distinct id the website identifies the pilot with.
        self.assertEqual(body["distinct_id"], str(self.user.id))
        props = body["properties"]
        self.assertEqual(props["character_id"], self.character.character_id)
        self.assertEqual(props["fleet_id"], self.fleet_.id)
        self.assertEqual(props["fleet_ids"], [self.fleet_.id])
        self.assertEqual(props["branch"], 2)
        self.assertTrue(props["admitted"])
        self.assertTrue(props["new_certificate"])
        self.assertIsNone(props["$ip"])
        self.assertTrue(props["$geoip_disable"])
        self.assertNotIn("$process_person_profile", props)

        event = VoiceAuditEvent.objects.get(
            kind=VoiceAuditEvent.KIND_CONNECTED
        )
        self.assertEqual(event.character_id, self.character.character_id)
        self.assertEqual(event.fleet_id, self.fleet_.id)
        self.assertEqual(join_events.counts()[_today()]["connected"], 1)

    @override_settings(POSTHOG_PROJECT_KEY=KEY)
    def test_never_records_the_token_or_certificate(self):
        token = connect.mint_token(self.identity_)
        with patch(CAPTURE, return_value=ok_response()) as post:
            self.redeem(token, "cert-secret-hash")
            self.redeem(token, "cert-secret-hash")  # spent
        stored = json.dumps(
            list(
                VoiceAuditEvent.objects.filter(
                    kind__in=[
                        VoiceAuditEvent.KIND_CONNECTED,
                        VoiceAuditEvent.KIND_CONNECT_FAILED,
                    ]
                ).values("detail")
            )
        )
        for text in (json.dumps(self.sent(post)), stored):
            self.assertNotIn(token, text)
            self.assertNotIn(connect.hash_token(token), text)
            self.assertNotIn("cert-secret-hash", text)

    @override_settings(POSTHOG_PROJECT_KEY=KEY)
    def test_a_spent_token_records_a_failure_with_the_reason(self):
        token = connect.mint_token(self.identity_)
        with patch(CAPTURE, return_value=ok_response()) as post:
            self.redeem(token, "cert-1")
            response = self.redeem(token, "cert-2")
        self.assertEqual(response.status_code, 404)
        failed = self.sent(post)[1]
        self.assertEqual(failed["event"], "voice_connect_failed")
        self.assertEqual(failed["properties"]["reason"], "spent_token")
        self.assertEqual(
            failed["properties"]["character_id"], self.character.character_id
        )
        row = join_events.counts()[_today()]
        self.assertEqual(row["failed"], 1)
        self.assertEqual(row["spent_token"], 1)

    def test_failure_reasons(self):
        expired = connect.mint_token(self.identity_)
        VoiceConnectToken.objects.update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        _, other = self.pilot("other", "Alliance")
        VoiceCertificate.objects.create(
            identity=self.identity(other), cert_hash="theirs"
        )
        taken = connect.mint_token(self.identity_)
        self.assertEqual(self.redeem(expired).status_code, 404)
        self.assertEqual(self.redeem(taken, "theirs").status_code, 404)
        self.assertEqual(self.redeem("never-minted").status_code, 404)
        reasons = list(
            VoiceAuditEvent.objects.filter(
                kind=VoiceAuditEvent.KIND_CONNECT_FAILED
            )
            .order_by("id")
            .values_list("detail__reason", flat=True)
        )
        self.assertEqual(
            reasons, ["expired_token", "certificate_taken", "unknown_token"]
        )
        # A taken certificate leaves the token unspent for a retry.
        self.assertEqual(self.redeem(taken).status_code, 200)

    @override_settings(POSTHOG_PROJECT_KEY=KEY)
    def test_unknown_token_and_guest_get_no_person(self):
        _, guest = self.pilot("guest", user=False)
        VoiceGrant.objects.create(
            character_id=guest.character_id,
            fleet=self.fleet_,
            source=VoiceGrant.SOURCE_IN_FLEET,
        )
        token = connect.mint_token(self.identity(guest))
        with patch(CAPTURE, return_value=ok_response()) as post:
            self.redeem(token)
            self.redeem("never-minted")
        joined, unknown = self.sent(post)
        self.assertEqual(
            joined["distinct_id"], f"voice-character:{guest.character_id}"
        )
        self.assertFalse(joined["properties"]["$process_person_profile"])
        self.assertEqual(unknown["distinct_id"], "voice-unknown-token")
        self.assertIsNone(unknown["properties"]["character_id"])
        self.assertFalse(unknown["properties"]["$process_person_profile"])

    def test_nothing_is_sent_without_a_project_key(self):
        token = connect.mint_token(self.identity_)
        with patch(CAPTURE) as post:
            self.assertEqual(self.redeem(token, "cert-1").status_code, 200)
        post.assert_not_called()
        self.assertTrue(
            VoiceAuditEvent.objects.filter(
                kind=VoiceAuditEvent.KIND_CONNECTED
            ).exists()
        )

    @override_settings(POSTHOG_PROJECT_KEY=KEY)
    def test_a_recording_failure_never_fails_the_login(self):
        token = connect.mint_token(self.identity_)
        with patch.object(
            join_events, "_record", side_effect=RuntimeError("boom")
        ), self.assertLogs("voice.join_events", "ERROR"):
            response = self.redeem(token, "cert-1")
        self.assertEqual(response.status_code, 200)

    def test_voice_status_shows_the_counts(self):
        self.redeem(connect.mint_token(self.identity_), "cert-1")
        self.redeem("never-minted")
        out = io.StringIO()
        call_command("voice_status", stdout=out)
        self.assertIn(
            f"Joins {_today()}: connected 1, failed 1 (unknown_token 1)",
            out.getvalue(),
        )


class FleetPropertiesTest(SimpleTestCase):
    def test_standing_access_is_not_a_fleet(self):
        record = {
            "preferred_branch": 1,
            "branches": {
                "1": {"fleet_id": 10, "part_of_fleet": False},
                "3": {"fleet_id": 30, "part_of_fleet": True},
            },
        }
        self.assertEqual(
            join_events.fleet_properties(record),
            {"fleet_id": 30, "fleet_ids": [30], "branch": 3},
        )

    def test_preferred_branch_wins_among_several(self):
        record = {
            "preferred_branch": 2,
            "branches": {
                "1": {"fleet_id": 10, "commander": True},
                "2": {"fleet_id": 20, "part_of_fleet": True},
            },
        }
        props = join_events.fleet_properties(record)
        self.assertEqual(props["fleet_id"], 20)
        self.assertEqual(props["fleet_ids"], [10, 20])

    def test_no_record(self):
        self.assertEqual(
            join_events.fleet_properties(None),
            {"fleet_id": None, "fleet_ids": [], "branch": None},
        )


class PostHogClientTest(SimpleTestCase):
    @override_settings(POSTHOG_PROJECT_KEY=KEY)
    def test_refused_event_is_logged_not_raised(self):
        with patch(
            CAPTURE, return_value=MagicMock(status_code=400)
        ), self.assertLogs("app.posthog", "WARNING"):
            self.assertFalse(posthog.capture("x", "1"))

    @override_settings(
        POSTHOG_PROJECT_KEY=KEY, POSTHOG_HOST="https://ph.example/"
    )
    def test_posts_to_the_capture_endpoint(self):
        with patch(CAPTURE, return_value=ok_response()) as post:
            self.assertTrue(posthog.capture("x", "1"))
        self.assertEqual(post.call_args.args[0], "https://ph.example/i/v0/e/")


def _today():
    return timezone.now().date().isoformat()
