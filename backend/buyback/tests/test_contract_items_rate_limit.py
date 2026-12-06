"""The M-EXC contract ledger stops at an empty corp-contract ESI bucket."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from buyback.helpers.contracts_ledger import (
    ContractItemsRateLimited,
    fetch_contract_items,
    sync_contract_ledger_entries,
)
from buyback.models import (
    BUYBACK_CONTRACT_TYPE,
    BUYBACK_CORPORATION_ID,
    BuybackLedgerEntry,
)
from buyback.tests.helpers import ensure_type
from eveonline.client import RATE_LIMITED, EsiResponse
from eveonline.models import EveCorporation, EveCorporationContract

LEDGER = "buyback.helpers.contracts_ledger"


@patch(f"{LEDGER}.resolve_counterparties", return_value={})
class ContractItemsRateLimitTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.corp = EveCorporation.objects.create(
            corporation_id=BUYBACK_CORPORATION_ID,
            name="M-EXC",
            ticker="M-EXC",
        )
        self.eve_type = ensure_type(
            type_id=62518,
            name="Compressed Veldspar",
            group_id=462,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )
        now = timezone.now()
        for offset, contract_id in enumerate([301, 302, 303]):
            EveCorporationContract.objects.create(
                contract_id=contract_id,
                corporation=self.corp,
                type=BUYBACK_CONTRACT_TYPE,
                status="outstanding",
                assignee_id=BUYBACK_CORPORATION_ID,
                issuer_id=1,
                issuer_corporation_id=999,
                # 303 is the newest, fetched first.
                date_issued=now - timedelta(hours=3 - offset),
                price=100,
                volume=1,
                start_location_id=1040765104287,
            )

    def _items(self):
        return [
            {
                "type_id": self.eve_type.id,
                "quantity": 10,
                "record_id": 1,
                "is_included": True,
            }
        ]

    @patch(f"{LEDGER}.fetch_contract_items")
    def test_loop_stops_at_the_first_rate_limited_call(self, items, _):
        items.side_effect = [
            self._items(),
            ContractItemsRateLimited(840),
            AssertionError("called after the bucket was empty"),
        ]

        result = sync_contract_ledger_entries()

        self.assertEqual(items.call_count, 2)
        self.assertEqual(items.call_args_list[0].args, (303,))
        self.assertEqual(result["created"], 1)
        self.assertEqual(result["deferred"], 2)
        self.assertEqual(
            list(
                BuybackLedgerEntry.objects.values_list("source_id", flat=True)
            ),
            ["303:1"],
        )

    @patch(f"{LEDGER}.fetch_contract_items")
    def test_recorded_contracts_are_not_fetched_again(self, items, _):
        items.return_value = self._items()
        sync_contract_ledger_entries()
        self.assertEqual(items.call_count, 3)

        # Accepted since the last run: the rows move to the completion time.
        completed = timezone.now()
        EveCorporationContract.objects.filter(contract_id=302).update(
            status="finished", date_completed=completed
        )
        items.reset_mock()
        result = sync_contract_ledger_entries()

        items.assert_not_called()
        self.assertEqual(result["refreshed"], 1)
        self.assertEqual(
            BuybackLedgerEntry.objects.get(source_id="302:1").occurred_at,
            completed,
        )

    @patch(f"{LEDGER}.EsiClient")
    @patch(f"{LEDGER}.get_director_with_scope")
    def test_fetch_raises_on_a_rate_limited_response(
        self, director, client, _
    ):
        director.return_value = MagicMock(character_id=2118840902)
        client.return_value.get_corporation_contract_items.return_value = (
            EsiResponse(RATE_LIMITED, retry_after=840)
        )

        with self.assertRaises(ContractItemsRateLimited) as raised:
            fetch_contract_items(301)

        self.assertEqual(raised.exception.retry_after, 840)

    @patch(f"{LEDGER}.EsiClient")
    @patch(f"{LEDGER}.get_director_with_scope")
    def test_fetch_returns_empty_on_other_failures(self, director, client, _):
        director.return_value = MagicMock(character_id=2118840902)
        client.return_value.get_corporation_contract_items.return_value = (
            EsiResponse(404)
        )

        self.assertEqual(fetch_contract_items(301), [])

    @patch(f"{LEDGER}.EsiClient")
    @patch(f"{LEDGER}.get_director_with_scope")
    def test_error_limited_response_stops_the_loop(self, director, client, _):
        director.return_value = MagicMock(character_id=2118840902)
        items = client.return_value.get_corporation_contract_items
        items.return_value = EsiResponse(420, retry_after=60)

        result = sync_contract_ledger_entries()

        items.assert_called_once()
        self.assertEqual(result["deferred"], 3)
        self.assertFalse(BuybackLedgerEntry.objects.exists())

    @patch(f"{LEDGER}.fetch_contract_items")
    def test_contract_with_an_unloaded_type_is_retried(self, items, _):
        # 99999 is not stored and live ESI is off, so it cannot load.
        partial = self._items() + [
            {
                "type_id": 99999,
                "quantity": 3,
                "record_id": 2,
                "is_included": True,
            }
        ]
        items.return_value = partial
        with self.assertLogs(LEDGER, "WARNING"):
            result = sync_contract_ledger_entries(contract_ids=[303])

        self.assertEqual(result["created"], 0)
        self.assertFalse(BuybackLedgerEntry.objects.exists())

        # The next 10-minute run does not ask ESI again for it.
        items.reset_mock()
        result = sync_contract_ledger_entries(contract_ids=[303])
        items.assert_not_called()
        self.assertEqual(result["held"], 1)

        # An hour on, the type has loaded: the contract is fetched again
        # and every line is recorded.
        cache.clear()
        ensure_type(
            type_id=99999,
            name="Late Type",
            group_id=462,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )
        items.reset_mock()
        result = sync_contract_ledger_entries(contract_ids=[303])

        items.assert_called_once_with(303)
        self.assertEqual(result["created"], 2)
        self.assertEqual(
            set(
                BuybackLedgerEntry.objects.values_list("source_id", flat=True)
            ),
            {"303:1", "303:2"},
        )

    @patch(f"{LEDGER}.refresh_recorded_contract_rows")
    @patch(f"{LEDGER}.fetch_contract_items")
    def test_unchanged_recorded_contracts_are_not_updated(
        self, items, refresh, _
    ):
        items.return_value = self._items()
        sync_contract_ledger_entries()
        items.reset_mock()

        EveCorporationContract.objects.filter(contract_id=302).update(
            status="finished", date_completed=timezone.now()
        )
        # Savepoint, the contracts, every recorded row at once, release.
        # No per-contract lookup, and only 302 (accepted) is refreshed.
        with self.assertNumQueries(4):
            sync_contract_ledger_entries()

        items.assert_not_called()
        refresh.assert_called_once()
        self.assertEqual(refresh.call_args.args[0].contract_id, 302)
