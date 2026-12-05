"""Per-person buyback facts for a corporation's Members tab (#3266)."""

from datetime import datetime, timedelta, timezone as dt_timezone

from django.contrib.auth.models import User
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from buyback.helpers.member_activity import buyback_facts
from buyback.models import (
    BUYBACK_CONTRACT_TYPE,
    BUYBACK_CORPORATION_ID,
    BuybackLedgerEntry,
)
from eveonline.models import (
    EveCharacter,
    EveCorporation,
    EveCorporationContract,
)
from eveonline.tests.helpers.test_corporation_public_summary import (
    _disconnect_external_signals,
)

NOW = datetime(2026, 9, 21, 12, 0, tzinfo=dt_timezone.utc)


class BuybackFactsTestCase(TestCase):
    def setUp(self):
        _disconnect_external_signals()
        super().setUp()
        self.mexc = EveCorporation.objects.create(
            corporation_id=BUYBACK_CORPORATION_ID, name="M-EXC", ticker="M-EXC"
        )
        ore = EveGroup.objects.create(
            id=462,
            name="Veldspar",
            published=True,
            eve_category=EveCategory.objects.create(
                id=25, name="Asteroid", published=True
            ),
        )
        pi = EveGroup.objects.create(
            id=1042,
            name="Basic Commodities",
            published=True,
            eve_category=EveCategory.objects.create(
                id=43, name="Planetary Commodities", published=True
            ),
        )
        EveType.objects.create(
            id=1230, name="Veldspar", volume=0.1, eve_group=ore, published=True
        )
        self.compressed = EveType.objects.create(
            id=62516,
            name="Compressed Veldspar",
            volume=0.001,
            eve_group=ore,
            published=True,
        )
        self.mystery = EveType.objects.create(
            id=99999,
            name="Compressed Unobtainium",
            volume=0.001,
            eve_group=ore,
            published=True,
        )
        self.water = EveType.objects.create(
            id=3645, name="Water", volume=0.38, eve_group=pi, published=True
        )
        user = User.objects.create_user(username="seller")
        self.main = EveCharacter.objects.create(
            character_id=801, character_name="Main", user=user
        )
        self.alt = EveCharacter.objects.create(
            character_id=802, character_name="Alt", user=user
        )

    def _contract(self, contract_id, issuer, price, days_ago, **fields):
        defaults = {
            "corporation": self.mexc,
            "type": BUYBACK_CONTRACT_TYPE,
            "status": "finished",
            "issuer_id": issuer,
            "assignee_id": BUYBACK_CORPORATION_ID,
            "price": price,
            "date_issued": NOW - timedelta(days=days_ago + 1),
            "date_completed": NOW - timedelta(days=days_ago),
        }
        defaults.update(fields)
        return EveCorporationContract.objects.create(
            contract_id=contract_id, **defaults
        )

    def _line(self, contract_id, eve_type, quantity, days_ago):
        # Like contracts_ledger: an in_contract line's counterparty is the
        # contract's issuer.
        issuer = EveCorporationContract.objects.get(
            contract_id=contract_id
        ).issuer_id
        BuybackLedgerEntry.objects.create(
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            counterparty_id=issuer,
            eve_type=eve_type,
            quantity=quantity,
            occurred_at=NOW - timedelta(days=days_ago),
            source_id=f"{contract_id}:{eve_type.id}",
        )

    def test_finished_contracts_fold_alts(self):
        self._contract(1, 801, 30_000_000, 4)
        self._line(1, self.compressed, 1000, 4)
        self._contract(2, 802, 20_000_000, 20)
        self._line(2, self.water, 500, 20)
        facts = buyback_facts([self.main, self.alt], now=NOW)
        self.assertEqual(2, facts[801]["buyback_contracts_90d"])
        self.assertEqual(50_000_000, facts[801]["buyback_isk_90d"])
        # 1,000 Compressed Veldspar at Veldspar's 0.1 m³; PI adds none.
        self.assertEqual(100.0, facts[801]["buyback_m3_90d"])
        self.assertEqual(30_000_000, facts[801]["weekly_buyback_isk"][-1])
        self.assertEqual(facts[801], facts[802])

    def test_outstanding_and_other_assignee_contracts_do_not_count(self):
        self._contract(1, 801, 30_000_000, 4, status="outstanding")
        self._contract(2, 801, 30_000_000, 4, assignee_id=12345)
        self.assertEqual(
            0,
            buyback_facts([self.main], now=NOW)[801]["buyback_contracts_90d"],
        )

    def test_contract_from_unlisted_issuer_is_ignored(self):
        self._contract(1, 777, 30_000_000, 4, for_corporation=True)
        facts = buyback_facts([self.main], now=NOW)[801]
        self.assertEqual(0, facts["buyback_isk_90d"])
        self.assertIsNone(facts["last_buyback_at"])

    def test_missing_compressed_base_keeps_isk(self):
        self._contract(1, 801, 30_000_000, 4)
        self._line(1, self.mystery, 1000, 4)
        facts = buyback_facts([self.main], now=NOW)[801]
        self.assertEqual(30_000_000, facts["buyback_isk_90d"])
        self.assertEqual(0.0, facts["buyback_m3_90d"])

    def test_old_contract_sets_only_last_buyback(self):
        self._contract(1, 801, 30_000_000, 100)
        facts = buyback_facts([self.main], now=NOW)[801]
        self.assertEqual(0, facts["buyback_contracts_90d"])
        self.assertEqual([0] * 13, facts["weekly_buyback_isk"])
        self.assertIsNotNone(facts["last_buyback_at"])
