"""Choosing where a built item is sold: our market, Jita sell or Jita buy."""

from freight.models import EveFreightRoute
from industry.models import SavedBuildPlan
from industry.tests.test_build_batch import BatchFixtures
from industry.tests.test_saved_plans import PlanFixtures
from market.models import EveMarketItemLocationPrice
from market.models.item import EveMarketItemOrder

OURS, SELL, BUY = 10_000_000, 9_000_000, 8_000_000
IN_JITA = {"sell_in": "jita"}
TO_BUYERS = {"sell_in": "jita_buy"}


class SellMarketsTestCase(BatchFixtures):
    def setUp(self):
        super().setUp()
        self._jita(self.hull, SELL, BUY)

    def _jita(self, item, sell, buy):
        EveMarketItemLocationPrice.objects.create(
            location=self.jita, item=item, sell_price=sell, buy_price=buy
        )

    def _way_back(self):
        EveFreightRoute.objects.create(
            origin_location=self.market,
            destination_location=self.jita,
            isk_per_m3=300,
            collateral_modifier=0.02,
            active=True,
        )

    def _markets(self, data):
        return {market["key"]: market for market in data["markets"]}

    def test_every_market_shows_its_own_price_and_profit(self):
        data = self._one()
        markets = self._markets(data)
        self.assertEqual(list(markets), ["staging", "jita", "jita_buy"])
        self.assertEqual(
            [market["unit_price_isk"] for market in markets.values()],
            [OURS, SELL, BUY],
        )
        self.assertEqual(
            [market["picked"] for market in markets.values()],
            [True, False, False],
        )
        self.assertEqual(
            markets["staging"]["profit_isk"],
            data["locations"][0]["profit_isk"],
        )

    def test_a_reaction_next_to_a_ship_still_goes_to_jita(self):
        fiber = self._type(
            900310, "Probe Fiber", "Composite", price=50_000, volume=1
        )
        self._recipe(fiber, [(self.trit, 100)], activity_id=11, makes=200)
        self._list_for_sale(fiber, 60_000, order_id=78)
        items = [
            {"type_id": self.hull.id, "quantity": 2},
            {"type_id": fiber.id, "quantity": 1000},
        ]
        usual = self._post(items, location="amamake")
        self.assertEqual(
            [item["market"]["key"] for item in usual["items"]],
            ["staging", "jita"],
        )
        profit = usual["locations"][0]["profit_isk"]
        for settings in ({}, IN_JITA):
            data = self._post(items, settings=settings, location="amamake")
            staging = self._markets(data)["staging"]
            self.assertTrue(staging["usual"])
            self.assertEqual(staging["profit_isk"], profit)

    def test_a_card_says_what_picking_it_gives(self):
        self._way_back()
        for freight in (True, False):
            shown = self._markets(self._one(settings={"freight": freight}))
            for key in ("staging", "jita", "jita_buy"):
                with self.subTest(key, freight=freight):
                    data = self._one(
                        settings={"sell_in": key, "freight": freight},
                        location="amamake",
                    )
                    here = data["locations"][0]
                    self.assertEqual(
                        here["profit_isk"], shown[key]["profit_isk"]
                    )
                    self.assertEqual(
                        here["margin_percent"], shown[key]["margin_percent"]
                    )
                    self.assertTrue(self._markets(data)[key]["picked"])
                    self.assertEqual(data["items"][0]["market"]["key"], key)

    def test_a_buy_order_takes_only_the_sales_tax(self):
        settings = {**TO_BUYERS, "freight": False}
        data = self._one(settings=settings)
        here = data["locations"][0]
        self.assertEqual(data["items"][0]["market"]["fees_percent"], 3.37)
        self.assertEqual(
            here["profit_isk"] + here["cost_isk"],
            int(BUY * 2 * (1 - 3.37 / 100)),
        )

    def test_selling_in_jita_pays_the_way_there(self):
        self._way_back()
        ours = self._one()["locations"][0]
        jita = self._one(settings=IN_JITA)["locations"][0]
        # 2 hulls of 50 m3 at 300 ISK, and 2% of what they sell for.
        self.assertEqual(
            jita["freight_isk"] - ours["freight_isk"],
            100 * 300 + int(SELL * 2 * 0.02),
        )
        hauled = self._one(settings={**IN_JITA, "freight": False})
        self.assertEqual(hauled["locations"][0]["freight_isk"], 0)

    def test_several_items_share_the_freight_in_every_market(self):
        self._way_back()
        frigate = self._second_hull()
        self._jita(frigate, 5_000_000, 4_000_000)
        items = [
            {"type_id": self.hull.id, "quantity": 2},
            {"type_id": frigate.id, "quantity": 3},
        ]
        shown = self._markets(self._post(items))
        self.assertIsNone(shown["jita"]["unit_price_isk"])
        for key, market in shown.items():
            with self.subTest(key):
                data = self._post(
                    items, settings={"sell_in": key}, location="amamake"
                )
                self.assertEqual(
                    data["locations"][0]["profit_isk"], market["profit_isk"]
                )

    def test_no_buyers_in_jita(self):
        EveMarketItemLocationPrice.objects.filter(item=self.hull).update(
            buy_price=None
        )
        market = self._markets(self._one())["jita_buy"]
        self.assertFalse(market["can_sell"])
        self.assertIsNone(market["profit_isk"])
        picked = self._one(settings=TO_BUYERS)
        self.assertIsNone(picked["locations"][0]["profit_isk"])

    def test_what_our_market_does_not_trade_sells_in_jita(self):
        EveMarketItemOrder.objects.all().delete()
        data = self._one(settings={"sell_in": "staging"})
        markets = self._markets(data)
        self.assertFalse(markets["staging"]["can_sell"])
        self.assertIsNone(markets["staging"]["profit_isk"])
        self.assertEqual(markets["staging"]["system_name"], "Amamake")
        self.assertTrue(markets["jita"]["picked"])
        self.assertEqual(data["items"][0]["market"]["key"], "jita")

    def test_a_reaction_can_be_sold_at_our_market(self):
        fiber = self._type(
            900310, "Probe Fiber", "Composite", price=50_000, volume=1
        )
        self._recipe(fiber, [(self.trit, 100)], activity_id=11, makes=200)
        self._list_for_sale(fiber, 60_000, order_id=78)
        item = [{"type_id": fiber.id, "quantity": 1000}]
        usual = self._markets(self._post(item))
        self.assertTrue(usual["jita"]["picked"])
        ours = self._post(item, settings={"sell_in": "staging"})
        self.assertEqual(ours["items"][0]["market"]["unit_price_isk"], 60_000)
        self.assertEqual(
            self._markets(ours)["staging"]["profit_isk"],
            usual["staging"]["profit_isk"],
        )


class SavedPlanMarketTestCase(PlanFixtures):
    def setUp(self):
        super().setUp()
        EveMarketItemLocationPrice.objects.create(
            location=self.jita, item=self.hull, sell_price=SELL, buy_price=BUY
        )

    def _selling(self, plan_id):
        steps = len(self._plan(plan_id)["stages"])
        return self._plan(plan_id, stage=steps - 1)

    def test_a_plan_keeps_selling_to_buy_orders(self):
        plan = self._selling(self._saved(settings=TO_BUYERS))
        [selling] = plan["current"]["selling"]
        self.assertEqual(selling["unit_price_isk"], BUY)
        self.assertIsNone(selling["system_name"])
        self.assertEqual(
            selling["after_fees_isk"],
            int(BUY * selling["quantity"] * (1 - 3.37 / 100)),
        )
        self.assertEqual(plan["fees_percent"], 3.37)

    def test_a_plan_saved_before_the_choice_still_sells_in_jita(self):
        plan_id = self._saved(settings=IN_JITA)
        plan = SavedBuildPlan.objects.get(pk=plan_id)
        del plan.work["items"][0]["market"]
        plan.save()
        shown = self._selling(plan_id)
        [selling] = shown["current"]["selling"]
        self.assertEqual(selling["unit_price_isk"], SELL)
        self.assertEqual(shown["fees_percent"], 5)
