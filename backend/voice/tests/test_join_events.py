"""Voice joins recorded server-side when a Mumble login spends a token."""

import io
import json
from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, SimpleTestCase
from django.utils import timezone

from voice import connect, join_events
from voice.models import (
    VoiceAuditEvent,
    VoiceCertificate,
    VoiceConnectToken,
    VoiceGrant,
)
from voice.tests.helpers import VoiceTestCase

SECRET = {"HTTP_X_VOICE_SECRET": "voice-test-secret"}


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
        return Client().post(
            "/api/voice/internal/redeem",
            data=json.dumps({"password": password, "cert_hash": cert_hash}),
            content_type="application/json",
            **SECRET,
        )

    def events(self, kind):
        return list(VoiceAuditEvent.objects.filter(kind=kind).order_by("id"))

    def test_a_redeem_records_voice_connected_with_character_and_fleet(self):
        token = connect.mint_token(self.identity_)
        response = self.redeem(token, "cert-1")
        self.assertEqual(response.status_code, 200)

        [event] = self.events(VoiceAuditEvent.KIND_CONNECTED)
        self.assertEqual(event.character_id, self.character.character_id)
        self.assertEqual(event.fleet_id, self.fleet_.id)
        detail = event.detail
        self.assertEqual(detail["reason"], "ok")
        self.assertEqual(detail["fleet_ids"], [self.fleet_.id])
        self.assertEqual(detail["branch"], 2)
        self.assertTrue(detail["admitted"])
        self.assertTrue(detail["new_certificate"])
        self.assertEqual(join_events.counts()[_today()]["connected"], 1)

    def test_never_records_the_token_or_certificate(self):
        token = connect.mint_token(self.identity_)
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
        self.assertNotIn(token, stored)
        self.assertNotIn(connect.hash_token(token), stored)
        self.assertNotIn("cert-secret-hash", stored)

    def test_a_spent_token_records_a_failure_with_the_reason(self):
        token = connect.mint_token(self.identity_)
        self.redeem(token, "cert-1")
        response = self.redeem(token, "cert-2")
        self.assertEqual(response.status_code, 404)
        [failed] = self.events(VoiceAuditEvent.KIND_CONNECT_FAILED)
        self.assertEqual(failed.detail["reason"], "spent_token")
        self.assertEqual(failed.character_id, self.character.character_id)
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

    def test_a_guest_and_an_unknown_token_are_recorded(self):
        _, guest = self.pilot("guest", user=False)
        VoiceGrant.objects.create(
            character_id=guest.character_id,
            fleet=self.fleet_,
            source=VoiceGrant.SOURCE_IN_FLEET,
        )
        self.redeem(connect.mint_token(self.identity(guest)))
        self.redeem("never-minted")
        [joined] = self.events(VoiceAuditEvent.KIND_CONNECTED)
        self.assertEqual(joined.character_id, guest.character_id)
        [unknown] = self.events(VoiceAuditEvent.KIND_CONNECT_FAILED)
        self.assertIsNone(unknown.character_id)
        self.assertEqual(unknown.detail["reason"], "unknown_token")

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


def _today():
    return timezone.now().date().isoformat()
