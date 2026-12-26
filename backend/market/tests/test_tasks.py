from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

from app.queues import queue_for_task
from app.test import TestCase

from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCorporation,
    EveLocation,
)
from eveonline.client import EsiResponse
from fittings.models import EveFitting
from market.helpers import (
    get_fitting_for_contract,
    update_completed_contracts,
    update_expired_contracts,
)
from market.helpers.contracts import (
    fitting_cache,
    name_finished_contracts,
)
from market.models import EveMarketContract, EveMarketContractError
from market.tasks import (
    fetch_eve_market_contracts,
    fetch_market_item_history,
    fetch_market_location_prices,
)
from industry.models import (
    IndustryLpStoreOffer,
    IndustryLpStoreOfferRequiredItem,
)


class LocationPriceSyncTestCase(TestCase):
    @patch("market.tasks.fetch_and_update_market_location_prices")
    @patch("market.tasks.get_character_with_structure_markets_scope")
    def test_syncs_prices_active_not_only_market_active(
        self, scope_mock, update_mock
    ):
        scope_mock.return_value = None
        update_mock.return_value = 1
        EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4 - Caldari Navy Assembly Plant",
            solar_system_id=30000142,
            solar_system_name="Jita",
            short_name="Jita",
            region_id=10000002,
            prices_active=True,
            market_active=False,
            is_structure=False,
        )
        EveLocation.objects.create(
            location_id=999,
            location_name="Inactive",
            solar_system_id=1,
            solar_system_name="Sys",
            short_name="x",
            prices_active=False,
            market_active=True,
            is_structure=True,
        )

        fetch_market_location_prices()

        update_mock.assert_called_once_with(None, 60003760)


class MarketHistoryLpCatalogTestCase(TestCase):
    @patch("market.tasks.fetch_market_item_history_for_type.apply_async")
    def test_includes_lp_store_offer_and_required_type_ids(self, apply_mock):
        offer = IndustryLpStoreOffer.objects.create(
            offer_id=1,
            corporation_id=1000182,
            type_id=32312,
            lp_cost=1000,
            isk_cost=1_000_000,
            quantity=1,
        )
        IndustryLpStoreOfferRequiredItem.objects.create(
            offer=offer,
            type_id=17814,
            quantity=2,
        )

        fetch_market_item_history()

        scheduled = set()
        for call in apply_mock.call_args_list:
            if call.kwargs.get("args"):
                scheduled.add(call.kwargs["args"][0])
            elif call.args:
                scheduled.add(call.args[0])
        self.assertIn(32312, scheduled)
        self.assertIn(17814, scheduled)


class MarketTaskTestCase(TestCase):
    @patch("market.tasks.fetch_contract_items_task")
    @patch("market.tasks.EsiClient")
    def test_fetch_eve_market_contracts(self, esi_mock, items_task_mock):
        location = EveLocation.objects.create(
            location_id=1001,
            location_name="Home base",
            market_active=True,
            region_id=100001,
            solar_system_id=100002,
        )
        fitting = EveFitting.objects.create(
            name="[FL33T] Thrasher",
            eft_format="[Thrasher, [FL33T] Thrasher]",
            ship_id=1001,
        )
        corp = EveCorporation.objects.create(
            corporation_id=1001,
            alliance=EveAlliance.objects.create(
                alliance_id=1002, ticker="BUILD"
            ),
        )
        seller = EveCharacter.objects.create(
            character_id=1,
            character_name="Seller",
            corporation_id=corp.corporation_id,
        )

        esi = esi_mock.return_value
        esi.get_public_contracts.return_value = EsiResponse(
            response_code=200,
            data=[
                {
                    "contract_id": 10000001,
                    "type": EveMarketContract.esi_contract_type,
                    "start_location_id": location.location_id,
                    "date_issued": timezone.now() - timedelta(days=10),
                    "date_expired": timezone.now() + timedelta(days=20),
                    "title": fitting.name,
                    "price": 12.34,
                    "issuer_id": seller.character_id,
                },
                {
                    "contract_id": 10000002,
                    "type": EveMarketContract.esi_contract_type,
                    "start_location_id": location.location_id,
                    "date_expired": timezone.now() + timedelta(days=30),
                    "title": "Random contract",
                    "price": 12.34,
                    "issuer_id": seller.character_id,
                },
                {
                    "contract_id": 10000003,
                    "type": EveMarketContract.esi_contract_type,
                    "start_location_id": location.location_id + 1,
                    "date_expired": timezone.now() + timedelta(days=30),
                    "title": "Random contract",
                    "price": 12.34,
                    "issuer_id": seller.character_id,
                },
                {
                    "contract_id": 10000004,
                    "type": "courier",
                    "start_location_id": location.location_id + 1,
                    "date_expired": timezone.now() + timedelta(days=30),
                    "title": "Random contract",
                    "price": 12.34,
                    "issuer_id": seller.character_id,
                },
            ],
        )

        sold = self._sold(10000009, fitting.name)

        fetch_eve_market_contracts()

        sold.refresh_from_db()
        self.assertEqual(sold.fitting_id, fitting.id)
        sold.delete()
        contracts = {c.id: c for c in EveMarketContract.objects.all()}
        self.assertEqual({10000001, 10000002}, set(contracts))
        self.assertEqual(fitting.id, contracts[10000001].fitting_id)
        self.assertIsNone(contracts[10000002].fitting_id)
        self.assertEqual(
            location.location_id, contracts[10000001].location.location_id
        )

        self.assertEqual(0, EveMarketContractError.objects.count())
        self.assertEqual(2, items_task_mock.apply_async.call_count)
        _, kwargs = items_task_mock.apply_async.call_args_list[0]
        # app.queues routes it; call sites never pick a queue.
        self.assertNotIn("queue", kwargs)
        self.assertEqual(
            "market", queue_for_task("market.tasks.fetch_contract_items_task")
        )
        self.assertEqual(0, kwargs["countdown"])

    def test_get_fitting_id_for_contract(self):
        fitting_cache.clear()
        fitting = EveFitting.objects.create(
            name="[FL33T] Thrasher",
            eft_format="[Thrasher, [FL33T] Thrasher]",
            ship_id=1001,
            aliases="[NVY-5] Thrasher,[L3ARN] Thrasher",
        )
        # Second tagged fit makes bare "Thrasher" ambiguous.
        EveFitting.objects.create(
            name="[NVY] Thrasher",
            eft_format="[Thrasher, [NVY] Thrasher]",
            ship_id=1001,
        )

        self.assertEqual(fitting, get_fitting_for_contract("[FL33T] Thrasher"))
        self.assertEqual(fitting, get_fitting_for_contract("[fl33t] thrasher"))
        self.assertEqual(fitting, get_fitting_for_contract("[NVY-5] Thrasher"))
        self.assertEqual(fitting, get_fitting_for_contract("[FLEET] Thrasher"))

        self.assertIsNone(get_fitting_for_contract(None))
        self.assertIsNone(get_fitting_for_contract(""))
        self.assertIsNone(get_fitting_for_contract("[FL33T] Stabber"))
        self.assertIsNone(get_fitting_for_contract("Thrasher"))

        buffer = EveFitting.objects.create(
            name="[FL33T] Buffer Apostle",
            eft_format="[Apostle, [FL33T] Buffer Apostle]",
            ship_id=37604,
        )
        EveFitting.objects.create(
            name="[FL33T] Active Apostle",
            eft_format="[Apostle, [FL33T] Active Apostle]",
            ship_id=37604,
        )
        fitting_cache.clear()
        self.assertEqual(buffer, get_fitting_for_contract("Buffer Apostle"))
        self.assertEqual(
            EveFitting.objects.get(name="[FL33T] Active Apostle"),
            get_fitting_for_contract("Active Apostle"),
        )

    def _sold(self, number, title, **fields):
        return EveMarketContract.objects.create(
            id=number,
            title=title,
            price=1,
            issuer_external_id=1,
            is_public=False,
            **{"status": "finished", **fields},
        )

    def _fit(self, name, **fields):
        return EveFitting.objects.create(
            name=name,
            eft_format=f"[Maelstrom, {name}]",
            ship_id=24694,
            **fields,
        )

    def test_a_name_added_after_the_sale_counts_past_sales(self):
        arty = self._fit("[FL33T] Arty Maelstrom")
        other = self._fit("[FL33T] Torpedo Typhoon")
        by_alias = self._sold(1, "[FL33T] Maelstrom")
        by_old_tag = self._sold(2, "[FLEET] Maelstrom")
        by_name = self._sold(3, other.name)
        self.assertEqual(name_finished_contracts(), 1)

        EveFitting.objects.filter(pk=arty.pk).update(
            aliases="[FL33T] Maelstrom"
        )
        self.assertEqual(name_finished_contracts(), 2)
        self.assertEqual(name_finished_contracts(), 0)
        for contract, fitting in (
            (by_alias, arty),
            (by_old_tag, arty),
            (by_name, other),
        ):
            contract.refresh_from_db()
            self.assertEqual(contract.fitting_id, fitting.pk)

    def test_past_sales_a_name_does_not_settle_stay_as_they_are(self):
        arty = self._fit("[FL33T] Arty Maelstrom", aliases="[FL33T] Mael")
        self._fit("[NVY] Arty Maelstrom")
        gone = self._fit("[FL33T] Old Maelstrom")
        EveFitting.objects.filter(pk=gone.pk).update(deleted=timezone.now())
        for number, title in enumerate(
            # Blank, no fit's, two fits' without the tag, a deleted fit's.
            ("", "srp", "Arty Maelstrom", gone.name)
        ):
            self._sold(number, title)
        self._sold(10, "[FL33T] Mael", status="expired")
        matched = self._sold(11, "[FL33T] Mael", fitting=gone)

        self.assertEqual(name_finished_contracts(), 0)
        self.assertFalse(
            EveMarketContract.objects.filter(fitting=arty).exists()
        )
        matched.refresh_from_db()
        self.assertEqual(matched.fitting_id, gone.pk)

    def test_update_completed_contracts(self):
        cutoff = timezone.now()

        EveMarketContract.objects.create(
            id=10001,
            title="Should be marked complete",
            price=12.34,
            issuer_external_id=10001,
            status="outstanding",
            is_public=True,
            expires_at=cutoff + timedelta(days=1),
            last_updated=cutoff - timedelta(hours=1),
        )
        EveMarketContract.objects.create(
            id=10002,
            title="Updated after cutoff",
            price=12.34,
            issuer_external_id=1,
            status="outstanding",
            is_public=True,
            expires_at=cutoff + timedelta(days=1),
            last_updated=cutoff + timedelta(seconds=10),
        )
        EveMarketContract.objects.create(
            id=10003,
            title="Expired before cutoff",
            price=12.34,
            issuer_external_id=1,
            status="outstanding",
            is_public=True,
            expires_at=cutoff - timedelta(hours=1),
        )
        EveMarketContract.objects.create(
            id=10004,
            title="Private expired before cutoff",
            price=12.34,
            issuer_external_id=1,
            status="outstanding",
            is_public=False,
            expires_at=cutoff - timedelta(hours=1),
        )

        completed = update_completed_contracts(cutoff)

        self.assertEqual(1, completed)
        self.assertEqual(
            "finished", EveMarketContract.objects.get(id=10001).status
        )

        expired = update_expired_contracts(cutoff)

        self.assertEqual(2, expired)
        self.assertEqual(
            "expired", EveMarketContract.objects.get(id=10003).status
        )
        self.assertEqual(
            "expired", EveMarketContract.objects.get(id=10004).status
        )
