"""Market history from ESI writes only the days that are new or changed."""

from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from eveuniverse.models import EveCategory, EveGroup, EveType

from eveonline.client import EsiResponse
from market.helpers.history import update_region_market_history_for_type
from market.models import EveMarketItemHistory

REGION = 10000030


def _day(day: str, average: float = 10.5, volume: int = 7) -> dict:
    return {
        "date": day,
        "average": average,
        "highest": 12.25,
        "lowest": 9.1,
        "order_count": 3,
        "volume": volume,
    }


class UpdateMarketHistoryTestCase(TestCase):
    def setUp(self):
        category = EveCategory.objects.create(
            id=990001, name="Test", published=True
        )
        group = EveGroup.objects.create(
            id=990001, name="Test", published=True, eve_category=category
        )
        self.item = EveType.objects.create(
            id=990001, name="Test item", published=True, eve_group=group
        )

    def _update(self, days):
        with patch("market.helpers.history.EsiClient") as client:
            client.return_value.get_region_market_history.return_value = (
                EsiResponse(response_code=200, data=days)
            )
            with CaptureQueriesContext(connection) as captured:
                result = update_region_market_history_for_type(
                    REGION, self.item.id
                )
        writes = [
            query["sql"]
            for query in captured
            if query["sql"].startswith(("INSERT", "UPDATE"))
        ]
        return result, writes

    def test_stores_every_day_in_one_write(self):
        result, writes = self._update(
            [_day("2026-12-01"), _day("2026-12-02"), _day("2026-12-03")]
        )
        self.assertEqual(result, (3, 3))
        self.assertEqual(len(writes), 1)
        row = EveMarketItemHistory.objects.get(date=date(2026, 12, 2))
        self.assertEqual(row.average, Decimal("10.5"))
        self.assertEqual(row.region_id, REGION)
        self.assertEqual((row.order_count, row.volume), (3, 7))

    def test_the_same_days_again_write_nothing(self):
        days = [_day("2026-12-01"), _day("2026-12-02")]
        self._update(days)
        result, writes = self._update(days)
        self.assertEqual(result, (2, 2))
        self.assertEqual(writes, [])

    def test_a_changed_day_is_updated_and_others_stay(self):
        self._update([_day("2026-12-01"), _day("2026-12-02")])
        self._update(
            [
                _day("2026-12-01"),
                _day("2026-12-02", average=11, volume=9),
                _day("2026-12-03"),
            ]
        )
        self.assertEqual(
            list(
                EveMarketItemHistory.objects.order_by("date").values_list(
                    "average", "volume"
                )
            ),
            [(Decimal("10.5"), 7), (Decimal("11"), 9), (Decimal("10.5"), 7)],
        )

    def test_a_repeated_day_keeps_the_last_and_a_bad_one_is_skipped(self):
        result, _ = self._update(
            [
                _day("2026-12-01"),
                _day("2026-12-01", volume=20),
                _day("not a date"),
            ]
        )
        self.assertEqual(result, (2, 3))
        self.assertEqual(EveMarketItemHistory.objects.get().volume, 20)

    def test_no_days_change_nothing(self):
        result, writes = self._update([])
        self.assertEqual((result, writes), ((0, 0), []))
