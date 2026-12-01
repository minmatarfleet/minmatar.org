"""CCP average/adjusted prices refresh (issue #3328)."""

from unittest.mock import patch

from django.conf import settings
from eveuniverse.models import EveMarketPrice

from app.queues import queue_for_task
from app.test import TestCase
from eveonline.client import EsiClient, EsiResponse
from market.tasks import update_eve_market_prices
from market.tests.test_pricing import _ensure_type

SCHEDULE_NAME = "[Market] Update Eve Universe Market Prices"
GET_PRICES = "market.helpers.eve_market_prices.EsiClient.get_market_prices"


class UpdateEveMarketPricesTestCase(TestCase):
    def setUp(self):
        self.trit = _ensure_type(type_id=34, name="Tritanium")
        self.pyx = _ensure_type(type_id=35, name="Pyerite")

    def test_writes_prices_for_known_types(self):
        rows = [
            {"type_id": 34, "average_price": 4.5, "adjusted_price": 4.25},
            {"type_id": 35, "adjusted_price": 11.0},
            # A type this database doesn't know is skipped.
            {"type_id": 999999, "average_price": 1, "adjusted_price": 1},
        ]
        with patch(GET_PRICES, return_value=EsiResponse(200, rows)):
            updated = update_eve_market_prices()

        self.assertEqual(updated, 2)
        trit = EveMarketPrice.objects.get(eve_type=self.trit)
        self.assertEqual(trit.average_price, 4.5)
        self.assertEqual(trit.adjusted_price, 4.25)
        pyx = EveMarketPrice.objects.get(eve_type=self.pyx)
        self.assertIsNone(pyx.average_price)

    def test_updates_stale_price_in_place(self):
        EveMarketPrice.objects.create(
            eve_type=self.trit, average_price=1, adjusted_price=1
        )
        EveMarketPrice.objects.filter(eve_type=self.trit).update(
            updated_at="2026-01-01T00:00:00Z"
        )
        rows = [{"type_id": 34, "average_price": 7, "adjusted_price": 6}]
        with patch(GET_PRICES, return_value=EsiResponse(200, rows)):
            update_eve_market_prices()

        trit = EveMarketPrice.objects.get(eve_type=self.trit)
        self.assertEqual(trit.average_price, 7)

    def test_skips_empty_rows(self):
        rows = [None, {}, {"type_id": 34, "average_price": 2}]
        with patch(GET_PRICES, return_value=EsiResponse(200, rows)):
            self.assertEqual(update_eve_market_prices(), 1)

    def test_failed_or_empty_esi_response_keeps_prices(self):
        EveMarketPrice.objects.create(
            eve_type=self.trit, average_price=1, adjusted_price=1
        )
        for response in (EsiResponse(503), EsiResponse(200, [])):
            with patch(GET_PRICES, return_value=response):
                self.assertEqual(update_eve_market_prices(), 0)
        self.assertEqual(EveMarketPrice.objects.count(), 1)

    def test_schedule_runs_the_single_process_task(self):
        entry = settings.CELERYBEAT_SCHEDULE[SCHEDULE_NAME]
        self.assertEqual(
            entry["task"], "market.tasks.update_eve_market_prices"
        )
        self.assertEqual(queue_for_task(entry["task"]), "market")


class GetMarketPricesTestCase(TestCase):
    def test_returns_plain_dicts(self):
        with patch("eveonline.client.esi_provider") as provider:
            operation = provider.client.Market.GetMarketsPrices.return_value
            operation.results.return_value = [
                {"type_id": 34, "average_price": 4.5}
            ]
            response = EsiClient(None).get_market_prices()

        self.assertTrue(response.success())
        self.assertEqual(
            response.results(), [{"type_id": 34, "average_price": 4.5}]
        )
