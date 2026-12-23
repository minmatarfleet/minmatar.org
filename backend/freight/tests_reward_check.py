"""Each freight contract's reward against the calculator's quote (#3368)."""

import math
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection
from django.test import Client, SimpleTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.testing import auth_headers
from eveonline.models import EveCorporation
from freight.helpers.freeform import (
    ALL_ROUTES,
    QuoteOptions,
    quote,
    standard_and_express_quotes,
)
from freight.helpers.pricing import millions_to_isk
from freight.helpers.reward_check import (
    ABOVE,
    CORRECT,
    UNCHECKED,
    UNDERPAID,
    check_new_contracts,
    verdict,
)
from freight.models import (
    FREIGHT_CONTRACT_TYPE,
    FREIGHT_CORPORATION_ID,
    EveFreightRoute,
    FreightContract,
    FreightContractCheck,
    FreightPricingSettings,
    FreightServiceCorporation,
)
from freight.tests_contract_queue import make_hauler
from freight.tests_freeform import (
    AMAMAKE,
    ASSAH,
    B,
    FULL,
    HUOLA,
    JITA,
    JITA_44,
    OLETTIERS,
    FreeformBase,
)
from groups.helpers.feature_access import clear_feature_cache

CONTRACTS_URL = "/api/freight/contracts"
HISTORY_URL = "/api/freight/contracts/history"
RATTINI = 98000001


class VerdictTests(FreeformBase):
    def test_tolerance_on_both_sides(self):
        check = FreightContractCheck(contract_id=1, expected_reward=100_000)
        for reward, expected in (
            (100_000, CORRECT),
            (99_000, CORRECT),
            (98_999, UNDERPAID),
            (101_000, CORRECT),
            (101_001, ABOVE),
            (0, UNDERPAID),
        ):
            with self.subTest(reward=reward):
                self.assertEqual(verdict(reward, check), expected)

    def test_no_quote_is_unchecked(self):
        self.assertEqual(verdict(1, None), UNCHECKED)
        failed = FreightContractCheck(contract_id=1, error_code="no_path")
        self.assertEqual(verdict(1, failed), UNCHECKED)


class RewardCheckBase(FreeformBase):
    def setUp(self):
        super().setUp()
        self.only_bank(JITA, OLETTIERS, AMAMAKE, HUOLA, ASSAH)
        self.corp = EveCorporation.objects.create(
            corporation_id=FREIGHT_CORPORATION_ID,
            name="Freight Corp",
            ticker="FRT",
        )
        self.now = timezone.now()

    def contract(self, contract_id, start, end, **kw):
        fields = {
            "status": "outstanding",
            "title": "",
            "issuer_id": 99999,
            "volume": FULL,
            "collateral": 0,
            "reward": 1,
            "date_issued": self.now - timedelta(minutes=10),
        }
        fields.update(kw)
        return FreightContract.objects.create(
            contract_id=contract_id,
            corporation=self.corp,
            type=FREIGHT_CONTRACT_TYPE,
            assignee_id=FREIGHT_CORPORATION_ID,
            start_location_id=start,
            end_location_id=end,
            **fields,
        )

    def stored(self, contract_id) -> FreightContractCheck:
        return FreightContractCheck.objects.get(contract_id=contract_id)


class CheckNewContractsTests(RewardCheckBase):
    def test_freeform_lane_matches_the_calculator(self):
        expected = quote(JITA_44, self.amamake.location_id, FULL, B, None)
        self.contract(
            1, JITA_44, self.amamake.location_id, collateral=B, reward=1
        )
        self.assertEqual(check_new_contracts(), 1)
        check = self.stored(1)
        self.assertEqual(check.kind, "freeform")
        self.assertEqual(check.expected_reward, expected.reward)
        self.assertEqual(check.error_code, "")

    def test_standard_route_when_cheaper_and_freeform_when_cheaper(self):
        route = EveFreightRoute.objects.create(
            origin_location=self.jita,
            destination_location=self.amamake,
            isk_per_m3=100,
            collateral_modifier=0.01,
        )
        self.contract(1, JITA_44, self.amamake.location_id, volume=300_000)
        check_new_contracts()
        self.assertEqual(self.stored(1).kind, "core")
        self.assertEqual(self.stored(1).expected_reward, 30_000_000)

        route.isk_per_m3 = 600
        route.save()
        self.contract(2, JITA_44, self.amamake.location_id)
        check_new_contracts()
        self.assertEqual(self.stored(2).kind, "freeform")

    def test_alliance_logistics_is_quoted_at_cost(self):
        rattini = FreightServiceCorporation.objects.create(
            corporation_id=RATTINI, name="Rattini Tribe", ticker="RAT"
        )
        huola, assah = self.huola.location_id, self.assah.location_id
        at_cost = quote(
            huola, assah, FULL, 3 * B, None, QuoteOptions(corporation=rattini)
        )
        standard = quote(huola, assah, FULL, 3 * B, None)
        self.assertLess(at_cost.reward, standard.reward)
        self.contract(
            1,
            huola,
            assah,
            collateral=3 * B,
            for_corporation=True,
            issuer_corporation_id=RATTINI,
        )
        # Issued for a corporation that isn't listed: standard service.
        self.contract(
            2,
            huola,
            assah,
            collateral=3 * B,
            for_corporation=True,
            issuer_corporation_id=12345,
        )
        check_new_contracts()
        self.assertEqual(self.stored(1).expected_reward, at_cost.reward)
        self.assertEqual(self.stored(2).expected_reward, standard.reward)

    def test_express_tag_is_compared_with_the_express_quote(self):
        fee = millions_to_isk(
            FreightPricingSettings.load().express_fee_millions
        )
        plain = quote(JITA_44, self.amamake.location_id, FULL, 0, None)
        self.contract(
            1,
            JITA_44,
            self.amamake.location_id,
            title="EXPRESS",
            reward=plain.reward + fee,
        )
        # Tagged EXPRESS without the fee in the reward: underpaid, though
        # contract_kind calls it standard.
        self.contract(
            2,
            JITA_44,
            self.amamake.location_id,
            title="EXPRESS",
            reward=plain.reward,
        )
        check_new_contracts()
        for contract_id in (1, 2):
            self.assertEqual(
                self.stored(contract_id).expected_reward, plain.reward + fee
            )
        self.assertEqual(verdict(plain.reward + fee, self.stored(1)), CORRECT)
        self.assertEqual(verdict(plain.reward, self.stored(2)), UNDERPAID)

    def test_express_is_told_by_the_price_without_the_tag(self):
        fee = millions_to_isk(
            FreightPricingSettings.load().express_fee_millions
        )
        plain = quote(JITA_44, self.amamake.location_id, FULL, 0, None)
        express = plain.reward + fee
        # 1: the Express price, no tag. 2: just inside the 1% tolerance.
        # 3: a standard contract paid a little over. 4: one ISK below the
        # tolerance: not Express, so judged against the standard quote.
        for contract_id, reward in (
            (1, express),
            (2, int(express * 0.995)),
            (3, int(plain.reward * 1.05)),
            (4, math.ceil(express * 0.99) - 1),
        ):
            self.contract(
                contract_id, JITA_44, self.amamake.location_id, reward=reward
            )
        check_new_contracts()
        for contract_id, is_express, expected, judged in (
            (1, True, express, CORRECT),
            (2, True, express, CORRECT),
            (3, False, plain.reward, ABOVE),
            (4, False, plain.reward, None),
        ):
            with self.subTest(contract_id=contract_id):
                check = self.stored(contract_id)
                self.assertEqual(check.express, is_express)
                self.assertEqual(check.expected_reward, expected)
                reward = FreightContract.objects.get(
                    contract_id=contract_id
                ).reward
                if judged is not None:
                    self.assertEqual(verdict(reward, check), judged)

    def test_no_express_fee_means_no_express_by_price(self):
        settings = FreightPricingSettings.load()
        settings.express_fee_millions = 0
        settings.save()
        plain = quote(JITA_44, self.amamake.location_id, FULL, 0, None)
        self.contract(
            1, JITA_44, self.amamake.location_id, reward=plain.reward
        )
        check_new_contracts()
        check = self.stored(1)
        self.assertFalse(check.express)
        self.assertEqual(check.expected_reward, plain.reward)

    def test_alliance_logistics_express_is_told_by_the_price(self):
        rattini = FreightServiceCorporation.objects.create(
            corporation_id=RATTINI, name="Rattini Tribe", ticker="RAT"
        )
        fee = millions_to_isk(
            FreightPricingSettings.load().express_fee_millions
        )
        at_cost = quote(
            JITA_44,
            self.amamake.location_id,
            FULL,
            0,
            None,
            QuoteOptions(corporation=rattini),
        )
        self.contract(
            1,
            JITA_44,
            self.amamake.location_id,
            reward=at_cost.reward + fee,
            for_corporation=True,
            issuer_corporation_id=RATTINI,
        )
        check_new_contracts()
        check = self.stored(1)
        self.assertTrue(check.express)
        self.assertEqual(check.expected_reward, at_cost.reward + fee)

    def test_shadow_route_is_seen_for_an_issuer_off_the_site(self):
        EveFreightRoute.objects.create(
            origin_location=self.jita,
            destination_location=self.amamake,
            isk_per_m3=10,
            collateral_modifier=0.01,
            shadow_contracts=True,
        )
        hidden = quote(JITA_44, self.amamake.location_id, 1000, 0, None)
        self.assertEqual(hidden.kind, "freeform")
        every = quote(JITA_44, self.amamake.location_id, 1000, 0, ALL_ROUTES)
        self.assertEqual(every.kind, "core")

        self.contract(1, JITA_44, self.amamake.location_id, volume=1000)
        check_new_contracts()
        self.assertEqual(self.stored(1).kind, "core")
        self.assertEqual(self.stored(1).expected_reward, every.reward)

    def test_unquotable_contract_keeps_the_reason(self):
        self.contract(1, JITA_44, self.amamake.location_id, volume=10**7)
        self.contract(2, 123, self.amamake.location_id)
        self.contract(3, JITA_44, None)
        check_new_contracts()
        self.assertEqual(self.stored(1).error_code, "too_large")
        self.assertEqual(self.stored(2).error_code, "unknown_location")
        self.assertEqual(self.stored(3).error_code, "unknown_location")
        for contract_id in (1, 2, 3):
            self.assertIsNone(self.stored(contract_id).expected_reward)

    def test_stored_quote_survives_a_settings_change(self):
        self.contract(1, JITA_44, self.amamake.location_id)
        check_new_contracts()
        before = self.stored(1).expected_reward
        settings = FreightPricingSettings.load()
        settings.hauler_pay_millions += 500
        settings.save()
        self.assertEqual(check_new_contracts(), 0)
        self.assertEqual(self.stored(1).expected_reward, before)

    def test_old_contracts_are_not_backfilled(self):
        self.contract(
            1,
            JITA_44,
            self.amamake.location_id,
            date_issued=self.now - timedelta(days=3),
        )
        self.assertEqual(check_new_contracts(), 0)
        self.assertFalse(FreightContractCheck.objects.exists())

    def test_a_failing_quote_does_not_stop_the_batch(self):
        self.contract(1, JITA_44, self.amamake.location_id)
        self.contract(2, JITA_44, self.amamake.location_id)
        real = standard_and_express_quotes
        calls = []

        def flaky(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("boom")
            return real(*args, **kwargs)

        with patch(
            "freight.helpers.reward_check.standard_and_express_quotes",
            side_effect=flaky,
        ):
            with self.assertLogs("freight.helpers.reward_check", "ERROR"):
                self.assertEqual(check_new_contracts(), 1)
        self.assertEqual(FreightContractCheck.objects.count(), 1)

    def test_the_sync_task_checks_without_discord_alerts(self):
        # pylint: disable-next=import-outside-toplevel
        from freight.tasks import announce_new_freight_contracts

        self.contract(1, JITA_44, self.amamake.location_id)
        self.assertEqual(announce_new_freight_contracts(), 0)
        self.assertTrue(FreightContractCheck.objects.filter(pk=1).exists())


class RewardCheckApiTests(RewardCheckBase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        public_data = patch("eveonline.signals.update_character_public_data")
        public_data.start()
        self.addCleanup(public_data.stop)
        # An earlier test's feature cache could expire between the warm-up
        # and the counted request: start each test with an empty one.
        clear_feature_cache()
        self.addCleanup(clear_feature_cache)
        self.hauler = User.objects.create(username="hauler")
        make_hauler(self.hauler)
        expected = quote(JITA_44, self.amamake.location_id, FULL, 0, None)
        self.expected = expected.reward
        amamake = self.amamake.location_id
        self.contract(1, JITA_44, amamake, reward=self.expected)
        self.contract(2, JITA_44, amamake, reward=self.expected // 2)
        self.contract(3, JITA_44, amamake, reward=self.expected * 2)
        self.contract(4, JITA_44, amamake, volume=10**7)
        check_new_contracts()
        # Seen before the check existed: no row at all.
        self.contract(5, JITA_44, amamake, date_issued=self.now - timedelta(3))

    def rows(self, url=CONTRACTS_URL, **headers):
        response = self.client.get(url, **headers)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        rows = body["items"] if url == HISTORY_URL else body
        return {row["contract_id"]: row for row in rows}

    def test_haulers_see_the_check(self):
        rows = self.rows(**auth_headers(self.hauler))
        self.assertEqual(
            {cid: row["reward_check"] for cid, row in rows.items()},
            {
                1: CORRECT,
                2: UNDERPAID,
                3: ABOVE,
                4: UNCHECKED,
                5: UNCHECKED,
            },
        )
        self.assertEqual(rows[2]["expected_reward"], self.expected)
        self.assertIsNone(rows[4]["expected_reward"])
        self.assertIsNone(rows[5]["expected_reward"])

    def test_history_carries_the_check(self):
        FreightContract.objects.filter(contract_id=2).update(
            status="finished", date_completed=self.now
        )
        rows = self.rows(HISTORY_URL, **auth_headers(self.hauler))
        self.assertEqual(rows[2]["reward_check"], UNDERPAID)
        rows = self.rows(HISTORY_URL)
        self.assertIsNone(rows[2]["reward_check"])
        self.assertIsNone(rows[2]["expected_reward"])

    def test_managers_and_superusers_see_it(self):
        manager = User.objects.create(username="manager")
        with patch(
            "freight.helpers.permissions.can_use_feature",
            side_effect=lambda user, code: code == "freight.manage",
        ):
            rows = self.rows(**auth_headers(manager))
        self.assertEqual(rows[2]["reward_check"], UNDERPAID)
        self.make_superuser()
        rows = self.rows(**auth_headers(self.user))
        self.assertEqual(rows[2]["reward_check"], UNDERPAID)

    def test_others_get_null_fields(self):
        requester = User.objects.create(username="requester")
        FreightContract.objects.filter(contract_id=2).update(issuer_id=81001)
        # pylint: disable-next=import-outside-toplevel
        from eveonline.models import EveCharacter

        EveCharacter.objects.create(
            character_id=81001, character_name="Main", user=requester
        )
        rows = self.rows(**auth_headers(requester))
        self.assertEqual(list(rows), [2])
        self.assertIsNone(rows[2]["reward_check"])
        self.assertIsNone(rows[2]["expected_reward"])

        FreightContract.objects.filter(contract_id=2).update(
            status="finished", date_completed=self.now
        )
        for headers in ({}, auth_headers(self.user)):
            rows = self.rows(HISTORY_URL, **headers)
            self.assertIsNone(rows[2]["reward_check"])

    def test_query_count_does_not_grow_with_the_list(self):
        headers = auth_headers(self.hauler)
        self.rows(**headers)  # warm the feature cache
        with CaptureQueriesContext(connection) as few:
            self.rows(**headers)
        for contract_id in range(10, 30):
            self.contract(contract_id, JITA_44, self.amamake.location_id)
        check_new_contracts()
        with CaptureQueriesContext(connection) as many:
            self.rows(**headers)
        self.assertEqual(len(many), len(few))


class AnnounceTaskTestCase(SimpleTestCase):
    def test_a_failed_check_still_posts_to_discord(self):
        # pylint: disable=import-outside-toplevel
        from freight import tasks

        with patch.object(
            tasks, "check_new_contracts", side_effect=RuntimeError("boom")
        ), patch.object(
            tasks, "announce_new_contracts", return_value=2
        ) as announce, self.assertLogs(
            "freight.tasks", "ERROR"
        ):
            self.assertEqual(tasks.announce_new_freight_contracts.run(), 2)
        announce.assert_called_once()
