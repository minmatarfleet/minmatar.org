from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from eveonline.models import EveLocation
from fittings.models import EveFitting
from market.helpers.restock import (
    amount_to_bring,
    build_restock_contracts,
    build_restock_items,
    days_until_empty,
)
from market.models import (
    EveMarketContract,
    EveMarketContractExpectation,
    EveMarketInferredSale,
)
from market.models.inferred_sale import EveMarketOrderBookSync
from market.models.item import (
    EveMarketFittingExpectation,
    EveMarketItemExpectation,
    EveMarketItemOrder,
)

BASE_URL = "/api/market/restock"
JITA = "market.helpers.restock.forge_baseline_by_type"


class RestockAmountTestCase(TestCase):
    def test_brings_a_slow_week_and_never_passes_two(self):
        self.assertEqual(amount_to_bring(742, 0), 742)
        self.assertEqual(amount_to_bring(742, 742), 742)
        # Navy Cap Booster 3200 on the approved screen.
        self.assertEqual(amount_to_bring(961, 1625), 297)
        self.assertEqual(amount_to_bring(100, 199), 1)
        self.assertEqual(amount_to_bring(100, 200), 0)
        self.assertEqual(amount_to_bring(100, 5000), 0)
        self.assertEqual(amount_to_bring(0, 0), 0)

    def test_days_until_empty_rounds_down(self):
        self.assertEqual(days_until_empty(1625, 3159), 3)
        self.assertEqual(days_until_empty(13, 410), 0)
        self.assertEqual(days_until_empty(0, 410), 0)
        self.assertEqual(days_until_empty(410, 410), 7)
        self.assertIsNone(days_until_empty(10, 0))


class RestockTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.now = timezone.now()
        self.loc = EveLocation.objects.create(
            location_id=99,
            location_name="Amamake - Keepstar",
            short_name="Amamake - Keepstar",
            solar_system_id=1,
            solar_system_name="Amamake",
            market_active=True,
        )
        category = EveCategory.objects.create(
            id=7, name="Module", published=True
        )
        self.group = EveGroup.objects.create(
            id=60, name="Damage Control", published=True, eve_category=category
        )
        self.modules = [
            self._type(type_id, name)
            for type_id, name in (
                (2048, "Damage Control II"),
                (519, "Gyrostabilizer II"),
                (5975, "Heat Sink II"),
            )
        ]
        self.fit = self._fit(
            "[FL33T] AC Wolf",
            11371,
            *(module.name for module in self.modules),
        )
        EveMarketFittingExpectation.objects.create(
            fitting=self.fit, location=self.loc
        )
        self.prices = {2048: 1000, 519: 100, 5975: 10}
        patcher = patch(JITA, side_effect=lambda ids: dict(self.prices))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _type(self, type_id, name):
        return EveType.objects.create(
            id=type_id, name=name, published=True, eve_group=self.group
        )

    def _fit(self, name, ship_id, *modules):
        return EveFitting.objects.create(
            name=name,
            ship_id=ship_id,
            description="Testing",
            eft_format="\n".join([f"[Wolf, {name}]", *modules]),
        )

    def _sell(self, eve_type, *weekly):
        """Units sold in each past week, this week first; 0 leaves a gap."""
        for week, quantity in enumerate(weekly):
            if quantity:
                EveMarketInferredSale.objects.create(
                    location=self.loc,
                    item=eve_type,
                    quantity=quantity,
                    price=1,
                    inferred_at=self.now - timedelta(days=7 * week + 1),
                    reason=EveMarketInferredSale.REASON_PARTIAL_FILL,
                )

    def _list(self, eve_type, quantity, price, **fields):
        return EveMarketItemOrder.objects.create(
            location=self.loc,
            item=eve_type,
            quantity=quantity,
            price=price,
            **fields,
        )

    def _rows(self):
        items = build_restock_items(self.loc)["items"]
        return {row["item_name"]: row for row in items}

    def test_row_shows_the_slowest_and_busiest_week(self):
        control = self.modules[0]
        self._sell(control, 70, *[50] * 10, 90)
        self._list(control, 20, 1500)
        self._list(control, 5, 1300)
        self._list(control, 999, 1, is_buy_order=True)
        row = self._rows()["Damage Control II"]
        self.assertEqual(
            (row["bring"], row["slow_week"], row["busy_week"]), (50, 50, 90)
        )
        self.assertEqual((row["sold_7d"], row["listed"]), (70, 25))
        self.assertEqual(row["days_left"], 2)
        # The cheapest listing, not the average.
        self.assertEqual(row["times_jita"], 1.3)
        self.assertEqual(row["sells_for"], 50 * 1300)
        self.assertEqual(row["used_on"], ["[FL33T] AC Wolf"])

    def test_a_week_without_sales_leaves_the_item_out(self):
        control = self.modules[0]
        self._sell(control, 70, 50, 0, *[50] * 9)
        row = self._rows()["Damage Control II"]
        self.assertEqual((row["bring"], row["slow_week"]), (0, 0))

    def test_sales_older_than_twelve_weeks_do_not_count(self):
        control = self.modules[0]
        self._sell(control, *[50] * 11, 0, 400)
        row = self._rows()["Damage Control II"]
        self.assertEqual((row["bring"], row["busy_week"]), (0, 50))

    def test_stock_for_a_week_leaves_the_item_out(self):
        control = self.modules[0]
        self._sell(control, 50, *[50] * 11)
        order = self._list(control, 50, 1000)
        self.assertEqual(self._rows()["Damage Control II"]["bring"], 0)
        order.quantity = 49
        order.save()
        self.assertEqual(self._rows()["Damage Control II"]["bring"], 50)

    def test_stock_past_two_slow_weeks_leaves_the_item_out(self):
        control = self.modules[0]
        self._sell(control, 700, *[50] * 11)
        self._list(control, 100, 1000)
        row = self._rows()["Damage Control II"]
        self.assertEqual((row["days_left"], row["bring"]), (1, 0))

    def test_sold_out_item_without_a_listing_uses_the_jita_price(self):
        self._sell(self.modules[0], *[5] * 12)
        row = self._rows()["Damage Control II"]
        self.assertEqual((row["bring"], row["days_left"]), (5, 0))
        self.assertIsNone(row["times_jita"])
        self.assertEqual(row["sells_for"], 5000)

    def test_item_without_a_jita_price(self):
        self.prices = {}
        self._sell(self.modules[0], *[5] * 12)
        self._list(self.modules[0], 1, 1000)
        row = self._rows()["Damage Control II"]
        self.assertEqual((row["bring"], row["times_jita"]), (5, None))

    def test_most_valuable_restocks_first(self):
        control, gyro, sink = self.modules
        self._sell(control, *[1] * 12)
        self._sell(gyro, *[50] * 12)
        self._sell(sink, *[60] * 12)
        # An overpriced listing doesn't move the heat sinks up.
        self._list(sink, 1, 1_000_000)
        names = list(self._rows())
        self.assertEqual(
            names, ["Gyrostabilizer II", "Damage Control II", "Heat Sink II"]
        )

    def test_only_items_our_fits_use(self):
        pinned = self._type(1, "Pinned Module")
        EveMarketItemExpectation.objects.create(item=pinned, location=self.loc)
        self._sell(pinned, *[5] * 12)
        self.assertNotIn("Pinned Module", self._rows())

    def test_items_endpoint_leaves_out_what_is_stocked(self):
        synced = self.now.replace(microsecond=0)
        EveMarketOrderBookSync.objects.create(
            location=self.loc, last_synced_at=synced
        )
        self._sell(self.modules[0], *[5] * 12)
        data = self.client.get(f"{BASE_URL}/items").json()
        self.assertEqual(data["location_name"], "Amamake")
        self.assertEqual(data["synced_at"], synced.isoformat())
        self.assertEqual(
            [row["item_name"] for row in data["items"]], ["Damage Control II"]
        )
        every = self.client.get(
            f"{BASE_URL}/items", {"every_item": "true", "location_id": 99}
        ).json()
        self.assertEqual(len(every["items"]), 3)
        self.assertEqual(every["items"][0]["item_name"], "Damage Control II")

    def test_unknown_or_inactive_market_is_404(self):
        for path in ("items", "contracts", "count"):
            response = self.client.get(
                f"{BASE_URL}/{path}", {"location_id": 1}
            )
            self.assertEqual(response.status_code, 404)
        EveLocation.objects.update(market_active=False)
        self.assertEqual(
            self.client.get(f"{BASE_URL}/items").status_code, 404
        )

    def _contract(self, fit, number, **fields):
        return EveMarketContract.objects.create(
            id=number,
            title=fit.name,
            price=1,
            issuer_external_id=1,
            location=self.loc,
            fitting=fit,
            **fields,
        )

    def _expect(self, fit, quantity=1):
        EveMarketContractExpectation.objects.create(
            fitting=fit, location=self.loc, quantity=quantity
        )

    def test_contracts_lists_fits_with_none_up_best_sellers_first(self):
        slasher = self._fit("Tackle Slasher", 585)
        vexor = self._fit("Pointrunner Vexor", 626)
        vigil = self._fit("Vigil", 3766)
        listed = self._fit("Listed Rifter", 587)
        mismatched = self._fit("Mismatched Rifter", 587)
        for fit in (slasher, vexor, vigil, listed, mismatched):
            self._expect(fit)
        self._contract(listed, 1, status="outstanding", match_score=0.9)
        # Contents that don't match the fit don't count as stock.
        self._contract(
            mismatched,
            2,
            status="outstanding",
            match_score=0.5,
            items_fetched=True,
        )
        for number, fit, days in (
            (10, vexor, 1),
            (11, vexor, 29),
            (12, slasher, 5),
            (13, vigil, 31),
        ):
            self._contract(
                fit,
                number,
                status="finished",
                completed_at=self.now - timedelta(days=days),
            )
        rows = build_restock_contracts(self.loc)["fits"]
        self.assertEqual(
            [(row["fitting_name"], row["sold_30d"]) for row in rows],
            [
                ("Pointrunner Vexor", 2),
                ("Tackle Slasher", 1),
                ("Mismatched Rifter", 0),
                ("Vigil", 0),
            ],
        )

        self._sell(self.modules[0], *[5] * 12)
        self.assertEqual(
            self.client.get(f"{BASE_URL}/count").json(),
            {
                "location_id": 99,
                "location_name": "Amamake",
                "items": 1,
                "ships": 2,
            },
        )

    def test_count_when_fully_stocked(self):
        count = self.client.get(f"{BASE_URL}/count").json()
        self.assertEqual((count["items"], count["ships"]), (0, 0))
