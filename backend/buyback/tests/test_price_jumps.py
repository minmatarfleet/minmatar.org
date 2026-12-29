"""Buyback refuses an item whose Jita price is 20% or more above usual."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from buyback.helpers.appraise import appraise_paste
from buyback.models import BuybackAcceptedItem
from buyback.tests.helpers import BASE_URL, ensure_type
from eveonline.models import EveLocation
from market.models import EveMarketItemHistory, EveMarketItemLocationPrice
from market.tasks import fetch_market_item_history

FORGE = 10000002


class PriceJumpTestCase(TestCase):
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
        self.water = self._pi(3645, "Water")
        self.coolant = self._pi(9832, "Coolant")
        self.ore = ensure_type(
            type_id=62516,
            name="Compressed Veldspar",
            group_id=462,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )
        self.tritanium = ensure_type(
            type_id=34,
            name="Tritanium",
            group_id=18,
            group_name="Mineral",
            category_id=4,
            category_name="Material",
        )
        BuybackAcceptedItem.objects.create(
            eve_type=self.ore, category=BuybackAcceptedItem.Category.ORE
        )

    def _pi(self, type_id, name):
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
        return item

    def _history(self, item, averages, first_day=1):
        """Daily averages, the newest first."""
        today = timezone.now().date()
        for days_ago, average in enumerate(averages, start=first_day):
            EveMarketItemHistory.objects.create(
                region_id=FORGE,
                item=item,
                date=today - timedelta(days=days_ago),
                average=Decimal(average),
                highest=Decimal(average),
                lowest=Decimal(average),
                volume=1000,
            )

    def _jita_buy(self, item, price):
        EveMarketItemLocationPrice.objects.create(
            item=item,
            location=self.jita,
            buy_price=Decimal(price),
            sell_price=Decimal(price),
        )

    def _line(self, paste="Water\t10"):
        return appraise_paste(paste).lines[0]

    def _ore_line(self):
        # One unit refines to one Tritanium, so the two prices compare.
        with (
            patch(
                "buyback.helpers.appraise.mineral_name_to_id_for_ores",
                return_value={"Tritanium": self.tritanium.id},
            ),
            patch(
                "buyback.helpers.pricing._prorated_refine_outputs",
                side_effect=lambda name, quantity, rate: {
                    "Tritanium": float(quantity)
                },
            ),
        ):
            return self._line("Compressed Veldspar\t1000")

    def test_jump_of_20_percent_is_refused(self):
        self._history(self.water, ["100"] * 20)
        self._jita_buy(self.water, "120")
        line = self._line()
        self.assertFalse(line.accepted)
        self.assertIsNone(line.line_total)
        self.assertEqual(
            line.reject_reason,
            "Jita price is 20% above its usual price, "
            "so buyback isn't buying it for now",
        )

    def test_website_is_told_which_items_jumped(self):
        self._history(self.water, ["100"] * 20)
        self._jita_buy(self.water, "135")
        self._history(self.coolant, ["100"] * 20)
        self._jita_buy(self.coolant, "119")
        response = self.client.post(
            f"{BASE_URL}/appraise",
            data={"paste": "Water\t10\nCoolant\t10\nNot An Item\t1"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        jumps = {
            line["name"]: line["price_jump"]
            for line in response.json()["lines"]
        }
        self.assertAlmostEqual(jumps.pop("Water"), 0.35)
        self.assertEqual(jumps, {"Coolant": None, "Not An Item": None})

    def test_rise_under_20_percent_is_bought(self):
        self._history(self.water, ["100"] * 20)
        self._jita_buy(self.water, "119.99")
        self.assertTrue(self._line().accepted)

    def test_price_drop_is_bought(self):
        self._history(self.water, ["100"] * 20)
        self._jita_buy(self.water, "50")
        self.assertTrue(self._line().accepted)

    def test_rest_of_the_paste_is_still_bought(self):
        self._history(self.water, ["100"] * 20)
        self._jita_buy(self.water, "200")
        self._history(self.coolant, ["100"] * 20)
        self._jita_buy(self.coolant, "100")
        result = appraise_paste("Water\t10\nCoolant\t10")
        self.assertEqual(
            [line.name for line in result.lines if line.accepted], ["Coolant"]
        )
        self.assertEqual(result.offer_total, 900.0)
        self.assertEqual(result.rejected_count, 1)

    def test_a_few_spiked_days_do_not_become_usual(self):
        self._history(self.water, ["200"] * 5 + ["100"] * 20)
        self._jita_buy(self.water, "200")
        self.assertFalse(self._line().accepted)

    def test_a_lasting_new_price_is_bought_again(self):
        self._history(self.water, ["200"] * 16 + ["100"] * 14)
        self._jita_buy(self.water, "200")
        self.assertTrue(self._line().accepted)

    def test_spiked_history_without_jita_buy_orders_is_refused(self):
        self._history(self.water, ["200"] + ["100"] * 20)
        self.assertFalse(self._line().accepted)

    def test_too_little_history_is_not_judged(self):
        self._history(self.water, ["100"] * 6)
        self._jita_buy(self.water, "500")
        self.assertTrue(self._line().accepted)

    def test_old_history_is_not_judged(self):
        self._history(self.water, ["100"] * 20, first_day=31)
        self._jita_buy(self.water, "500")
        self.assertTrue(self._line().accepted)

    def test_ore_is_refused_when_ore_and_minerals_jump(self):
        self._history(self.ore, ["10"] * 20)
        self._history(self.tritanium, ["11"] * 20)
        self._jita_buy(self.ore, "15")
        self._jita_buy(self.tritanium, "16")
        line = self._ore_line()
        self.assertFalse(line.accepted)
        self.assertIn("50% above", line.reject_reason)

    def test_ore_is_bought_when_its_minerals_hold_the_price(self):
        self._history(self.ore, ["10"] * 20)
        self._history(self.tritanium, ["11"] * 20)
        self._jita_buy(self.ore, "50")
        self._jita_buy(self.tritanium, "11")
        line = self._ore_line()
        self.assertTrue(line.accepted)
        self.assertEqual(line.jita_buy, 11.0)

    def test_ore_without_history_is_judged_by_its_minerals(self):
        self._history(self.tritanium, ["10"] * 20)
        self._jita_buy(self.ore, "15")
        self._jita_buy(self.tritanium, "15")
        self.assertFalse(self._ore_line().accepted)

    def test_ore_is_judged_by_itself_without_mineral_history(self):
        self._history(self.ore, ["10"] * 20)
        self._jita_buy(self.ore, "15")
        self._jita_buy(self.tritanium, "15")
        self.assertFalse(self._ore_line().accepted)

    @patch("market.tasks.fetch_market_item_history_for_type.apply_async")
    def test_daily_history_covers_what_buyback_takes(self, apply_mock):
        BuybackAcceptedItem.objects.filter(eve_type=self.coolant).update(
            active=False
        )
        fetch_market_item_history()
        fetched = {call.kwargs["args"][0] for call in apply_mock.mock_calls}
        self.assertEqual(fetched, {self.water.id, self.ore.id})
