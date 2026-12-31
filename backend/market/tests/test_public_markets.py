"""Which markets the endpoints open to everyone answer for."""

from django.core.cache import cache

from django.contrib.auth.models import User

from app.test import TestCase
from app.testing import make_token
from campaigns.tests.helpers import make_campaign
from eveonline.models import EveLocation
from fittings.models import EveFitting
from market.models import EveMarketContractExpectation
from market.tests.fitting_buy_access import grant_fitting_buy_orders

HOME, FORWARD, CLOSED, UNKNOWN = 1, 2, 3, 99
BY_ID = (
    "/api/market/health?location_id={}",
    "/api/market/sell-order-supply?location_id={}",
    "/api/market/inferred-sales/volume?location_id={}",
    "/api/market/inferred-sales/monthly/types"
    "?location_id={}&year=2026&month=11",
    "/api/market/restock/items?location_id={}",
    "/api/market/restock/contracts?location_id={}",
    "/api/market/restock/count?location_id={}",
)
LISTS = (
    "/api/market/contracts?location_id={}",
    "/api/market/contracts/metrics?location_id={}",
    "/api/market/sell-orders?location_id={}",
)


class PublicMarketsTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        fit = EveFitting.objects.create(
            name="[FLEET] Rifter",
            ship_id=587,
            description="",
            eft_format="[Rifter, [FLEET] Rifter]\n",
        )
        for location_id, flags in (
            (HOME, {"staging_active": True, "audience": "alliance"}),
            (
                FORWARD,
                {
                    "deployment_active": True,
                    "deployment_campaign": make_campaign(),
                },
            ),
            (CLOSED, {"audience": "alliance"}),
        ):
            location = EveLocation.objects.create(
                location_id=location_id,
                location_name=f"Station {location_id}",
                short_name=f"S{location_id}",
                solar_system_id=location_id,
                solar_system_name=f"System {location_id}",
                market_active=True,
                **flags,
            )
            EveMarketContractExpectation.objects.create(
                location=location, fitting=fit, quantity=2
            )
        # The contract lists are for Alliance and Associate pilots only.
        member = User.objects.create(username="member")
        grant_fitting_buy_orders(member)
        self.client.defaults["HTTP_AUTHORIZATION"] = (
            f"Bearer {make_token(member)}"
        )

    def test_lists_name_only_public_markets(self):
        for path in ("expectations/by-location", "sell-orders"):
            rows = self.client.get(f"/api/market/{path}").json()
            self.assertEqual([row["location_id"] for row in rows], [HOME])

    def test_a_market_that_is_not_public_answers_like_an_unknown_one(self):
        for url in BY_ID + LISTS:
            unknown = self.client.get(url.format(UNKNOWN))
            for location_id in (FORWARD, CLOSED):
                with self.subTest(url=url, location_id=location_id):
                    response = self.client.get(url.format(location_id))
                    self.assertEqual(
                        (response.status_code, response.json()),
                        (unknown.status_code, unknown.json()),
                    )

    def test_the_home_market_still_answers(self):
        for url in BY_ID:
            with self.subTest(url=url):
                response = self.client.get(url.format(HOME))
                self.assertEqual(response.status_code, 200)
        for url in LISTS:
            with self.subTest(url=url):
                self.assertTrue(self.client.get(url.format(HOME)).json())
