"""A character's wallet and market orders: the ``wallet`` and ``orders``
character sync sections."""

from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from eveonline import character_sync
from eveonline.client import SUCCESS, EsiClient, EsiResponse
from eveonline.helpers.characters import wallet
from eveonline.tests.fake_esi_http import FakeEsi, make_response
from eveonline.models import (
    EveCharacter,
    EveCharacterMarketOrder,
    EveCharacterWallet,
    EveCharacterWalletJournalEntry,
    EveCharacterWalletTransaction,
)

JOURNAL = [
    {
        "id": 9001,
        "date": "2026-12-19T10:00:00Z",
        "ref_type": "player_donation",
        "amount": 1500000.5,
        "balance": 9000000.0,
        "description": "Alt sent ISK",
        "first_party_id": 2,
        "second_party_id": 101,
    },
    {
        "id": 9002,
        "date": "2026-12-19T11:00:00Z",
        "ref_type": "market_transaction",
        "amount": -250.0,
        "balance": 8999750.0,
        "description": "Bought",
        "context_id": 777,
        "context_id_type": "market_transaction_id",
        "tax": 3.25,
    },
]

TRANSACTIONS = [
    {
        "transaction_id": 777,
        "date": "2026-12-19T11:00:00Z",
        "type_id": 34,
        "quantity": 50,
        "unit_price": 5.0,
        "client_id": 3,
        "location_id": 60003760,
        "is_buy": True,
        "is_personal": True,
        "journal_ref_id": 9002,
    }
]


def open_order(order_id, **fields):
    return {
        "order_id": order_id,
        "type_id": 587,
        "region_id": 10000030,
        "location_id": 60004588,
        "range": "region",
        "price": 1000000.0,
        "volume_total": 10,
        "volume_remain": 4,
        "issued": "2026-12-18T09:00:00Z",
        "duration": 90,
        "is_corporation": False,
        **fields,
    }


@mock.patch("eveonline.helpers.characters.wallet.EsiClient")
class WalletSyncTestCase(TestCase):
    def setUp(self):
        self.character = EveCharacter.objects.create(
            character_id=101, character_name="Pilot"
        )

    def answer(self, client, balance=12345.67, journal=None, txns=None):
        esi = client.return_value
        esi.get_character_wallet_balance.return_value = EsiResponse(
            response_code=0, data=balance
        )
        esi.get_character_wallet_journal.return_value = EsiResponse(
            response_code=0, data=JOURNAL if journal is None else journal
        )
        esi.get_character_wallet_transactions.return_value = EsiResponse(
            response_code=0, data=TRANSACTIONS if txns is None else txns
        )

    def test_stores_balance_journal_and_transactions(self, client):
        self.answer(client)
        written = wallet.update_character_wallet(101)

        self.assertEqual(
            {"balance": 1, "journal": 2, "transactions": 1}, written
        )
        self.assertEqual(
            Decimal("12345.67"),
            EveCharacterWallet.objects.get(character=self.character).balance,
        )
        entry = EveCharacterWalletJournalEntry.objects.get(ref_id=9002)
        self.assertEqual(Decimal("-250.00"), entry.amount)
        self.assertEqual(Decimal("3.25"), entry.tax)
        self.assertEqual(777, entry.context_id)
        txn = EveCharacterWalletTransaction.objects.get()
        self.assertEqual(
            (34, 50, True), (txn.type_id, txn.quantity, txn.is_buy)
        )
        self.assertEqual(Decimal("5.00"), txn.unit_price)

    def test_a_second_sync_adds_only_new_rows(self, client):
        self.answer(client)
        wallet.update_character_wallet(101)
        newer = {**JOURNAL[0], "id": 9003, "date": "2026-12-20T08:00:00Z"}
        self.answer(client, balance=1.0, journal=[*JOURNAL, newer])

        written = wallet.update_character_wallet(101)

        self.assertEqual(1, written["journal"])
        self.assertEqual(0, written["transactions"])
        self.assertEqual(3, EveCharacterWalletJournalEntry.objects.count())
        self.assertEqual(
            Decimal("1.00"), EveCharacterWallet.objects.get().balance
        )

    def test_a_row_repeated_across_pages_is_stored_once(self, client):
        self.answer(client, journal=[*JOURNAL, JOURNAL[0]])
        written = wallet.update_character_wallet(101)
        self.assertEqual(2, written["journal"])
        self.assertEqual(2, EveCharacterWalletJournalEntry.objects.count())

    def test_the_same_journal_row_is_kept_for_each_character(self, client):
        EveCharacter.objects.create(character_id=102, character_name="Alt")
        self.answer(client)
        wallet.update_character_wallet(101)
        wallet.update_character_wallet(102)
        self.assertEqual(
            2,
            EveCharacterWalletJournalEntry.objects.filter(ref_id=9001).count(),
        )

    def test_a_failed_read_keeps_what_is_stored_and_stops(self, client):
        self.answer(client)
        wallet.update_character_wallet(101)
        esi = client.return_value
        esi.reset_mock()
        esi.get_character_wallet_balance.return_value = EsiResponse(
            response_code=420
        )

        written = wallet.update_character_wallet(101)

        self.assertEqual({}, written)
        esi.get_character_wallet_journal.assert_not_called()
        esi.get_character_wallet_transactions.assert_not_called()
        self.assertEqual(
            Decimal("12345.67"), EveCharacterWallet.objects.get().balance
        )
        self.assertEqual(2, EveCharacterWalletJournalEntry.objects.count())

    def test_a_failed_journal_read_skips_transactions(self, client):
        self.answer(client)
        esi = client.return_value
        esi.get_character_wallet_journal.return_value = EsiResponse(
            response_code=502
        )

        self.assertEqual({"balance": 1}, wallet.update_character_wallet(101))
        esi.get_character_wallet_transactions.assert_not_called()

    def test_suspended_character_is_skipped(self, client):
        EveCharacter.objects.filter(pk=self.character.pk).update(
            esi_suspended=True
        )
        self.assertEqual({}, wallet.update_character_wallet(101))
        client.assert_not_called()


@mock.patch("eveonline.helpers.characters.wallet.EsiClient")
class OrderSyncTestCase(TestCase):
    def setUp(self):
        self.character = EveCharacter.objects.create(
            character_id=101, character_name="Pilot"
        )

    def answer(self, client, open_orders, history, history_code=0):
        esi = client.return_value
        esi.get_character_orders.return_value = EsiResponse(
            response_code=0, data=open_orders
        )
        esi.get_character_order_history.return_value = EsiResponse(
            response_code=history_code, data=history
        )

    def states(self):
        return dict(
            EveCharacterMarketOrder.objects.values_list("order_id", "state")
        )

    def test_stores_open_orders_and_history(self, client):
        self.answer(
            client,
            [open_order(1, is_buy_order=True, escrow=400.0, min_volume=1)],
            [open_order(2, state="cancelled"), open_order(3, state="expired")],
        )

        written = wallet.update_character_orders(101)

        self.assertEqual({"open": 1, "history": 2, "closed": 0}, written)
        self.assertEqual(
            {1: "open", 2: "cancelled", 3: "expired"}, self.states()
        )
        order = EveCharacterMarketOrder.objects.get(order_id=1)
        self.assertTrue(order.is_buy_order)
        self.assertEqual(Decimal("400.00"), order.escrow)

    def test_an_order_moves_from_open_to_history(self, client):
        self.answer(client, [open_order(1)], [])
        wallet.update_character_orders(101)
        self.answer(
            client, [], [open_order(1, volume_remain=0, state="expired")]
        )

        wallet.update_character_orders(101)

        order = EveCharacterMarketOrder.objects.get(order_id=1)
        self.assertEqual(("expired", 0), (order.state, order.volume_remain))
        self.assertEqual(1, EveCharacterMarketOrder.objects.count())

    def test_an_order_gone_from_both_lists_is_closed(self, client):
        self.answer(client, [open_order(1), open_order(2)], [])
        wallet.update_character_orders(101)
        self.answer(client, [open_order(2, volume_remain=1)], [])

        written = wallet.update_character_orders(101)

        self.assertEqual(1, written["closed"])
        self.assertEqual({1: "closed", 2: "open"}, self.states())

    def test_unchanged_history_is_not_rewritten(self, client):
        history = [open_order(2, state="cancelled")]
        self.answer(client, [open_order(1)], history)
        wallet.update_character_orders(101)

        written = wallet.update_character_orders(101)

        self.assertEqual({"open": 1, "history": 0, "closed": 0}, written)
        self.assertEqual({1: "open", 2: "cancelled"}, self.states())

    def test_failed_open_orders_read_changes_nothing(self, client):
        self.answer(client, [open_order(1)], [])
        wallet.update_character_orders(101)
        client.return_value.get_character_orders.return_value = EsiResponse(
            response_code=502
        )

        self.assertEqual({}, wallet.update_character_orders(101))
        self.assertEqual({1: "open"}, self.states())

    def test_failed_history_still_stores_open_orders(self, client):
        self.answer(client, [open_order(1)], None, history_code=502)
        written = wallet.update_character_orders(101)
        self.assertEqual({"open": 1, "history": 0, "closed": 0}, written)


class WalletSectionsTestCase(TestCase):
    def test_sections_need_the_character_scopes(self):
        sections = character_sync.SECTIONS_BY_NAME
        self.assertEqual(
            (("esi-wallet.read_character_wallet.v1",),),
            sections[character_sync.WALLET].scopes,
        )
        self.assertEqual(
            (("esi-markets.read_character_orders.v1",),),
            sections[character_sync.ORDERS].scopes,
        )

    def test_a_forced_run_of_every_section_keeps_their_interval(self):
        character = EveCharacter.objects.create(
            character_id=101, character_name="Pilot"
        )
        ran = []
        sections = tuple(
            character_sync.Section(
                s.name,
                (),
                lambda _c, name=s.name: ran.append(name),
                s.interval,
                s.weight,
                s.keep_interval_when_forced,
            )
            for s in character_sync.SECTIONS
        )
        with mock.patch.object(character_sync, "SECTIONS", sections):
            character_sync.run_character_sync(character, force=True)
            self.assertIn(character_sync.WALLET, ran)
            ran.clear()
            # fanout's next 4-hourly forced run
            character_sync.run_character_sync(character, force=True)
            self.assertIn(character_sync.SKILLS, ran)
            self.assertNotIn(character_sync.WALLET, ran)
            self.assertNotIn(character_sync.ORDERS, ran)
            # Naming the section still forces it.
            character_sync.run_character_sync(
                character, sections=[character_sync.WALLET], force=True
            )
            self.assertIn(character_sync.WALLET, ran)

    @mock.patch.object(character_sync, "update_character_orders")
    @mock.patch.object(character_sync, "update_character_wallet")
    def test_sections_run_their_helpers(self, wallet_sync, orders_sync):
        character = EveCharacter(character_id=101)
        character_sync.SECTIONS_BY_NAME[character_sync.WALLET].run(character)
        character_sync.SECTIONS_BY_NAME[character_sync.ORDERS].run(character)
        wallet_sync.assert_called_once_with(101)
        orders_sync.assert_called_once_with(101)


class WalletClientRoutesTestCase(SimpleTestCase):
    """The raw wallet routes: path, token, paging."""

    def setUp(self):
        cache.clear()
        token = mock.MagicMock()
        token.valid_access_token.return_value = "tok"
        patcher = mock.patch.object(
            EsiClient, "_valid_token", return_value=(token, SUCCESS)
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.fake = FakeEsi().install(self)

    def test_balance(self):
        self.fake.add(
            "GET", "/characters/101/wallet/", make_response(200, 5.5)
        )
        response = EsiClient(101).get_character_wallet_balance()
        self.assertEqual(
            (SUCCESS, 5.5), (response.response_code, response.data)
        )
        self.assertEqual(
            "Bearer tok", self.fake.calls[0]["headers"]["Authorization"]
        )

    def test_journal_reads_every_page(self):
        path = "/characters/101/wallet/journal/"
        for page, rows in ((1, JOURNAL[:1]), (2, JOURNAL[1:])):
            self.fake.add(
                "GET",
                path,
                make_response(200, rows, {"X-Pages": "2"}),
                page=str(page),
            )
        response = EsiClient(101).get_character_wallet_journal()
        self.assertEqual(JOURNAL, response.data)
        self.assertEqual(
            [("GET", path, (("page", "1"),)), ("GET", path, (("page", "2"),))],
            self.fake.requested(),
        )

    def test_transactions_empty_body_is_an_empty_list(self):
        self.fake.add(
            "GET", "/characters/101/wallet/transactions/", make_response(200)
        )
        response = EsiClient(101).get_character_wallet_transactions()
        self.assertEqual(
            (SUCCESS, []), (response.response_code, response.data)
        )

    def test_refused_read_is_not_a_success(self):
        self.fake.add(
            "GET",
            "/characters/101/wallet/",
            make_response(403, {"error": "x"}),
        )
        self.assertFalse(
            EsiClient(101).get_character_wallet_balance().success()
        )
