"""Indexes the hot scheduled queries rely on (#3348).

Each one turns a full-table scan into an index lookup on production-size
tables; dropping one brings the Sentry slow-query issue back.
"""

from django.test import SimpleTestCase

from eveonline.models import EveCharacterSkill, EveCorporationContract
from feed.models import FeedKillmail
from market.models import EveMarketContract, EveMarketItemOrder


def _indexed(model) -> list[tuple[str, ...]]:
    return [tuple(index.fields) for index in model._meta.indexes]


class QueryIndexTests(SimpleTestCase):
    def test_feed_killmail_created_at_for_intel_sightings(self):
        self.assertIn(("created_at",), _indexed(FeedKillmail))

    def test_corporation_contract_assignee_type_for_freight_buyback_health(
        self,
    ):
        # Its prefix serves the freight and buyback base filter; the rest
        # serves the freight report's finished-in-window read.
        self.assertIn(
            ("assignee_id", "type", "status", "date_completed"),
            _indexed(EveCorporationContract),
        )

    def test_item_order_location_created_for_sell_order_health(self):
        self.assertIn(("location", "created_at"), _indexed(EveMarketItemOrder))

    def test_character_skill_by_skill_for_mining_audience(self):
        self.assertIn(
            ("skill_id", "skill_level", "character"),
            _indexed(EveCharacterSkill),
        )

    def test_market_contract_issuer_for_market_sales_report(self):
        self.assertIn(
            ("issuer_external_id", "status"), _indexed(EveMarketContract)
        )
