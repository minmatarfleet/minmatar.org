"""Rate limits on the anonymous endpoints that cost the most to answer."""

from django.core.cache import cache
from django.test import (
    Client,
    RequestFactory,
    SimpleTestCase,
    override_settings,
)

from app.testing import make_token
from app.throttles import CallerRateThrottle
from app.test import TestCase


@override_settings(API_THROTTLE_DISABLED=False, TRUSTED_PROXY_COUNT=1)
class CallerRateThrottleTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.factory = RequestFactory()

    def request(self, forwarded_for, remote="10.0.0.1"):
        return self.factory.get(
            "/", HTTP_X_FORWARDED_FOR=forwarded_for, REMOTE_ADDR=remote
        )

    def test_allows_the_rate_then_refuses(self):
        throttle = CallerRateThrottle("3/m", scope="t1")
        request = self.request("1.2.3.4")
        results = [
            CallerRateThrottle("3/m", scope="t1").allow_request(request)
            for _ in range(5)
        ]
        self.assertEqual([True, True, True, False, False], results)
        self.assertIsNotNone(throttle)

    def test_callers_and_scopes_are_counted_separately(self):
        for _ in range(3):
            CallerRateThrottle("3/m", scope="a").allow_request(
                self.request("1.1.1.1")
            )
        self.assertFalse(
            CallerRateThrottle("3/m", scope="a").allow_request(
                self.request("1.1.1.1")
            )
        )
        self.assertTrue(
            CallerRateThrottle("3/m", scope="a").allow_request(
                self.request("2.2.2.2")
            )
        )
        self.assertTrue(
            CallerRateThrottle("3/m", scope="b").allow_request(
                self.request("1.1.1.1")
            )
        )

    def test_a_forged_forwarded_for_entry_does_not_make_a_new_caller(self):
        for fake in ("9.9.9.1", "9.9.9.2", "9.9.9.3"):
            CallerRateThrottle("3/m", scope="forge").allow_request(
                self.request(f"{fake}, 1.1.1.1")
            )
        self.assertFalse(
            CallerRateThrottle("3/m", scope="forge").allow_request(
                self.request("9.9.9.4, 1.1.1.1")
            )
        )

    def test_the_test_switch_turns_it_off(self):
        with override_settings(API_THROTTLE_DISABLED=True):
            request = self.request("1.2.3.4")
            for _ in range(10):
                self.assertTrue(
                    CallerRateThrottle("1/m", scope="off").allow_request(
                        request
                    )
                )


@override_settings(API_THROTTLE_DISABLED=False)
class ExpensiveEndpointsAreThrottledTests(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)

    def hammer(self, call, limit):
        codes = [call().status_code for _ in range(limit + 1)]
        self.assertEqual(429, codes[-1], codes)
        self.assertNotIn(429, codes[:-1], codes)

    def test_appraise(self):
        self.hammer(
            lambda: Client().post(
                "/api/buyback/appraise",
                {"paste": "Tritanium 5"},
                content_type="application/json",
            ),
            30,
        )

    def test_combat_log_analysis(self):
        self.hammer(
            lambda: Client().post("/api/combatlog", "x", "text/plain"), 20
        )

    def test_planner_system(self):
        self.hammer(
            lambda: Client().get("/api/industry/planner/systems/30000142"),
            60,
        )

    def test_a_signed_in_pilot_is_counted_apart_from_the_anonymous_address(
        self,
    ):
        for _ in range(20):
            Client().post("/api/combatlog", "x", "text/plain")
        response = Client().post(
            "/api/combatlog",
            "x",
            "text/plain",
            HTTP_AUTHORIZATION=f"Bearer {make_token(self.user)}",
        )
        self.assertEqual(200, response.status_code)
