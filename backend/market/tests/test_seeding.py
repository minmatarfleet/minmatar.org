"""Market seeding (#3886): what to bring, seeding orders, the live report."""

from datetime import datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.core.cache import cache
from django.db import connection
from django.test import SimpleTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import EveType

from app.testing import make_token
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter, EveLocation
from fittings.models import EveDoctrine, EveDoctrineFitting
from freight.models import EveFreightRoute
from market.helpers.seeding import advice
from market.helpers.seeding.fits import (
    FITS,
    build_seeding_fits,
    seeding_fit_detail,
)
from market.helpers.seeding.items import (
    ITEMS,
    build_seeding_items,
    seeding_item_detail,
)
from market.helpers.seeding.quote import freight_isk
from market.helpers.seeding.report import build_seeding_report, item_bucket
from market.models import (
    EveMarketContractExpectation,
    EveMarketInferredSale,
    EveMarketItemExpectation,
    MarketSeedingOrder,
    SeedingOrderStatus,
)
from market.tasks import refresh_market_seeding
from market.tests.fitting_buy_access import grant_fitting_buy_orders
from market.tests.test_restock import RestockFixtures

BASE_URL = "/api/market/seeding"


class SeedingAdviceTestCase(SimpleTestCase):
    def test_brings_a_day_of_sales_rounded_down_to_a_plain_amount(self):
        for sold_30d, bring in (
            (0, 1),
            (29, 1),
            (60, 2),
            (4401, 100),
            (749, 10),
            (750, 25),
            (300_000, 1000),
        ):
            with self.subTest(sold_30d=sold_30d):
                self.assertEqual(advice.amount_to_bring(sold_30d), bring)

    def test_item_chance_counts_the_weeks_that_clear_the_stock(self):
        self.assertEqual(advice.item_chance([100] * 11 + [99], 90, 10), "high")
        self.assertEqual(
            advice.item_chance([100] * 10 + [99] * 2, 90, 10), "medium"
        )
        self.assertEqual(
            advice.item_chance([100] * 8 + [99] * 4, 90, 10), "medium"
        )
        self.assertEqual(
            advice.item_chance([100] * 7 + [99] * 5, 90, 10), "low"
        )

    def test_fit_chance_goes_by_90_days(self):
        chances = [advice.fit_chance(sold) for sold in (13, 12, 3, 2)]
        self.assertEqual(chances, ["high", "medium", "medium", "low"])

    def test_days_of_supply(self):
        self.assertEqual(advice.days_of_supply(0, 0), 0)
        self.assertEqual(advice.days_of_supply(900, 4401), 6)
        self.assertIsNone(advice.days_of_supply(5, 0))

    def test_sell_price_is_the_cheapest_and_never_over_20_percent(self):
        self.assertEqual(advice.sell_price(110, 100), 110)
        self.assertEqual(advice.sell_price(500, 100), 120)
        self.assertEqual(advice.sell_price(None, 100), 120)
        self.assertEqual(advice.sell_price(500, None), 500)
        self.assertIsNone(advice.sell_price(None, None))
        self.assertTrue(advice.is_overpriced(121, 100))
        self.assertFalse(advice.is_overpriced(120, 100))
        self.assertFalse(advice.is_overpriced(None, 100))

    def test_loses_isk_counts_sales_tax(self):
        self.assertTrue(advice.loses_isk(103, 100))
        self.assertFalse(advice.loses_isk(104, 100))
        self.assertFalse(advice.loses_isk(None, 100))

    def test_markup(self):
        self.assertEqual(advice.markup_pct(128, 100), 28)
        self.assertIsNone(advice.markup_pct(0, 100))
        self.assertIsNone(advice.markup_pct(100, None))

    def test_report_buckets(self):
        self.assertEqual(item_bucket(1, "Module", "Rig Armor"), "rigs")
        self.assertEqual(item_bucket(1, "Module", "Damage Control"), "modules")
        self.assertEqual(
            item_bucket(40520, "Implant", "Skill Injectors"), "injectors"
        )
        self.assertEqual(item_bucket(40519, "Services", ""), "injectors")
        self.assertEqual(
            item_bucket(1, "Celestial", "Harvestable Cloud"), "materials"
        )
        self.assertEqual(item_bucket(1, "Apparel", "Boots"), "other")


class SeedingFixtures(RestockFixtures):
    """Amamake, three modules on one fit, and prices for all of them."""

    def setUp(self):
        super().setUp()
        self.prices.update({2048: 1000, 519: 1000, 5975: 1000, 11371: 10_000})
        for module in ("items", "fits", "report"):
            self._patch(f"{module}.forge_baseline_by_type")
        for module in ("items", "report"):
            self._patch(f"{module}.get_volume_weighted_average_by_type_id")
        self.damage_control, self.gyro, self.heat_sink = self.modules
        self.wolf = self._type(11371, "Wolf")
        EveType.objects.update(volume=5)

    def _patch(self, target):
        patcher = patch(
            f"market.helpers.seeding.{target}",
            side_effect=lambda ids, **_: {
                type_id: price
                for type_id, price in self.prices.items()
                if type_id in set(ids)
            },
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _items(self):
        rows = build_seeding_items(self.loc)["items"]
        return {row["item_name"]: row for row in rows}

    def _freight(self, **fields):
        jita = EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV",
            short_name="Jita",
            solar_system_id=2,
            solar_system_name="Jita",
            price_baseline=True,
            region_id=10000002,
            freight_active=True,
        )
        EveLocation.objects.filter(pk=self.loc.pk).update(freight_active=True)
        return EveFreightRoute.objects.create(
            origin_location=jita,
            destination_location=self.loc,
            isk_per_m3=0,
            collateral_modifier=0,
            min_fee_millions=1,
            **fields,
        )

    def _member(self, name="kara", character_id=1001):
        user = User.objects.create(username=name)
        set_primary_character(
            user,
            EveCharacter.objects.create(
                character_id=character_id,
                character_name=f"{name.title()} Voss",
                user=user,
            ),
        )
        grant_fitting_buy_orders(user)
        return user

    def _post(self, path, user, **payload):
        return self.client.post(
            f"{BASE_URL}/{path}",
            data=payload,
            content_type="application/json",
            headers=self._auth(user),
        )

    def _auth(self, user):
        return {"Authorization": f"Bearer {make_token(user)}"}


class SeedingItemsTestCase(SeedingFixtures):
    def test_a_selling_item_that_runs_out_is_on_the_list(self):
        # 70 a week: 280 fall in the last 30 days (days 1, 8, 15, 22, 29).
        self._sell(self.gyro, *[70] * 12)
        self._list(self.gyro, 40, 1100)

        row = self._items()["Gyrostabilizer II"]

        self.assertEqual(row["sold_30d"], 350)
        self.assertEqual(row["bring"], 10)
        self.assertEqual(row["days_left"], 3)
        self.assertEqual(row["chance"], "high")
        self.assertEqual(row["sell_at"], 1100)
        self.assertTrue(row["to_bring"])
        self.assertFalse(row["loses_isk"])

    def test_the_landing_card_counts_what_basic_shows(self):
        def count():
            cache.clear()
            url = "/api/market/restock/count"
            return self.client.get(url).json()["items"]

        self.assertEqual(count(), 0)
        self._sell(self.gyro, *[70] * 12)
        self.assertEqual(count(), 1)
        # One that would lose ISK is folded away.
        self._list(self.gyro, 40, 1000)
        self.assertTrue(self._items()["Gyrostabilizer II"]["loses_isk"])
        self.assertEqual(count(), 0)
        # Unless someone set how many they want.
        EveMarketItemExpectation.objects.create(
            location=self.loc, item=self.gyro, quantity=1000
        )
        self.assertEqual(count(), 1)

    def test_a_refresh_leaves_the_landing_card_nothing_to_build(self):
        self._sell(self.gyro, *[70] * 12)
        cache.clear()
        self.assertEqual(refresh_market_seeding(), 2)
        builders = ("items.build_seeding_items", "fits.build_seeding_fits")
        with patch(f"market.helpers.seeding.{builders[0]}") as items:
            with patch(f"market.helpers.seeding.{builders[1]}") as fits:
                response = self.client.get("/api/market/restock/count")
        self.assertEqual(response.json()["items"], 1)
        items.assert_not_called()
        fits.assert_not_called()

    def test_a_refresh_shows_new_sales_before_the_cache_runs_out(self):
        cache.clear()
        refresh_market_seeding()
        self._sell(self.gyro, *[70] * 12)
        refresh_market_seeding()
        response = self.client.get("/api/market/restock/count")
        self.assertEqual(response.json()["items"], 1)

    def test_a_list_that_fails_does_not_stop_the_others(self):
        other = EveLocation.objects.create(
            location_id=60015176,
            location_name="Other",
            short_name="Other",
            solar_system_id=3,
            solar_system_name="Other",
            market_active=True,
        )
        cache.clear()

        def build(location):
            if location == self.loc:
                raise ValueError("no prices")
            return {"items": []}

        with patch(
            "market.helpers.seeding.refresh.build_seeding_items",
            side_effect=build,
        ), self.assertLogs("market.helpers.seeding.refresh", "ERROR"):
            self.assertEqual(refresh_market_seeding(), 3)
        self.assertIsNone(ITEMS.get(location_id=self.loc.location_id))
        self.assertIsNotNone(FITS.get(location_id=self.loc.location_id))
        self.assertIsNotNone(ITEMS.get(location_id=other.location_id))

    def test_the_sales_are_read_once(self):
        with CaptureQueriesContext(connection) as queries:
            build_seeding_items(self.loc)
        table = EveMarketInferredSale._meta.db_table
        reads = [q for q in queries if f'FROM "{table}"' in q["sql"]]
        self.assertEqual(len(reads), 1)

    def test_only_the_last_30_days_count_for_the_month(self):
        self._sell(self.gyro, 0, 0, 0, 0, 0, 0, 8)
        row = self._items()["Gyrostabilizer II"]
        self.assertEqual((row["sold_30d"], row["isk_30d"]), (0, 0))
        self.assertEqual(row["weeks"][6], 8)

    def test_not_on_the_list(self):
        cases = {
            "stocked": {"weeks": [70] * 12, "listed": 200},
            "sells too rarely": {"weeks": [0, 0, 5] + [0] * 9, "listed": 0},
            "no Jita price": {"weeks": [70] * 12, "listed": 0, "price": 0},
        }
        for name, case in cases.items():
            with self.subTest(name):
                EveMarketInferredSale.objects.all().delete()
                self.loc.evemarketitemorder_set.all().delete()
                self.prices[519] = case.get("price", 1000)
                self._sell(self.gyro, *case["weeks"])
                if case["listed"]:
                    self._list(self.gyro, case["listed"], 1100)
                self.assertFalse(
                    self._items()["Gyrostabilizer II"]["to_bring"]
                )

    def test_markup_is_what_buyers_paid_over_jita(self):
        self._sell(self.gyro, 10)
        EveMarketInferredSale.objects.update(price=1280)
        row = self._items()["Gyrostabilizer II"]
        self.assertEqual(row["isk_30d"], 12_800)
        self.assertEqual(row["markup_30d"], 28)
        self.assertIsNone(self._items()["Heat Sink II"]["markup_30d"])

    def test_queries_do_not_grow_with_the_list(self):
        with CaptureQueriesContext(connection) as few:
            build_seeding_items(self.loc)
        for number in range(5):
            self._type(9000 + number, f"Module {number}")
        self.fit.eft_format += "".join(
            f"\nModule {number}" for number in range(5)
        )
        self.fit.save()
        with CaptureQueriesContext(connection) as many:
            self.assertEqual(len(build_seeding_items(self.loc)["items"]), 9)
        self.assertEqual(len(many), len(few))

    def test_opened_item(self):
        self._sell(self.gyro, 5, 6, 0, 0, 0, 0, 0, 0, 0, 0, 7)
        for price, units in ((1100, 5), (1100, 6), (1300, 1)):
            self._list(self.gyro, units, price)
        detail = seeding_item_detail(self.loc, 519)
        self.assertEqual(
            [detail[f"sold_{days}d"] for days in (3, 7, 30, 90)],
            [5, 5, 11, 18],
        )
        self.assertEqual(
            detail["on_sale"],
            [{"price": 1100, "units": 11}, {"price": 1300, "units": 1}],
        )
        self.assertEqual(
            [fit["fitting_id"] for fit in detail["used_on"]], [self.fit.id]
        )

    def test_api_adds_an_item_no_fit_uses(self):
        paste = self._type(28668, "Nanite Repair Paste")
        self._list(paste, 5, 100)
        plain = self.client.get(f"{BASE_URL}/items").json()
        self.assertEqual(len(plain["items"]), 4)
        added = self.client.get(f"{BASE_URL}/items?item=28668").json()
        self.assertEqual(added["items"][0]["item_name"], "Nanite Repair Paste")
        self.assertEqual(len(added["items"]), 5)
        listed = self.client.get(f"{BASE_URL}/items?item=519").json()
        self.assertEqual(len(listed["items"]), 4)

        detail = self.client.get(f"{BASE_URL}/items/28668").json()
        self.assertEqual(detail["used_on"], [])
        self.assertEqual(
            self.client.get(f"{BASE_URL}/items/404").status_code, 404
        )


class SeedingWantedItemsTestCase(SeedingFixtures):
    def _want(self, eve_type, quantity):
        EveMarketItemExpectation.objects.create(
            item=eve_type, location=self.loc, quantity=quantity
        )

    def test_an_item_is_to_bring_until_the_amount_wanted_is_listed(self):
        # Never sold here, so only the amount can ask for it.
        self._want(self.gyro, 100)
        self._list(self.gyro, 99, 1000)
        row = self._items()["Gyrostabilizer II"]
        self.assertEqual((row["wanted"], row["to_bring"]), (100, True))
        self._list(self.gyro, 1, 1000)
        self.assertFalse(self._items()["Gyrostabilizer II"]["to_bring"])

    def test_an_item_on_no_fit_is_listed_when_we_ask_for_it(self):
        depot = self._type(33474, "Mobile Depot")
        self.assertNotIn("Mobile Depot", self._items())
        self._want(depot, 150)
        row = self._items()["Mobile Depot"]
        self.assertEqual(row["used_on"], [])
        self.assertTrue(row["to_bring"])

    def test_no_amount_set(self):
        self.assertIsNone(self._items()["Gyrostabilizer II"]["wanted"])


class SeedingMarketsTestCase(SeedingFixtures):
    def _markets(self):
        return self.client.get(f"{BASE_URL}/markets").json()

    def test_home_only_when_we_are_not_deployed(self):
        self.assertEqual(
            self._markets(),
            [{"key": "staging", "name": "Amamake", "tracked": True}],
        )

    def _deploy(self, **fields):
        """Assah, which only the alliance may know about."""
        EveLocation.objects.filter(pk=self.loc.pk).update(staging_active=True)
        # A lower id than home: home must still be the first market.
        location = EveLocation.objects.create(
            location_id=50,
            location_name="Assah VI",
            short_name="Assah",
            solar_system_id=3,
            solar_system_name="Assah",
            deployment_active=True,
            audience=EveLocation.AUDIENCE_ALLIANCE,
            **fields,
        )
        cache.clear()
        return location

    def _member(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                codename="view_evestructure",
                content_type__app_label="structures",
            )
        )
        grant_fitting_buy_orders(self.user)
        return {"HTTP_AUTHORIZATION": f"Bearer {make_token(self.user)}"}

    def test_a_member_switches_to_the_deployment_by_name(self):
        staging = self._deploy()
        member = self._member()
        markets = self.client.get(f"{BASE_URL}/markets", **member).json()
        self.assertEqual(
            markets,
            [
                {"key": "staging", "name": "Amamake", "tracked": True},
                {"key": "deployment", "name": "Assah", "tracked": False},
            ],
        )
        paths = ("items", "items/519", "fits", "report")
        for path in paths:
            url = f"{BASE_URL}/{path}?market=deployment"
            self.assertEqual(
                self.client.get(url, **member).status_code, 404, path
            )

        EveLocation.objects.filter(pk=staging.pk).update(market_active=True)
        for path in ("items", "fits", "report"):
            url = f"{BASE_URL}/{path}?market=deployment"
            self.assertEqual(
                self.client.get(url, **member).json()["location_name"],
                "Assah",
            )

    def test_the_markets_follow_our_locations_when_they_move(self):
        """Assah becomes our staging and Amamake the deployment."""
        assah = self._deploy(market_active=True)
        member = self._member()
        EveLocation.objects.filter(pk=self.loc.pk).update(
            staging_active=False,
            deployment_active=True,
            audience=EveLocation.AUDIENCE_ALLIANCE,
        )
        EveLocation.objects.filter(pk=assah.pk).update(
            staging_active=True,
            deployment_active=False,
            audience=EveLocation.AUDIENCE_PUBLIC,
        )
        cache.clear()
        markets = self.client.get(f"{BASE_URL}/markets", **member).json()
        self.assertEqual(
            markets,
            [
                {"key": "staging", "name": "Assah", "tracked": True},
                {"key": "deployment", "name": "Amamake", "tracked": True},
            ],
        )
        for market, name in (("staging", "Assah"), ("deployment", "Amamake")):
            fits = self.client.get(
                f"{BASE_URL}/fits?market={market}", **member
            ).json()
            self.assertEqual(fits["location_name"], name)

    def test_nobody_else_learns_of_the_deployment(self):
        self._deploy(market_active=True)
        member = self._member()
        # A member's look must not be cached for the next visitor.
        for path in ("items", "fits", "report"):
            url = f"{BASE_URL}/{path}?market=deployment"
            self.assertEqual(self.client.get(url, **member).status_code, 200)
            # Contracts are refused before the market is looked up.
            refused = 403 if path == "fits" else 404
            self.assertEqual(self.client.get(url).status_code, refused)
        self.assertEqual(
            self._markets(),
            [{"key": "staging", "name": "Amamake", "tracked": True}],
        )
        url = f"{BASE_URL}/items/519?market=deployment"
        self.assertEqual(
            self.client.get(url).json()["detail"],
            "We don't track this market.",
        )
        url = f"{BASE_URL}/fits/{self.fit.pk}?market=deployment"
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_a_stale_session_still_sees_home(self):
        stale = {"HTTP_AUTHORIZATION": "Bearer nonsense"}
        response = self.client.get(f"{BASE_URL}/items", **stale)
        self.assertEqual(response.status_code, 200)

    def test_home_is_never_the_deployment(self):
        EveLocation.objects.filter(pk=self.loc.pk).update(
            staging_active=True, market_active=False
        )
        EveLocation.objects.create(
            location_id=50,
            location_name="Assah VI",
            short_name="Assah",
            solar_system_id=3,
            solar_system_name="Assah",
            deployment_active=True,
            market_active=True,
        )
        self.assertEqual(
            self._markets()[0],
            {"key": "staging", "name": "", "tracked": False},
        )
        for url in (f"{BASE_URL}/items", "/api/market/restock/items"):
            self.assertEqual(self.client.get(url).status_code, 404)


class SeedingFitsTestCase(SeedingFixtures):
    def _sold(self, number, days_ago, price):
        return (
            self._contract(
                self.fit,
                number,
                status="finished",
                completed_at=self.now - timedelta(days=days_ago),
            )
            .__class__.objects.filter(pk=number)
            .update(price=price)
        )

    def _fits(self):
        return build_seeding_fits(self.loc)["fits"]

    def test_a_wanted_fit_nobody_sells(self):
        self._expect(self.fit)
        for number, days, price in ((1, 2, 14_000), (2, 40, 18_000)):
            self._sold(number, days, price)
        self._sold(3, 200, 90_000)
        self._sold(4, 60, 16_000)

        (row,) = self._fits()

        self.assertTrue(row["missing"])
        self.assertEqual(row["jita_price"], 13_000)
        self.assertEqual(row["isk_30d"], 14_000)
        self.assertEqual(row["markup_30d"], 8)
        self.assertEqual(
            [row[f"sold_{days}d"] for days in (7, 30, 90, 365)], [1, 1, 3, 4]
        )
        self.assertEqual(row["usual_price"], 16_000)
        # 20% over Jita is less than what it usually goes for.
        self.assertEqual(row["sell_at"], 15_600)
        self.assertEqual(row["chance"], "medium")
        self.assertEqual(row["parts"][0]["item_name"], "Wolf")

    def test_a_fit_is_missing_until_the_amount_wanted_is_up(self):
        EveMarketContractExpectation.objects.create(
            fitting=self.fit, location=self.loc, quantity=3
        )
        for number in (1, 2):
            self._contract(self.fit, number, status="outstanding")
        (row,) = self._fits()
        self.assertEqual(
            (row["wanted"], row["listed"], row["missing"]), (3, 2, True)
        )
        self._contract(self.fit, 3, status="outstanding")
        (row,) = self._fits()
        self.assertFalse(row["missing"])

    def test_a_contract_that_differs_from_its_fit_counts_with_a_warning(self):
        self._expect(self.fit, 5)
        for number, score in (
            (1, 1.0),
            (2, 0.8),
            (3, 0.7999),
            (4, 0.57),
            # Not read yet.
            (5, None),
        ):
            self._contract(
                self.fit, number, status="outstanding", match_score=score
            )
        (row,) = self._fits()
        self.assertEqual((row["listed"], row["missing"]), (5, False))
        self.assertEqual(
            (row["mismatched"], row["match_low"], row["match_high"]),
            (2, 57, 79),
        )
        detail = self.client.get(
            f"{BASE_URL}/fits/{self.fit.id}",
            headers=self._auth(self._member()),
        ).json()
        self.assertEqual((detail["listed"], detail["mismatched"]), (5, 2))

    def test_contracts_that_match_their_fit_have_no_warning(self):
        self._contract(self.fit, 1, status="outstanding", match_score=0.97)
        (row,) = self._fits()
        self.assertEqual(
            (row["mismatched"], row["match_low"], row["match_high"]),
            (0, None, None),
        )

    def test_a_fit_nobody_asked_for_is_not_missing(self):
        self._sold(1, 2, 14_000)
        (row,) = self._fits()
        self.assertIsNone(row["wanted"])
        self.assertFalse(row["missing"])

    def test_a_part_without_a_jita_price_is_not_known(self):
        self._expect(self.fit)
        self._sold(1, 2, 14_000)
        del self.prices[5975]
        (row,) = self._fits()
        self.assertIsNone(row["jita_price"])
        self.assertIsNone(row["markup_30d"])

    def test_opened_fit_counts_sellers_and_skips_expired(self):
        doctrine = EveDoctrine.objects.create(name="Wolf Pack")
        EveDoctrineFitting.objects.create(
            doctrine=doctrine, fitting=self.fit, role="primary"
        )
        EveCharacter.objects.create(character_id=1, character_name="Tovil")
        for number in (1, 2):
            self._contract(self.fit, number, status="outstanding")
        self._contract(
            self.fit,
            3,
            status="outstanding",
            expires_at=self.now - timedelta(hours=1),
        )
        detail = seeding_fit_detail(self.loc, self.fit.id)
        self.assertEqual(detail["listed"], 2)
        self.assertFalse(detail["missing"])
        self.assertEqual(detail["doctrines"], ["Wolf Pack"])
        self.assertEqual(
            detail["sellers"],
            [
                {
                    "entity_id": 1,
                    "entity_type": "character",
                    "name": "Tovil",
                    "contracts": 2,
                }
            ],
        )
        member = self._auth(self._member())

        def get(path):
            return self.client.get(f"{BASE_URL}/{path}", headers=member)

        self.assertEqual(get(f"fits/{self.fit.id}").json()["listed"], 2)
        self.assertEqual(get("fits/0").status_code, 404)
        self.assertEqual(len(get("fits").json()["fits"]), 1)


class SeedingOrdersTestCase(SeedingFixtures):
    def setUp(self):
        super().setUp()
        self.kara = self._member()
        self._sell(self.gyro, *[70] * 12)
        self._list(self.gyro, 40, 1100)
        self._expect(self.fit)

    def _orders(self, user):
        response = self.client.get(
            f"{BASE_URL}/orders", headers=self._auth(user)
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def _save(self, user, *lines, **payload):
        return self._post("orders", user, lines=list(lines), **payload)

    def _patch_order(self, user, order_id, **payload):
        return self.client.patch(
            f"{BASE_URL}/orders/{order_id}",
            data=payload,
            content_type="application/json",
            headers=self._auth(user),
        )

    def test_quote_suggests_an_amount_and_counts_tax_and_freight(self):
        self._freight()
        quote = self._post("quote", self.kara, lines=[{"type_id": 519}]).json()
        (line,) = quote["lines"]
        self.assertEqual(line["quantity"], 10)
        self.assertEqual(line["sell_at"], 1100)
        # 10 x (1,100 less 3.37% tax, less 1,000 in Jita).
        self.assertEqual(line["makes"], 629)
        self.assertEqual(quote["buy"], 10_000)
        self.assertEqual(quote["freight"], 1_000_000)
        self.assertEqual(quote["makes_by_self"], 629)
        self.assertEqual(quote["makes_by_freight"], 629 - 1_000_000)
        self.assertEqual(quote["jita_list"], "Gyrostabilizer II 10")

    def test_quote_takes_fits_apart_and_adds_the_same_parts_up(self):
        quote = self._post(
            "quote",
            self.kara,
            lines=[
                {"type_id": 519, "quantity": 5},
                {"fitting_id": self.fit.id, "quantity": 2},
            ],
        ).json()
        self.assertEqual(quote["buy"], 5_000 + 2 * 13_000)
        self.assertIn("Gyrostabilizer II 7", quote["jita_list"].split("\n"))
        self.assertIn("Wolf 2", quote["jita_list"].split("\n"))
        # No alliance route: only hauling it yourself.
        self.assertIsNone(quote["freight"])
        self.assertIsNone(quote["makes_by_freight"])
        self.assertIsNotNone(quote["makes_by_self"])

    def test_quote_is_not_known_when_a_part_has_no_price(self):
        del self.prices[5975]
        quote = self._post(
            "quote",
            self.kara,
            lines=[{"type_id": 519}, {"fitting_id": self.fit.id}],
        ).json()
        self.assertIsNone(quote["buy"])
        self.assertIsNone(quote["makes_by_self"])
        self.assertIsNotNone(quote["lines"][0]["makes"])

    def test_refuses_bad_lines(self):
        for lines, status in (
            ([], 400),
            ([{}], 400),
            ([{"type_id": 519, "fitting_id": self.fit.id}], 400),
            ([{"type_id": 519}, {"type_id": 519}], 400),
            ([{"type_id": 519, "quantity": 0}], 400),
            ([{"type_id": 519, "quantity": 1_000_001}], 400),
            ([{"type_id": 1 + number} for number in range(101)], 400),
            ([{"type_id": 404}], 404),
            ([{"fitting_id": 404}], 404),
        ):
            with self.subTest(lines=lines[:2]):
                self.assertEqual(
                    self._save(self.kara, *lines).status_code, status
                )
        self.assertFalse(MarketSeedingOrder.objects.exists())

    def test_everyone_sees_the_order_and_only_its_owner_the_isk(self):
        self._freight()
        self._save(self.kara, {"type_id": 519, "quantity": 25})
        tovil = self._member("tovil", 1002)
        self._save(tovil, {"fitting_id": self.fit.id})

        mine, theirs = self._orders(tovil)

        self.assertTrue(mine["is_mine"])
        self.assertEqual(mine["haul"], "freight")
        self.assertEqual(mine["quote"]["buy"], 13_000)
        self.assertEqual(mine["lines"][0]["icon_type_id"], 11371)
        self.assertEqual(theirs["character_name"], "Kara Voss")
        self.assertEqual(theirs["character_id"], 1001)
        self.assertEqual(theirs["lines"][0]["name"], "Gyrostabilizer II")
        self.assertEqual(theirs["lines"][0]["quantity"], 25)
        self.assertIsNone(theirs["quote"])
        self.assertIsNone(theirs["haul"])

    def test_saving_again_replaces_the_order_and_restarts_its_days(self):
        first = self._save(self.kara, {"type_id": 519}).json()["id"]
        MarketSeedingOrder.objects.update(
            expires_at=timezone.now() + timedelta(hours=1)
        )
        again = self._save(self.kara, {"type_id": 5975, "quantity": 3})
        self.assertEqual(again.json()["id"], first)
        (order,) = self._orders(self.kara)
        self.assertEqual([line["type_id"] for line in order["lines"]], [5975])
        self.assertGreater(
            MarketSeedingOrder.objects.get().expires_at,
            timezone.now() + timedelta(days=2),
        )

    def test_an_order_lapses_after_its_3_days(self):
        first = self._save(self.kara, {"type_id": 519}).json()["id"]
        MarketSeedingOrder.objects.update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        self.assertEqual(self._orders(self.kara), [])
        self.assertEqual(
            self._patch_order(self.kara, first, status="listed").status_code,
            404,
        )
        self.assertNotEqual(
            self._save(self.kara, {"type_id": 519}).json()["id"], first
        )

    def test_owner_changes_the_haul_and_closes_the_order(self):
        self._freight()
        for status in ("listed", "cancelled"):
            order_id = self._save(self.kara, {"type_id": 519}).json()["id"]
            changed = self._patch_order(self.kara, order_id, haul="self")
            self.assertEqual(changed.status_code, 204)
            self.assertEqual(self._orders(self.kara)[0]["haul"], "self")
            closed = self._patch_order(self.kara, order_id, status=status)
            self.assertEqual(closed.status_code, 204)
            self.assertEqual(self._orders(self.kara), [])
            order = MarketSeedingOrder.objects.get(pk=order_id)
            self.assertEqual(order.status, status)
            self.assertIsNotNone(order.closed_at)

    def test_nobody_else_can_change_an_order(self):
        order_id = self._save(self.kara, {"type_id": 519}).json()["id"]
        tovil = self._member("tovil", 1002)
        response = self._patch_order(tovil, order_id, status="cancelled")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            MarketSeedingOrder.objects.get().status, SeedingOrderStatus.OPEN
        )

    def test_members_only(self):
        self._save(self.kara, {"type_id": 519})
        guest = User.objects.create(username="guest")
        lines = [{"type_id": 519}]
        self.assertEqual(
            self.client.get(
                f"{BASE_URL}/orders", headers=self._auth(guest)
            ).status_code,
            403,
        )
        for path in ("orders", "quote"):
            response = self._post(path, guest, lines=lines)
            self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.client.get(f"{BASE_URL}/orders").status_code, 401
        )

    def test_a_fit_taken_off_the_site_stays_on_the_order_unpriced(self):
        self._save(self.kara, {"fitting_id": self.fit.id}, {"type_id": 519})
        self.fit.delete()
        cache.clear()
        (order,) = self._orders(self.kara)
        self.assertEqual(len(order["lines"]), 2)
        self.assertEqual(
            [line["type_id"] for line in order["quote"]["lines"]], [519]
        )

    def test_an_order_with_nothing_on_it_is_left_out(self):
        self._save(self.kara, {"type_id": 519})
        MarketSeedingOrder.objects.get().lines.all().delete()
        self.assertEqual(self._orders(self.kara), [])

    def test_other_pilots_add_no_queries(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                self._orders(self.kara)
            return len(queries)

        self._save(self._member("a", 2001), {"type_id": 519})
        self._orders(self.kara)
        one = count()
        for number in range(3):
            self._save(
                self._member(f"b{number}", 3000 + number), {"type_id": 519}
            )
        self.assertEqual(count(), one)

    def test_a_big_haul_is_split_over_contracts(self):
        route = self._freight(max_collateral=1_000_000)
        self.assertEqual(freight_isk(route, 10, 1_000_000), 1_000_000)
        self.assertEqual(freight_isk(route, 10, 2_500_000), 3_000_000)
        self.assertEqual(freight_isk(route, 0, 0), 1_000_000)


class SeedingReportTestCase(SeedingFixtures):
    until = datetime(2026, 12, 23, tzinfo=dt_timezone.utc)

    def _sale(self, days_ago, *, checks=4, price=1200, item=None):
        for check in range(checks):
            EveMarketInferredSale.objects.create(
                location=self.loc,
                item=item or self.gyro,
                quantity=1,
                price=price,
                inferred_at=self.until
                - timedelta(days=days_ago)
                + timedelta(hours=check),
                reason=EveMarketInferredSale.REASON_SELLOUT,
            )

    def test_thirty_full_days_with_the_short_ones_marked(self):
        for days_ago in range(1, 31):
            if days_ago == 5:
                continue
            self._sale(days_ago, checks=2 if days_ago == 3 else 4)
        self._sale(0)  # Today isn't over.
        self._sale(31)

        report = build_seeding_report(self.loc, self.until)

        self.assertEqual(len(report["days"]), 30)
        self.assertEqual(report["days"][0]["date"], "2026-11-23")
        self.assertEqual(report["days"][-1]["date"], "2026-12-22")
        self.assertEqual(
            [day["date"] for day in report["days"] if day["missing_data"]],
            ["2026-12-18", "2026-12-20"],
        )
        self.assertEqual(report["isk"], (28 * 4 + 2) * 1200)
        self.assertEqual(report["markup"], 20)
        self.assertEqual(report["by_type"][0]["item_type"], "modules")
        self.assertEqual(
            report["top_items"][0]["item_name"], "Gyrostabilizer II"
        )

    def test_unpriced_items_count_as_sold_but_not_in_the_markup(self):
        self._sale(1, price=1200)
        self._sale(1, price=9_999, item=self.heat_sink)
        del self.prices[5975]
        report = build_seeding_report(self.loc, self.until)
        self.assertEqual(report["markup"], 20)
        self.assertEqual(report["isk"], 4 * (1200 + 9_999))

    def test_nothing_sold(self):
        report = self.client.get(f"{BASE_URL}/report").json()
        self.assertEqual(report["isk"], 0)
        self.assertIsNone(report["markup"])
        self.assertEqual(len(report["days"]), 30)
        self.assertFalse(any(day["missing_data"] for day in report["days"]))
