"""Supply chain product insights: the cache, builders, needs and endpoints."""

import importlib
from datetime import date, timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext

from app.test import TestCase as AppTestCase
from app.testing import make_community_member
from eveonline.models import EveCharacterIndustryJob, EveCorporationIndustryJob
from eveuniverse.models import (
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
)
from industry.helpers.product_insights import (
    MAX_BUILDERS,
    product_insights,
    products_moved,
)
from industry.helpers.stored_data import stored_data
from industry.models import (
    IndustryOrderItem,
    IndustryOrderItemAssignment,
    IndustryProduct,
)
from industry.tasks import refresh_product_insights_task
from industry.test_utils import create_industry_order
from industry.tests.supply_chain_fixture import SupplyChainFixture
from market.models import EveMarketItemOrder


class ProductBuildersTestCase(SupplyChainFixture):
    def _builders(self, eve_type=None):
        return self.insights(eve_type or self.ship)["builders"]

    def test_builders_merge_alts_and_corporation_jobs(self):
        self.job(EveCharacterIndustryJob, 3, runs=2, pilot=self.alt)
        self.job(EveCorporationIndustryJob, 40, runs=3, pilot=self.main)

        self.assertEqual(
            self._builders(),
            [
                {
                    "character_id": self.main.character_id,
                    "character_name": "Main Builder",
                    "units": 5,
                }
            ],
        )

    def test_old_running_and_cancelled_jobs_are_not_built(self):
        self.job(EveCharacterIndustryJob, 91)
        self.job(EveCharacterIndustryJob, -1, status="active")
        self.job(EveCharacterIndustryJob, 2, status="cancelled")
        self.assertEqual(self._builders(), [])

    def test_a_finished_job_nobody_delivered_yet_is_built(self):
        self.job(EveCharacterIndustryJob, 1, status="active")
        self.assertEqual(self._builders()[0]["units"], 1)

    def test_reaction_jobs_carry_the_activity_id_esi_gives_them(self):
        self.recipe(self.formula, self.component, activity=11, makes=200)
        self.job(
            EveCharacterIndustryJob,
            5,
            runs=2,
            activity_id=9,
            blueprint_type_id=self.formula.id,
        )
        self.assertEqual(self._builders(self.component)[0]["units"], 400)

    def test_the_list_of_builders_is_capped(self):
        for i in range(MAX_BUILDERS + 1):
            self.job(EveCharacterIndustryJob, 5, installer_id=50_000 + i)
        self.assertLessEqual(len(self._builders()), MAX_BUILDERS)


class ProductForSaleTestCase(SupplyChainFixture):
    def test_counts_sell_orders_and_open_contracts(self):
        for price, units, buying in (
            (90, 3, False),
            (80, 4, False),
            (99, 5, True),
        ):
            EveMarketItemOrder.objects.create(
                location=self.location,
                item=self.ship,
                price=price,
                quantity=units,
                is_buy_order=buying,
            )
        self.contract(
            units={self.ship: 2}, status="outstanding", days_ago=None
        )
        self.contract(units={self.ship: 1}, status="finished")

        self.assertEqual(
            self.insights(self.ship)["for_sale"],
            {"market_units": 7, "lowest_price": 80.0, "contracts": 1},
        )

    def test_components_have_no_contract_count(self):
        self.assertEqual(
            self.insights(self.component)["for_sale"],
            {"market_units": 0, "lowest_price": None, "contracts": None},
        )


class ProductInsightsEndpointTestCase(SupplyChainFixture):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.headers = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}
        self.url = f"/api/industry/products/{self.product.pk}/insights"

    def _get(self, url, **headers):
        with patch("industry.tasks.refresh_product_insights_task.delay"):
            return self.client.get(url, **headers)

    def test_insights_cached_before_the_change_are_not_served(self):
        cache.set(
            f"industry_product_insights:v4:{self.product.pk}", {"built": {}}
        )
        with patch("industry.tasks.refresh_product_insights_task.delay"):
            self.assertIsNone(product_insights(self.product.pk))

    def test_cache_misses_queue_one_refresh_between_them(self):
        with patch(
            "industry.tasks.refresh_product_insights_task.delay"
        ) as delay:
            self.assertIsNone(product_insights(self.product.pk))
            self.assertIsNone(products_moved())
        delay.assert_called_once()

    def test_both_endpoints_are_for_members(self):
        for url in (self.url, "/api/industry/products/moved"):
            with self.subTest(url=url):
                self.assertEqual(self._get(url).status_code, 401)
                self.assertEqual(
                    self._get(url, **self.headers).status_code, 403
                )

    def test_serves_what_the_refresh_stored(self):
        make_community_member(self.user)
        self.sale(self.ship, units=6, price=100)
        moved_url = "/api/industry/products/moved"
        for url in (self.url, moved_url):
            data = self._get(url, **self.headers).json()
            self.assertFalse(data["ready"])

        refresh_product_insights_task()

        data = self._get(self.url, **self.headers).json()
        self.assertTrue(data["ready"])
        self.assertEqual((data["tab"], data["kind"]), ("ships", "battleship"))
        self.assertEqual(len(data["weekly"]), 13)
        self.assertEqual(data["moved"]["isk"], 200)
        listed = self._get(moved_url, **self.headers).json()
        self.assertTrue(listed["ready"])
        rows = {row["id"]: row for row in listed["products"]}
        self.assertEqual(len(rows), IndustryProduct.objects.count())
        self.assertEqual(rows[self.product.pk]["moved"], data["moved"])
        self.assertEqual(rows[self.product.pk]["name"], "Test Hull")

    def test_unknown_product_is_404(self):
        make_community_member(self.user)
        response = self._get(
            "/api/industry/products/999999/insights", **self.headers
        )
        self.assertEqual(response.status_code, 404)

    def test_needs_are_live_and_leave_out_what_is_claimed(self):
        make_community_member(self.user)
        refresh_product_insights_task()

        def order(quantity, claimed=0, days=7, **kwargs):
            item = IndustryOrderItem.objects.create(
                order=create_industry_order(
                    needed_by=date.today() + timedelta(days=days),
                    character=self.main,
                    location=self.location,
                    **kwargs,
                ),
                eve_type=self.ship,
                quantity=quantity,
            )
            if claimed:
                IndustryOrderItemAssignment.objects.create(
                    order_item=item, character=self.alt, quantity=claimed
                )
            return item.order_id

        later = order(4, claimed=1, days=9)
        sooner = order(2, days=3)
        order(5, claimed=5)
        order(5, fulfilled_at=self.now)

        needed = self._get(self.url, **self.headers).json()["needed"]
        self.assertEqual(
            [(n["order_id"], n["units"], n["system_name"]) for n in needed],
            [(sooner, 2, "Amamake"), (later, 3, "Amamake")],
        )


class ProductDetailTestCase(SupplyChainFixture):
    def _get(self, product, **headers):
        return (
            Client()
            .get(f"/api/industry/products/{product.pk}", **headers)
            .json()
        )

    def test_made_from_lists_one_run_and_links_tracked_products(self):
        EveIndustryActivityMaterial.objects.create(
            eve_type=self.blueprint,
            activity_id=1,
            material_eve_type=self.component,
            quantity=12,
        )
        data = self._get(self.product)
        self.assertEqual(
            data["made_from"],
            [
                {
                    "type_id": self.component.id,
                    "name": "Test Component",
                    "quantity": 12,
                    "product_id": self.component_product.pk,
                }
            ],
        )
        self.assertEqual(data["units_per_run"], 1)
        self.assertEqual((data["tab"], data["kind"]), ("ships", "battleship"))

    def test_materials_are_not_made_from_anything(self):
        data = self._get(self.mineral_product)
        self.assertEqual(data["made_from"], [])
        self.assertEqual((data["tab"], data["kind"]), ("materials", "mineral"))

    def test_pages_never_fetch_a_recipe_from_the_sde_host(self):
        with patch.object(
            EveIndustryActivityProduct.objects, "_fetch_sde_data_cached"
        ) as fetch:
            response = Client().get("/api/industry/products")
            self._get(self.mineral_product)
        self.assertEqual(response.status_code, 200)
        fetch.assert_not_called()

    def test_products_list_reads_every_recipe_at_once(self):
        with CaptureQueriesContext(connection) as captured:
            rows = Client().get("/api/industry/products").json()
        recipes = [
            q
            for q in captured
            if "eveindustryactivityproduct" in q["sql"].lower()
        ]
        self.assertGreater(len(rows), 1)
        self.assertEqual(len(recipes), 1)
        with stored_data():
            self.assertEqual(
                {r["id"]: r["blueprint_or_reaction_type_id"] for r in rows},
                {
                    p.pk: p.blueprint_or_reaction_type_id
                    for p in IndustryProduct.objects.all()
                },
            )
        self.assertTrue(any(r["blueprint_or_reaction_type_id"] for r in rows))

    def test_only_members_see_who_makes_it(self):
        self.job(EveCharacterIndustryJob, 3)
        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}
        self.assertEqual(self._get(self.product)["character_producers"], [])
        self.assertEqual(
            self._get(self.product, **headers)["character_producers"], []
        )
        make_community_member(self.user)
        self.assertEqual(
            len(self._get(self.product, **headers)["character_producers"]), 1
        )


class QueueProductInsightsMigrationTestCase(AppTestCase):
    def _queue_refresh(self):
        module = importlib.import_module(
            "industry.migrations.0053_queue_product_insights"
        )
        return module.queue_refresh

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False)
    def test_queues_refresh_on_the_default_queue(self):
        with patch("app.celery.app.send_task") as send_task:
            self._queue_refresh()(None, None)
        send_task.assert_called_once_with(
            "industry.tasks.refresh_product_insights_task", queue="celery"
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False)
    def test_broker_failure_does_not_block_migrate(self):
        with patch(
            "app.celery.app.send_task", side_effect=ConnectionError("down")
        ):
            self._queue_refresh()(None, None)

    def test_skipped_when_celery_runs_inline(self):
        with patch("app.celery.app.send_task") as send_task:
            self._queue_refresh()(None, None)
        send_task.assert_not_called()
