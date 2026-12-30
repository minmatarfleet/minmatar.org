"""Only Alliance and Associate pilots see the market's contracts."""

import factory
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db.models import signals

from groups.helpers.feature_access import clear_feature_cache
from groups.models import UserCommunityStatus
from market.models import MarketSeedingOrder
from market.tests.fitting_buy_access import (
    PRIORITIES,
    affiliation,
    grant_fitting_buy_orders,
)
from market.tests.test_seeding import BASE_URL, SeedingFixtures

MARKET = "/api/market"


class ContractAccessTestCase(SeedingFixtures):
    def setUp(self):
        super().setUp()
        # The features are wired to the affiliations that exist.
        for name in PRIORITIES:
            affiliation(name)
        cache.clear()
        self.addCleanup(cache.clear)
        self._expect(self.fit)
        self._contract(self.fit, 1, status="outstanding")
        self.member = self._member()
        location = self.loc.location_id
        self.urls = (
            f"{BASE_URL}/fits",
            f"{BASE_URL}/fits/{self.fit.id}",
            f"{MARKET}/restock/contracts?location_id={location}",
            f"{MARKET}/contracts?location_id={location}",
            f"{MARKET}/contracts/metrics?location_id={location}",
        )

    def _pilot(self, name, status=None):
        user = User.objects.create(username=f"{name} {status}")
        if name:
            grant_fitting_buy_orders(user, name=name)
        if status:
            with factory.django.mute_signals(signals.post_save):
                UserCommunityStatus.objects.update_or_create(
                    user=user, defaults={"status": status}
                )
            clear_feature_cache()
        return user

    def _statuses(self, user=None):
        headers = self._auth(user) if user else {}
        return {
            self.client.get(url, headers=headers).status_code
            for url in self.urls
        }

    def test_alliance_and_associate_pilots_see_them(self):
        for pilot in (
            self._pilot("Alliance"),
            self._pilot("Associate"),
            self._pilot("Alliance", "on_leave"),
        ):
            with self.subTest(pilot=pilot.username):
                self.assertEqual(self._statuses(pilot), {200})

    def test_nobody_else_does_even_from_the_cache(self):
        # A member fills the caches first.
        self.assertEqual(self._statuses(self.member), {200})
        for pilot in (
            None,
            self._pilot(None),
            self._pilot("Militia"),
            self._pilot("Guest"),
            self._pilot("Alliance", "alumni"),
        ):
            with self.subTest(pilot=pilot and pilot.username):
                self.assertEqual(self._statuses(pilot), {403})

    def test_everyone_still_sees_the_items(self):
        for path in ("items", "markets", "report"):
            with self.subTest(path=path):
                response = self.client.get(f"{BASE_URL}/{path}")
                self.assertEqual(response.status_code, 200)

    def test_a_militia_pilot_orders_items_but_no_fits(self):
        militia = self._pilot("Militia")
        fit, item = {"fitting_id": self.fit.id}, {"type_id": 519}
        for path in ("quote", "orders"):
            with self.subTest(path=path):
                refused = self._post(path, militia, lines=[item, fit])
                self.assertEqual(refused.status_code, 403)
                self.assertEqual(
                    self._post(path, militia, lines=[item]).status_code, 200
                )
        self.assertEqual(MarketSeedingOrder.objects.count(), 1)

    def test_orders_hide_other_pilots_fits(self):
        fit, item = {"fitting_id": self.fit.id}, {"type_id": 519}
        self._post("orders", self.member, lines=[item, fit])
        only_fits = self._member("tovil", 1002)
        self._post("orders", only_fits, lines=[fit])

        def orders(user):
            response = self.client.get(
                f"{BASE_URL}/orders", headers=self._auth(user)
            )
            return [len(order["lines"]) for order in response.json()]

        self.assertEqual(orders(self._pilot("Militia")), [1])
        self.assertEqual(sorted(orders(self._pilot("Associate"))), [1, 2])
