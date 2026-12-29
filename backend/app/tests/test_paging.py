"""An offset or page no list reaches is an empty page or a 422, never a 500."""

from django.contrib.auth.models import User
from django.test import Client, SimpleTestCase

from app.paging import MAX_OFFSET, clamp_offset
from app.test import TestCase
from campaigns.tests.helpers import auth_headers, make_campaign

TOO_BIG = 2**70


class ClampOffsetTests(SimpleTestCase):
    def test_keeps_an_offset_within_bounds(self):
        self.assertEqual(clamp_offset(40), 40)
        self.assertEqual(clamp_offset(-1), 0)
        self.assertEqual(clamp_offset(TOO_BIG), MAX_OFFSET)


class HugeOffsetTests(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.campaign = make_campaign()
        self.admin = User.objects.create(username="boss", is_superuser=True)

    def get(self, path):
        return self.client.get(f"/api/{path}", **auth_headers(self.admin))

    def test_lists_that_clamp_answer_an_empty_page(self):
        slug = self.campaign.slug
        for path in (
            "brs",
            f"campaigns/{slug}/killmails",
            f"campaigns/{slug}/sites",
            f"campaigns/{slug}/structure-losses",
            f"campaigns/{slug}/battles",
        ):
            for offset in (TOO_BIG, -1):
                with self.subTest(path=path, offset=offset):
                    response = self.get(f"{path}?offset={offset}")
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json(), [])

    def test_the_tribe_log_clamps_too(self):
        response = self.get(f"tribes/config-log?offset={TOO_BIG}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["changes"], [])

    def test_lists_that_validate_refuse_it(self):
        for path in (
            "freight/contracts/history",
            "freight/manage/changelog",
            "industry/loyalty/offers",
            "industry/loyalty/orders",
            "srp/v2/requests",
            "idle-assets/mine/overview",
            "buyback/ledger",
            "buyback/history",
        ):
            with self.subTest(path=path):
                self.assertEqual(
                    self.get(f"{path}?offset={TOO_BIG}").status_code, 422
                )
                self.assertLess(
                    self.get(f"{path}?offset={MAX_OFFSET}").status_code, 422
                )
