"""Open contracts that hold items whose price jumped are flagged on Discord."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from buyback.helpers.contract_flags import sync_contract_flags
from buyback.models import (
    BUYBACK_CONTRACT_TYPE,
    BUYBACK_CORPORATION_ID,
    BuybackAcceptedItem,
    BuybackContractFlag,
    BuybackLedgerEntry,
    EveBuybackSettings,
)
from buyback.tasks import sync_buyback_contracts_task
from buyback.tests.helpers import ensure_type
from discord.models import DiscordUser
from eveonline.models import (
    EveCorporation,
    EveCorporationContract,
    EveLocation,
)
from market.models import EveMarketItemHistory, EveMarketItemLocationPrice

FLAGS = "buyback.helpers.contract_flags"
FORGE = 10000002


class ContractFlagTestCase(TestCase):
    def setUp(self):
        self.jita = EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4",
            solar_system_id=30000142,
            solar_system_name="Jita",
            short_name="Jita",
            region_id=FORGE,
            price_baseline=True,
        )
        self.corp = EveCorporation.objects.create(
            corporation_id=BUYBACK_CORPORATION_ID, name="M-EXC", ticker="MEXC"
        )
        self.water = self._item(3645, "Water", "150")
        self.coolant = self._item(9832, "Coolant", "100")

        self.channel = patch(
            f"{FLAGS}.buyback_channel_id", return_value=1
        ).start()
        # The mirror is a frozen dataclass: swap it whole.
        mirror = patch(f"{FLAGS}.MIRROR").start()
        self.create = mirror.create_thread
        self.create.return_value = 777
        self.close = mirror.post_then_close
        self.addCleanup(patch.stopall)

    def _item(self, type_id, name, price):
        """An accepted item that usually costs 100."""
        item = ensure_type(
            type_id=type_id,
            name=name,
            group_id=1042,
            group_name="Basic Commodities - Tier 1",
            category_id=43,
            category_name="Planetary Commodities",
        )
        BuybackAcceptedItem.objects.create(
            eve_type=item, category=BuybackAcceptedItem.Category.P1
        )
        EveMarketItemLocationPrice.objects.create(
            item=item,
            location=self.jita,
            buy_price=Decimal(price),
            sell_price=Decimal(price),
        )
        today = timezone.now().date()
        for days_ago in range(1, 21):
            EveMarketItemHistory.objects.create(
                region_id=FORGE,
                item=item,
                date=today - timedelta(days=days_ago),
                average=100,
                highest=100,
                lowest=100,
                volume=1000,
            )
        return item

    def _set_price(self, item, price):
        EveMarketItemLocationPrice.objects.filter(item=item).update(
            buy_price=Decimal(price)
        )

    def _contract(self, contract_id, items, **fields):
        contract = EveCorporationContract.objects.create(
            **{
                "contract_id": contract_id,
                "corporation": self.corp,
                "type": BUYBACK_CONTRACT_TYPE,
                "status": "outstanding",
                "assignee_id": BUYBACK_CORPORATION_ID,
                "issuer_id": 1,
                "issuer_corporation_id": 999,
                "date_issued": timezone.now(),
                "date_expired": timezone.now() + timedelta(days=14),
                "price": 1_500_000,
                "volume": 1,
                "start_location_id": 1040765104287,
                **fields,
            }
        )
        for record, (item, quantity) in enumerate(items):
            BuybackLedgerEntry.objects.create(
                reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
                eve_type=item,
                quantity=quantity,
                occurred_at=timezone.now(),
                source_id=f"{contract_id}:{record}",
                counterparty_name="Miner Joe",
            )
        return contract

    def test_flags_the_jumped_item_and_pings_coordinators(self):
        user = User.objects.create(username="coordinator")
        DiscordUser.objects.create(
            id=4242, user=user, discord_tag="coordinator"
        )
        EveBuybackSettings.load().coordinators.add(user)
        self._contract(
            301,
            [(self.water, 600), (self.water, 400), (self.coolant, 5)],
        )

        self.assertEqual(sync_contract_flags(), {"flagged": 1, "closed": 0})

        title, message = self.create.call_args.args
        self.assertEqual(title, "Price jump · Miner Joe · Water")
        self.assertIn("<@4242>", message)
        self.assertIn("1,500,000 ISK", message)
        self.assertIn(
            "1,000× Water: 50% above usual (150.00 ISK, usually 100.00)",
            message,
        )
        self.assertNotIn("Coolant", message)
        flag = BuybackContractFlag.objects.get()
        self.assertEqual(flag.discord_thread_id, 777)
        self.assertEqual(flag.items[0]["quantity"], 1000)

    def test_contract_without_a_jump_is_not_flagged(self):
        self._contract(301, [(self.coolant, 5)])
        self.assertEqual(sync_contract_flags()["flagged"], 0)
        self.assertFalse(BuybackContractFlag.objects.exists())

    def test_contract_is_flagged_once(self):
        self._contract(301, [(self.water, 5)])
        sync_contract_flags()
        sync_contract_flags()
        self.create.assert_called_once()

    def test_price_that_jumps_while_the_contract_waits_is_flagged(self):
        self._contract(301, [(self.coolant, 5)])
        sync_contract_flags()
        self._set_price(self.coolant, "120")
        self.assertEqual(sync_contract_flags()["flagged"], 1)

    def test_only_contracts_someone_can_still_accept_are_flagged(self):
        yesterday = timezone.now() - timedelta(days=1)
        self._contract(301, [(self.water, 5)], date_expired=yesterday)
        self._contract(302, [(self.water, 5)], status="finished")
        # A sale of ours to a pilot.
        self._contract(303, [(self.water, 5)], assignee_id=1)
        self.assertEqual(sync_contract_flags()["flagged"], 0)

    def test_failed_post_is_tried_again(self):
        self._contract(301, [(self.water, 5)])
        self.create.return_value = None
        self.assertEqual(sync_contract_flags()["flagged"], 0)
        self.create.return_value = 777
        self.assertEqual(sync_contract_flags()["flagged"], 1)
        self.assertEqual(BuybackContractFlag.objects.count(), 1)

    def test_no_channel_flags_nothing(self):
        self._contract(301, [(self.water, 5)])
        self.channel.return_value = None
        self.assertEqual(sync_contract_flags()["flagged"], 0)
        self.create.assert_not_called()

    def test_thread_closes_once_with_the_contract(self):
        contract = self._contract(301, [(self.water, 5)])
        sync_contract_flags()
        contract.status = "finished"
        contract.save()
        self.assertEqual(sync_contract_flags()["closed"], 1)
        self.assertEqual(self.close.call_args.args[0], 777)
        self.assertEqual(sync_contract_flags()["closed"], 0)

    def test_long_list_fits_in_one_message(self):
        items = [
            (self._item(50_000 + n, f"Long Planetary Item {n}", "150"), 5)
            for n in range(60)
        ]
        self._contract(301, items)
        sync_contract_flags()
        message = self.create.call_args.args[1]
        self.assertLessEqual(len(message), 1800)
        self.assertRegex(message, r"- and \d+ more")

    @patch("eveonline.utils.get_esi_downtime_countdown", return_value=0)
    @patch(
        "eveonline.helpers.corporations.update_corporation_contracts",
        return_value=1,
    )
    @patch("buyback.tasks.refresh_buyback_ledger", return_value={})
    def test_contract_sync_flags_contracts(self, *_):
        self._contract(301, [(self.water, 5)])
        result = sync_buyback_contracts_task()
        self.assertEqual(result["contract_flags"], {"flagged": 1, "closed": 0})
