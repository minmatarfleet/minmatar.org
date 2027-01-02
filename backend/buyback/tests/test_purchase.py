"""Tests for buyback remaining stock, fill matching, and purchase orders."""

from decimal import Decimal
from unittest.mock import patch

from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from app.testing import auth_headers, make_community_member
from buyback.helpers.purchase_orders import MAX_PENDING_ORDERS_PER_USER
from buyback.helpers.auth import can_manage_stock_sales
from buyback.helpers.pricing import get_baseline_buy_prices
from buyback.helpers.purchase_fill import fill_purchase
from buyback.helpers.purchase_orders import (
    try_complete_from_outbound_contracts,
)
from buyback.helpers.remaining import (
    available_stock_quantities,
    remaining_sale_quantities,
)
from buyback.helpers.sell_pricing import unit_prices_for_types
from buyback.models import (
    BUYBACK_CORPORATION_ID,
    BuybackHangarSnapshot,
    BuybackLedgerEntry,
    BuybackPurchaseOrder,
    EveBuybackSettings,
    SellPriceBasis,
)
from buyback.tests.helpers import BASE_URL, ensure_type
from eveonline.models import (
    EveCharacter,
    EveCharacterSkill,
    EveCorporation,
    EveCorporationContract,
    EveLocation,
)
from eveuniverse.models import EveMarketPrice
from industry.helpers.facility_profiles import get_facility_refine_rate
from industry.helpers.reprocessing_skills import (
    SKILL_COHERENT_ORE_PROCESSING,
    SKILL_REPROCESSING,
    SKILL_REPROCESSING_EFFICIENCY,
    SKILL_SIMPLE_ORE_PROCESSING,
    SKILL_UBIQUITOUS_MOON_ORE_PROCESSING,
)
from market.models import EveMarketItemLocationPrice
from market.models.history import EveMarketItemHistory


def _ledger(*, eve_type, quantity, reason, source_id, **extra):
    defaults = {
        "reason": reason,
        "eve_type": eve_type,
        "quantity": quantity,
        "occurred_at": timezone.now(),
        "source_id": source_id,
    }
    defaults.update(extra)
    return BuybackLedgerEntry.objects.create(**defaults)


class RemainingSaleQuantitiesTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.ore = ensure_type(
            type_id=62518,
            name="Compressed Veldspar",
            group_id=462,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )

    def test_inbound_minus_outbound_minus_pending(self):
        _ledger(
            eve_type=self.ore,
            quantity=100,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:1",
        )
        _ledger(
            eve_type=self.ore,
            quantity=30,
            reason=BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            source_id="out:1",
        )
        _ledger(
            eve_type=self.ore,
            quantity=99,
            reason=BuybackLedgerEntry.Reason.SOLD_ORDER,
            source_id="mkt:1",
        )
        self.assertEqual(remaining_sale_quantities(), {self.ore.id: 70})

    def test_pending_purchase_reduces_remaining(self):
        _ledger(
            eve_type=self.ore,
            quantity=50,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:1",
        )
        order = BuybackPurchaseOrder.objects.create(
            created_by=self.user,
            paste="Compressed Veldspar\t10",
            contract_total=1,
            sell_price_basis=SellPriceBasis.JITA_SPLIT,
            sell_markup=0,
        )
        order.lines.create(
            eve_type=self.ore,
            name=self.ore.name,
            quantity=10,
            unit_price=Decimal("1.00"),
            line_total=Decimal("10.00"),
        )
        self.assertEqual(remaining_sale_quantities(), {self.ore.id: 40})

    def test_hangar_snapshot_caps_remaining_after_pending(self):
        _ledger(
            eve_type=self.ore,
            quantity=200,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:1",
        )
        BuybackHangarSnapshot.objects.create(
            taken_at=timezone.now(),
            quantities={str(self.ore.id): 80},
        )
        order = BuybackPurchaseOrder.objects.create(
            created_by=self.user,
            paste="Compressed Veldspar\t10",
            contract_total=1,
            sell_price_basis=SellPriceBasis.JITA_SPLIT,
            sell_markup=0,
        )
        order.lines.create(
            eve_type=self.ore,
            name=self.ore.name,
            quantity=10,
            unit_price=Decimal("1.00"),
            line_total=Decimal("10.00"),
        )
        self.assertEqual(remaining_sale_quantities(), {self.ore.id: 70})

    def test_hangar_above_ledger_is_sellable(self):
        _ledger(
            eve_type=self.ore,
            quantity=100,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:partial",
        )
        BuybackHangarSnapshot.objects.create(
            taken_at=timezone.now(),
            quantities={str(self.ore.id): 1000},
        )
        self.assertEqual(remaining_sale_quantities()[self.ore.id], 1000)
        self.assertEqual(available_stock_quantities()[self.ore.id], 1000)

    def test_contract_sale_after_snapshot_reduces_hangar(self):
        BuybackHangarSnapshot.objects.create(
            taken_at=timezone.now() - timedelta(minutes=5),
            quantities={str(self.ore.id): 1000},
        )
        _ledger(
            eve_type=self.ore,
            quantity=200,
            reason=BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            source_id="out:after",
        )
        self.assertEqual(remaining_sale_quantities()[self.ore.id], 800)
        self.assertEqual(available_stock_quantities()[self.ore.id], 800)

    def test_market_sale_after_snapshot_reduces_hangar(self):
        BuybackHangarSnapshot.objects.create(
            taken_at=timezone.now() - timedelta(minutes=5),
            quantities={str(self.ore.id): 1000},
        )
        _ledger(
            eve_type=self.ore,
            quantity=200,
            reason=BuybackLedgerEntry.Reason.SOLD_ORDER,
            source_id="mkt:after",
        )
        self.assertEqual(remaining_sale_quantities()[self.ore.id], 800)


class SellPricingTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.ore = ensure_type(
            type_id=62518,
            name="Compressed Veldspar",
            group_id=462,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )
        self.jita = EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4 - Caldari Navy Assembly Plant",
            solar_system_id=30000142,
            solar_system_name="Jita",
            short_name="Jita",
            region_id=10000002,
            price_baseline=True,
            prices_active=True,
            market_active=False,
        )
        EveMarketItemLocationPrice.objects.create(
            location=self.jita,
            item=self.ore,
            buy_price=Decimal("10.00"),
            sell_price=Decimal("14.00"),
            split_price=Decimal("12.00"),
        )

    def test_jita_split_with_zero_markup(self):
        settings = EveBuybackSettings.load()
        settings.sell_price_basis = SellPriceBasis.JITA_SPLIT
        settings.sell_markup = 0
        settings.save()
        prices = unit_prices_for_types([self.ore.id], settings=settings)
        self.assertEqual(prices[self.ore.id], Decimal("12.00"))

    def test_markup_applies_to_split(self):
        settings = EveBuybackSettings.load()
        settings.sell_price_basis = SellPriceBasis.JITA_SPLIT
        settings.sell_markup = 0.05
        settings.save()
        prices = unit_prices_for_types([self.ore.id], settings=settings)
        self.assertEqual(prices[self.ore.id], Decimal("12.60"))

    # One overpriced Jita listing doesn't set what a buyer pays.

    def _price(
        self, *, basis=SellPriceBasis.JITA_SPLIT, guide="11.00", **book
    ):
        EveMarketItemLocationPrice.objects.filter(item=self.ore).update(**book)
        if guide is not None:
            EveMarketPrice.objects.update_or_create(
                eve_type=self.ore, defaults={"average_price": float(guide)}
            )
        settings = EveBuybackSettings.load()
        settings.sell_price_basis = basis
        settings.sell_markup = 0
        settings.save()
        return unit_prices_for_types([self.ore.id], settings=settings)[
            self.ore.id
        ]

    def _stray(self, **kwargs):
        book = {
            "buy_price": Decimal("10.00"),
            "sell_price": Decimal("14000.00"),
            "split_price": Decimal("7005.00"),
        }
        return self._price(**{**book, **kwargs})

    def test_stray_sell_split_uses_the_guide(self):
        self.assertEqual(self._stray(), Decimal("11.00"))

    def test_stray_sell_basis_uses_the_guide(self):
        self.assertEqual(
            self._stray(basis=SellPriceBasis.JITA_SELL), Decimal("11.00")
        )

    def test_stray_sell_keeps_the_live_buy_basis(self):
        self.assertEqual(
            self._stray(basis=SellPriceBasis.JITA_BUY), Decimal("10.00")
        )

    def test_stray_sell_never_goes_below_the_live_buy(self):
        self.assertEqual(
            self._stray(buy_price=Decimal("12.50")), Decimal("12.50")
        )

    def test_stray_sell_with_no_buy_orders_uses_the_guide(self):
        self.assertEqual(
            self._stray(buy_price=None, split_price=None), Decimal("11.00")
        )

    def test_sell_exactly_at_the_limit_is_kept(self):
        self.assertEqual(
            self._price(
                sell_price=Decimal("13.20"), split_price=Decimal("11.60")
            ),
            Decimal("11.60"),
        )

    def test_sell_just_over_the_limit_uses_the_guide(self):
        self.assertEqual(
            self._price(
                sell_price=Decimal("13.21"), split_price=Decimal("11.61")
            ),
            Decimal("11.00"),
        )

    def test_stray_sell_with_no_guide_leaves_the_book_alone(self):
        self.assertEqual(self._stray(guide=None), Decimal("7005.00"))


class SellPricingFallbackTestCase(TestCase):
    """
    Every sell basis falls back to Forge history when the Jita book has no
    usable value. ``sell_price_basis`` × (live value / sell-only row / no
    row with history / nothing at all).
    """

    def setUp(self):
        super().setUp()
        self.jita = EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4 - Caldari Navy Assembly Plant",
            solar_system_id=30000142,
            solar_system_name="Jita",
            short_name="Jita",
            region_id=10000002,
            price_baseline=True,
            prices_active=True,
            market_active=False,
        )

        def pi_type(type_id, name):
            return ensure_type(
                type_id=type_id,
                name=name,
                group_id=1042,
                group_name="Basic Commodities - Tier 1",
                category_id=43,
                category_name="Planetary Commodities",
            )

        self.full = pi_type(3645, "Water")
        self.sell_only = pi_type(3683, "Oxygen")
        self.history_only = pi_type(2393, "Bacteria")
        self.nothing = pi_type(2396, "Biofuels")
        EveMarketItemLocationPrice.objects.create(
            location=self.jita,
            item=self.full,
            buy_price=Decimal("10.00"),
            sell_price=Decimal("14.00"),
            split_price=Decimal("12.00"),
        )
        # No station-range buy orders: buy and split are null.
        EveMarketItemLocationPrice.objects.create(
            location=self.jita,
            item=self.sell_only,
            buy_price=None,
            sell_price=Decimal("50.00"),
            split_price=None,
        )
        for eve_type, average in (
            (self.sell_only, "45.00"),
            (self.history_only, "7.50"),
        ):
            EveMarketItemHistory.objects.create(
                region_id=10000002,
                item=eve_type,
                date=timezone.now().date(),
                average=Decimal(average),
                highest=Decimal(average),
                lowest=Decimal(average),
                volume=1,
            )

    def _prices(self, basis):
        settings = EveBuybackSettings.load()
        settings.sell_price_basis = basis
        settings.sell_markup = 0
        settings.save()
        return unit_prices_for_types(
            [
                self.full.id,
                self.sell_only.id,
                self.history_only.id,
                self.nothing.id,
            ],
            settings=settings,
        )

    def test_jita_buy(self):
        self.assertEqual(
            self._prices(SellPriceBasis.JITA_BUY),
            {
                self.full.id: Decimal("10.00"),
                self.sell_only.id: Decimal("45.00"),
                self.history_only.id: Decimal("7.50"),
            },
        )

    def test_jita_sell(self):
        self.assertEqual(
            self._prices(SellPriceBasis.JITA_SELL),
            {
                self.full.id: Decimal("14.00"),
                self.sell_only.id: Decimal("50.00"),
                self.history_only.id: Decimal("7.50"),
            },
        )

    def test_jita_split(self):
        self.assertEqual(
            self._prices(SellPriceBasis.JITA_SPLIT),
            {
                self.full.id: Decimal("12.00"),
                self.sell_only.id: Decimal("50.00"),
                self.history_only.id: Decimal("7.50"),
            },
        )

    def test_buy_basis_with_no_markup_matches_appraisal_buy_price(self):
        """Selling at Jita buy uses the same price the appraisal pays."""
        type_ids = [self.full.id, self.sell_only.id, self.history_only.id]
        self.assertEqual(
            self._prices(SellPriceBasis.JITA_BUY),
            {
                tid: value.quantize(Decimal("0.01"))
                for tid, value in get_baseline_buy_prices(type_ids).items()
            },
        )

    @patch("industry.helpers.compressed_ore._ensure_type_materials_loaded")
    def test_unpriced_pick_is_a_shortfall_not_a_free_line(self, _):
        settings = EveBuybackSettings.load()
        settings.sell_price_basis = SellPriceBasis.JITA_BUY
        settings.sell_markup = 0
        settings.save()
        for eve_type in (self.sell_only, self.nothing):
            _ledger(
                eve_type=eve_type,
                quantity=10,
                reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
                source_id=f"in:{eve_type.id}",
            )
        fill = fill_purchase("Oxygen\t10\nBiofuels\t5", settings=settings)
        self.assertEqual(
            [(pick.name, pick.unit_price) for pick in fill.picks],
            [("Oxygen", 45.0)],
        )
        self.assertEqual(fill.contract_total, 450)
        self.assertEqual(
            [(row.name, row.quantity) for row in fill.shortfalls],
            [("Biofuels", 5)],
        )


@patch("industry.helpers.compressed_ore._ensure_type_materials_loaded")
class PurchaseFillTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.ore = ensure_type(
            type_id=62518,
            name="Compressed Veldspar",
            group_id=462,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )
        self.grade = ensure_type(
            type_id=62522,
            name="Compressed Veldspar II-Grade",
            group_id=462,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )
        self.scordite = ensure_type(
            type_id=62520,
            name="Compressed Scordite",
            group_id=463,
            group_name="Scordite",
            category_id=25,
            category_name="Asteroid",
        )
        self.water = ensure_type(
            type_id=3645,
            name="Water",
            group_id=1042,
            group_name="Basic Commodities - Tier 1",
            category_id=43,
            category_name="Planetary Commodities",
        )
        self.trit = ensure_type(
            type_id=34,
            name="Tritanium",
            group_id=18,
            group_name="Mineral",
            category_id=4,
            category_name="Material",
        )
        jita = EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4 - Caldari Navy Assembly Plant",
            solar_system_id=30000142,
            solar_system_name="Jita",
            short_name="Jita",
            region_id=10000002,
            price_baseline=True,
            prices_active=True,
            market_active=False,
        )
        for eve_type, split in (
            (self.ore, "12.00"),
            (self.grade, "13.00"),
            (self.scordite, "14.00"),
            (self.water, "100.00"),
        ):
            EveMarketItemLocationPrice.objects.create(
                location=jita,
                item=eve_type,
                buy_price=Decimal(split),
                sell_price=Decimal(split),
                split_price=Decimal(split),
            )

    def test_pi_exact_match(self, unused_mock_esi):
        _ledger(
            eve_type=self.water,
            quantity=50,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:water",
        )
        fill = fill_purchase("Water\t20")
        self.assertEqual(len(fill.picks), 1)
        self.assertEqual(fill.picks[0].name, "Water")
        self.assertEqual(fill.picks[0].quantity, 20)
        self.assertEqual(fill.picks[0].fill_source, "exact")
        self.assertEqual(fill.contract_total, 2000)
        self.assertEqual(fill.janice_tsv, "Water\t20")
        self.assertEqual(fill.shortfalls, [])

    def test_hangar_above_ledger_is_not_a_shortfall(self, unused_mock_esi):
        _ledger(
            eve_type=self.ore,
            quantity=100,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:partial",
        )
        BuybackHangarSnapshot.objects.create(
            taken_at=timezone.now(),
            quantities={str(self.ore.id): 1000},
        )
        fill = fill_purchase("Compressed Veldspar\t1000")
        self.assertEqual(len(fill.picks), 1)
        self.assertEqual(fill.picks[0].quantity, 1000)
        self.assertEqual(fill.shortfalls, [])

    def test_pyerite_heavy_paste_uses_veldspar_for_trit(self, unused_mock_esi):
        pyerite = ensure_type(
            type_id=35,
            name="Pyerite",
            group_id=18,
            group_name="Mineral",
            category_id=4,
            category_name="Material",
        )
        _ledger(
            eve_type=self.ore,
            quantity=100000,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:veld-first",
        )
        _ledger(
            eve_type=self.scordite,
            quantity=100000,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:scord-pye",
        )
        fill = fill_purchase("Pyerite\t50000\nTritanium\t10000")
        picked = {pick.name for pick in fill.picks}
        self.assertIn("Compressed Veldspar", picked)
        self.assertIn("Compressed Scordite", picked)
        self.assertNotIn(pyerite.name, picked)

    def test_tritanium_fills_compressed_veldspar(self, unused_mock_esi):
        _ledger(
            eve_type=self.ore,
            quantity=1000,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:ore",
        )
        fill = fill_purchase("Tritanium\t1000")
        self.assertEqual(len(fill.picks), 1)
        self.assertEqual(fill.picks[0].name, "Compressed Veldspar")
        self.assertEqual(fill.picks[0].fill_source, "refine")
        self.assertGreater(fill.picks[0].quantity, 0)
        self.assertTrue(fill.janice_tsv.startswith("Compressed Veldspar\t"))
        self.assertNotEqual(fill.picks[0].name, "Veldspar")

    def test_compressed_veldspar_filled_by_grade_variant(
        self, unused_mock_esi
    ):
        _ledger(
            eve_type=self.grade,
            quantity=500,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:grade",
        )
        fill = fill_purchase("Compressed Veldspar\t100")
        self.assertEqual(len(fill.picks), 1)
        self.assertEqual(fill.picks[0].name, "Compressed Veldspar II-Grade")
        self.assertIn("Compressed Veldspar II-Grade\t", fill.janice_tsv)
        self.assertNotIn("Veldspar\t100", fill.janice_tsv)

    def test_grade_variant_covers_more_tritanium_than_base(
        self, unused_mock_esi
    ):
        settings = EveBuybackSettings.load()
        settings.ore_refine = 1.0
        settings.save()
        _ledger(
            eve_type=self.grade,
            quantity=100,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:grade-yield",
        )
        fill = fill_purchase("Tritanium\t420", settings=settings)
        self.assertEqual(len(fill.picks), 1)
        self.assertEqual(fill.picks[0].name, "Compressed Veldspar II-Grade")
        self.assertEqual(fill.picks[0].quantity, 100)
        self.assertEqual(fill.shortfalls, [])

    def test_ore_paste_does_not_substitute_other_families(
        self, unused_mock_esi
    ):
        _ledger(
            eve_type=self.ore,
            quantity=50,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:ore-short",
        )
        _ledger(
            eve_type=self.scordite,
            quantity=5000,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:scordite",
        )
        fill = fill_purchase("Compressed Veldspar\t200")
        pick_names = [pick.name for pick in fill.picks]
        self.assertNotIn("Compressed Scordite", pick_names)
        self.assertTrue(
            any(row.name == "Compressed Veldspar" for row in fill.shortfalls)
        )

    def test_compressed_ore_quantities_are_multiples_of_100(
        self, unused_mock_esi
    ):
        _ledger(
            eve_type=self.ore,
            quantity=11231,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:ore-odd",
        )
        fill = fill_purchase("Compressed Veldspar\t11231")
        self.assertEqual(len(fill.picks), 1)
        self.assertEqual(fill.picks[0].quantity, 11200)
        self.assertEqual(fill.janice_tsv, "Compressed Veldspar\t11200")

    def test_amamake_uses_facility_refine_not_settings(self, unused_mock_esi):
        _ledger(
            eve_type=self.ore,
            quantity=10000,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:ore-facility",
        )
        settings = EveBuybackSettings.load()
        settings.ore_refine = 0.85
        settings.save()
        settings_fill = fill_purchase("Tritanium\t1000")
        facility_fill = fill_purchase(
            "Tritanium\t1000",
            facility_key="amamake",
        )
        expected = get_facility_refine_rate("amamake")
        self.assertAlmostEqual(facility_fill.refine_rate, expected, places=7)
        self.assertEqual(facility_fill.facility_key, "amamake")
        self.assertEqual(facility_fill.facility_name, "Amamake")
        self.assertEqual(facility_fill.refine_rate_source, "facility_default")
        self.assertGreater(
            facility_fill.picks[0].quantity,
            settings_fill.picks[0].quantity,
        )

    def test_low_simple_ore_skill_needs_more_veldspar(self, unused_mock_esi):
        _ledger(
            eve_type=self.ore,
            quantity=100000,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:ore-skills",
        )
        character = EveCharacter.objects.create(
            character_id=2122000001,
            character_name="Refine Pilot",
        )
        for skill_id, level, name in (
            (SKILL_REPROCESSING, 5, "Reprocessing"),
            (SKILL_REPROCESSING_EFFICIENCY, 5, "Reprocessing Efficiency"),
            (SKILL_SIMPLE_ORE_PROCESSING, 1, "Simple Ore Processing"),
            (SKILL_COHERENT_ORE_PROCESSING, 5, "Coherent Ore Processing"),
            (
                SKILL_UBIQUITOUS_MOON_ORE_PROCESSING,
                5,
                "Ubiquitous Moon Ore Processing",
            ),
        ):
            EveCharacterSkill.objects.create(
                character=character,
                skill_id=skill_id,
                skill_name=name,
                skill_points=level * 1000,
                skill_level=level,
            )
        maxed = fill_purchase("Tritanium\t10000", facility_key="amamake")
        skilled = fill_purchase(
            "Tritanium\t10000",
            facility_key="amamake",
            character=character,
        )
        self.assertEqual(skilled.refine_rate_source, "character")
        self.assertGreater(skilled.picks[0].quantity, maxed.picks[0].quantity)


class PurchaseOrderEndpointTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.setup_character()
        make_community_member(self.user)
        self.client = Client()
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}
        self.water = ensure_type(
            type_id=3645,
            name="Water",
            group_id=1042,
            group_name="Basic Commodities - Tier 1",
            category_id=43,
            category_name="Planetary Commodities",
        )
        jita = EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4 - Caldari Navy Assembly Plant",
            solar_system_id=30000142,
            solar_system_name="Jita",
            short_name="Jita",
            region_id=10000002,
            price_baseline=True,
            prices_active=True,
            market_active=False,
        )
        EveMarketItemLocationPrice.objects.create(
            location=jita,
            item=self.water,
            buy_price=Decimal("100.00"),
            sell_price=Decimal("100.00"),
            split_price=Decimal("100.00"),
        )
        _ledger(
            eve_type=self.water,
            quantity=50,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:water",
        )

    def test_guest_can_fill(self):
        response = self.client.post(
            f"{BASE_URL}/stock/fill",
            data={"paste": "Water\t10"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["picks"][0]["quantity"], 10)
        self.assertEqual(data["contract_total"], 1000)

    def test_guest_cannot_fill_with_character(self):
        response = self.client.post(
            f"{BASE_URL}/stock/fill",
            data={"paste": "Water\t10", "character_id": 123456},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)

    def test_logged_in_can_fill_with_character(self):
        response = self.client.post(
            f"{BASE_URL}/stock/fill",
            data={
                "paste": "Water\t10",
                "character_id": 123456,
                "facility_key": "amamake",
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["facility_key"], "amamake")
        self.assertGreater(response.json()["refine_rate"], 0)

    def test_cannot_fill_with_character_not_on_account(self):
        other = EveCharacter.objects.create(
            character_id=999999,
            character_name="Other Pilot",
        )
        response = self.client.post(
            f"{BASE_URL}/stock/fill",
            data={
                "paste": "Water\t10",
                "character_id": other.character_id,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 403)

    def test_place_order_uses_refine_character(self):
        response = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={
                "paste": "Water\t10",
                "source": "stockpile",
                "character_id": 123456,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["character_id"], 123456)
        self.assertEqual(response.json()["character_name"], "Test Char")

    def test_unknown_facility_is_bad_request(self):
        response = self.client.post(
            f"{BASE_URL}/stock/fill",
            data={"paste": "Water\t10", "facility_key": "jita"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_outsider_cannot_place(self):
        outsider = User.objects.create(username="outsider")
        response = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t1", "source": "stockpile"},
            content_type="application/json",
            **auth_headers(outsider),
        )
        self.assertEqual(response.status_code, 403)

    def test_pending_orders_per_pilot_are_capped(self):
        placed = []
        for _ in range(MAX_PENDING_ORDERS_PER_USER + 1):
            response = self.client.post(
                f"{BASE_URL}/stock/orders",
                data={"paste": "Water\t1", "source": "stockpile"},
                content_type="application/json",
                **self.auth,
            )
            placed.append(response.status_code)
        self.assertEqual(placed, [201] * MAX_PENDING_ORDERS_PER_USER + [400])

    def test_guest_cannot_place(self):
        response = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)

    def test_logged_in_user_can_place_and_pending_holds_stock(self):
        response = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10", "source": "stockpile"},
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["status"], "pending")
        self.assertEqual(data["contract_total"], 1000)
        self.assertEqual(data["character_name"], "Test Char")
        self.assertIsNone(data["discord_thread_id"])
        self.assertEqual(remaining_sale_quantities()[self.water.id], 40)

        second = self.client.post(
            f"{BASE_URL}/stock/fill",
            data={"paste": "Water\t50"},
            content_type="application/json",
        )
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["picks"][0]["quantity"], 40)
        self.assertEqual(second.json()["shortfalls"][0]["quantity"], 10)

    def test_second_place_cannot_take_already_reserved_stock(self):
        first = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t50", "source": "stockpile"},
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(first.status_code, 201)
        second = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t50", "source": "stockpile"},
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(second.status_code, 400)
        self.assertEqual(BuybackPurchaseOrder.objects.count(), 1)

    def test_buyer_cannot_complete(self):
        placed = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10"},
            content_type="application/json",
            **self.auth,
        )
        order_id = placed.json()["id"]
        response = self.client.post(
            f"{BASE_URL}/stock/orders/{order_id}/complete",
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 403)

    def test_staff_can_complete_and_cancel_releases_stock(self):
        placed = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10"},
            content_type="application/json",
            **self.auth,
        )
        order_id = placed.json()["id"]
        order = BuybackPurchaseOrder.objects.get(pk=order_id)
        _ledger(
            eve_type=self.water,
            quantity=10,
            reason=BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            source_id="out:complete-test",
            counterparty_id=order.character_id,
        )
        self.user.is_staff = True
        self.user.save()

        complete = self.client.post(
            f"{BASE_URL}/stock/orders/{order_id}/complete",
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(complete.status_code, 200)
        self.assertEqual(complete.json()["status"], "completed")

        second = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10"},
            content_type="application/json",
            **self.auth,
        )
        other_id = second.json()["id"]
        cancel = self.client.post(
            f"{BASE_URL}/stock/orders/{other_id}/cancel",
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(cancel.status_code, 200)
        self.assertEqual(cancel.json()["status"], "cancelled")
        self.assertEqual(remaining_sale_quantities()[self.water.id], 40)

    def test_coordinator_can_complete(self):
        placed = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10"},
            content_type="application/json",
            **self.auth,
        )
        order_id = placed.json()["id"]
        order = BuybackPurchaseOrder.objects.get(pk=order_id)
        _ledger(
            eve_type=self.water,
            quantity=10,
            reason=BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            source_id="out:coordinator-complete",
            counterparty_id=order.character_id,
        )
        EveBuybackSettings.load().coordinators.add(self.user)
        complete = self.client.post(
            f"{BASE_URL}/stock/orders/{order_id}/complete",
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(complete.status_code, 200)
        self.assertEqual(complete.json()["status"], "completed")

    def test_operator_lists_pending(self):
        self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10"},
            content_type="application/json",
            **self.auth,
        )
        self.user.is_staff = True
        self.user.save()
        listed = self.client.get(f"{BASE_URL}/stock/orders", **self.auth)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()["count"], 1)

    def test_coordinator_lists_pending(self):
        self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10"},
            content_type="application/json",
            **self.auth,
        )
        EveBuybackSettings.load().coordinators.add(self.user)
        listed = self.client.get(f"{BASE_URL}/stock/orders", **self.auth)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()["count"], 1)

    def test_auto_complete_from_outbound_contract(self):
        placed = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10"},
            content_type="application/json",
            **self.auth,
        )
        order = BuybackPurchaseOrder.objects.get(pk=placed.json()["id"])
        _ledger(
            eve_type=self.water,
            quantity=10,
            reason=BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            source_id="out:water",
            counterparty_id=order.character_id,
        )
        completed = try_complete_from_outbound_contracts()
        self.assertEqual(completed, 1)
        order.refresh_from_db()
        self.assertEqual(order.status, BuybackPurchaseOrder.Status.COMPLETED)

    def test_a_deleted_contract_does_not_complete_an_order(self):
        placed = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10"},
            content_type="application/json",
            **self.auth,
        )
        order = BuybackPurchaseOrder.objects.get(pk=placed.json()["id"])
        corp, _ = EveCorporation.objects.get_or_create(
            corporation_id=BUYBACK_CORPORATION_ID, defaults={"name": "M-EXC"}
        )
        contract = EveCorporationContract.objects.create(
            contract_id=555,
            corporation=corp,
            type="item_exchange",
            status="deleted",
            issuer_id=3001,
            issuer_corporation_id=BUYBACK_CORPORATION_ID,
            assignee_id=order.character_id,
        )
        _ledger(
            eve_type=self.water,
            quantity=10,
            reason=BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            source_id="555:1",
            counterparty_id=order.character_id,
        )
        self.assertEqual(try_complete_from_outbound_contracts(), 0)
        # One that is up and waiting for the buyer does.
        contract.status = "outstanding"
        contract.save()
        self.assertEqual(try_complete_from_outbound_contracts(), 1)

    def test_auto_complete_fifo_allocates_one_contract_across_orders(self):
        first = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10"},
            content_type="application/json",
            **self.auth,
        )
        second = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10"},
            content_type="application/json",
            **self.auth,
        )
        order_a = BuybackPurchaseOrder.objects.get(pk=first.json()["id"])
        order_b = BuybackPurchaseOrder.objects.get(pk=second.json()["id"])
        _ledger(
            eve_type=self.water,
            quantity=10,
            reason=BuybackLedgerEntry.Reason.SOLD_CONTRACT,
            source_id="out:fifo",
            counterparty_id=order_a.character_id,
        )
        completed = try_complete_from_outbound_contracts()
        self.assertEqual(completed, 1)
        order_a.refresh_from_db()
        order_b.refresh_from_db()
        self.assertEqual(order_a.status, BuybackPurchaseOrder.Status.COMPLETED)
        self.assertEqual(order_b.status, BuybackPurchaseOrder.Status.PENDING)

    def test_complete_without_outbound_contract_is_rejected(self):
        placed = self.client.post(
            f"{BASE_URL}/stock/orders",
            data={"paste": "Water\t10"},
            content_type="application/json",
            **self.auth,
        )
        order_id = placed.json()["id"]
        self.user.is_staff = True
        self.user.save()
        response = self.client.post(
            f"{BASE_URL}/stock/orders/{order_id}/complete",
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 400)

    def test_capabilities_staff(self):
        response = self.client.get(
            f"{BASE_URL}/stock/purchase-capabilities",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["can_manage"])
        self.user.is_staff = True
        self.user.save()
        response = self.client.get(
            f"{BASE_URL}/stock/purchase-capabilities",
            **self.auth,
        )
        self.assertTrue(response.json()["can_manage"])

    def test_capabilities_coordinator(self):
        response = self.client.get(
            f"{BASE_URL}/stock/purchase-capabilities",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["can_manage"])
        EveBuybackSettings.load().coordinators.add(self.user)
        response = self.client.get(
            f"{BASE_URL}/stock/purchase-capabilities",
            **self.auth,
        )
        self.assertTrue(response.json()["can_manage"])


class BuybackCoordinatorAuthTestCase(TestCase):
    def test_helper_tracks_settings_assignment(self):
        self.assertFalse(can_manage_stock_sales(self.user))
        settings = EveBuybackSettings.load()
        settings.coordinators.add(self.user)
        self.assertTrue(can_manage_stock_sales(self.user))
        settings.coordinators.remove(self.user)
        self.assertFalse(can_manage_stock_sales(self.user))

    def test_helper_rejects_missing_user(self):
        self.assertFalse(can_manage_stock_sales(None))
