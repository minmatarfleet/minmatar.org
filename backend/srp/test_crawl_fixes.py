"""SRP fixes from the December 2026 form crawl (#3450).

ESI failing while resolving a killmail says so instead of "Unexpected error
processing killmail" (FLT-8), and the decision mail formats the amount
(FLT-9).
"""

from types import SimpleNamespace
from unittest.mock import patch

from django.test import Client, SimpleTestCase

from app.test import TestCase
from eveonline.client import EsiResponse
from srp.helpers import (
    KILLMAIL_UNAVAILABLE,
    InvalidKillmailLink,
    KillmailServiceUnavailable,
    get_killmail_details,
    make_reimbursement_evemail,
)

KM_LINK = (
    "https://esi.evetech.net/killmails/126008813/"
    "9c92aa157f138da9b5a64abbd8225893f1b8b5f0/"
)


class KillmailEsiErrorTests(TestCase):
    @patch("srp.helpers.EsiClient")
    def test_esi_outage_is_service_unavailable(self, esi_mock):
        esi_mock.return_value.get_character_killmail.return_value = (
            EsiResponse(response_code=502)
        )
        with self.assertRaises(KillmailServiceUnavailable):
            get_killmail_details(KM_LINK, self.user)

    @patch("srp.helpers.EsiClient")
    def test_network_error_is_service_unavailable(self, esi_mock):
        esi_mock.return_value.get_character_killmail.side_effect = (
            ConnectionError("connection refused")
        )
        with self.assertRaises(KillmailServiceUnavailable):
            get_killmail_details(KM_LINK, self.user)

    @patch("srp.helpers.EsiClient")
    def test_unknown_killmail_is_an_invalid_link(self, esi_mock):
        esi_mock.return_value.get_character_killmail.return_value = (
            EsiResponse(response_code=422)
        )
        with self.assertRaises(InvalidKillmailLink):
            get_killmail_details(KM_LINK, self.user)

    @patch(
        "srp.endpoints.resolve.post_resolve_killmail.require_current_srp_onboarding",
        return_value=None,
    )
    @patch(
        "srp.endpoints.resolve.post_resolve_killmail.require_feature",
        return_value=None,
    )
    @patch("srp.helpers.EsiClient")
    def test_resolve_endpoint_says_esi_did_not_answer(self, esi_mock, *_):
        esi_mock.return_value.get_character_killmail.return_value = (
            EsiResponse(response_code=503)
        )
        response = Client().post(
            "/api/srp/resolve-killmail",
            {"external_killmail_link": KM_LINK},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(503, response.status_code)
        self.assertEqual(KILLMAIL_UNAVAILABLE, response.json()["detail"])


class DecisionMailTests(SimpleTestCase):
    def test_approved_mail_formats_the_amount(self):
        reimbursement = SimpleNamespace(
            fleet=None,
            ship_name="Hurricane",
            status="approved",
            amount=2_000_000_000,
            primary_character_id=1,
        )
        mail = make_reimbursement_evemail(reimbursement)
        self.assertIn("reimbursed 2,000,000,000 ISK", mail["body"])
