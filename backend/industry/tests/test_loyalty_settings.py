"""LP price Settings endpoints: permissions, writes, price history, audit."""

from django.contrib.auth.models import Permission, User
from django.test import Client

from app.test import TestCase
from app.testing import auth_headers
from audit.models import AuditEntry
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointPriceHistory,
)

BASE = "/api/industry/loyalty/settings"


class LoyaltySettingsTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        # The TLF row is seeded by a migration.
        self.currency, _ = IndustryLoyaltyPoint.objects.get_or_create(
            corporation_id=1000182,
            defaults={"name": "Tribal Liberation Force"},
        )
        self.currency.default_isk_per_lp = 700
        self.currency.save()
        IndustryLoyaltyPointPriceHistory.objects.all().delete()
        self.manager = User.objects.create(username="lp_manager")
        self.manager.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="industry",
                codename="change_industryloyaltypoint",
            )
        )

    def _call(self, method, path, user, data=None):
        return getattr(self.client, method)(
            f"{BASE}{path}",
            data=data,
            content_type="application/json",
            **auth_headers(user),
        )

    def _patch(self, **body):
        return self._call(
            "patch", f"/currencies/{self.currency.id}", self.manager, body
        )

    def _mine(self):
        return next(
            c
            for c in self._call("get", "", self.manager).json()
            if c["id"] == self.currency.id
        )

    def test_plain_pilot_is_refused(self):
        for method, path in (
            ("get", ""),
            ("patch", f"/currencies/{self.currency.id}"),
        ):
            with self.subTest(method):
                response = self._call(method, path, self.user, {})
                self.assertEqual(response.status_code, 403)
        self.assertEqual(AuditEntry.objects.count(), 0)

    def test_the_approved_prices_are_there_to_start(self):
        """Set by migration 0070."""
        mine = self._mine()
        self.assertEqual(750, mine["sell_isk_per_lp"])
        self.assertEqual(
            [[5_000_000, 740], [10_000_000, 725]],
            [[*d.values()] for d in mine["volume_discounts"]],
        )

    def test_repricing_writes_history_and_audit(self):
        response = self._patch(default_isk_per_lp=690, sell_isk_per_lp=760)
        self.assertEqual(response.status_code, 200)
        history = IndustryLoyaltyPointPriceHistory.objects.filter(
            loyalty_point=self.currency
        )
        self.assertEqual(
            {("standard", 700, 690), ("selling", 750, 760)},
            {(h.tier, h.old_isk_per_lp, h.new_isk_per_lp) for h in history},
        )
        self.assertTrue(all(h.changed_by == self.manager for h in history))
        entry = AuditEntry.objects.get()
        self.assertEqual(entry.user, self.manager)
        self.assertIn("default_isk_per_lp 700 -> 690", entry.summary)

    def test_discounts_are_replaced_in_order_and_audited(self):
        response = self._patch(
            volume_discounts=[
                {"from_lp": 20_000_000, "isk_per_lp": 720},
                {"from_lp": 1_000_000, "isk_per_lp": 745},
            ]
        )
        self.assertEqual(200, response.status_code, response.json())
        self.assertEqual(
            [1_000_000, 20_000_000],
            [d["from_lp"] for d in response.json()["volume_discounts"]],
        )
        self.assertEqual(
            response.json()["volume_discounts"],
            self._mine()["volume_discounts"],
        )
        self.assertIn("volume_discounts", AuditEntry.objects.get().summary)
        self._patch(volume_discounts=[])
        self.assertEqual([], self._mine()["volume_discounts"])

    def test_leaving_the_discounts_out_keeps_them(self):
        self._patch(conversion_fee_percent=12)
        self.assertEqual(2, len(self._mine()["volume_discounts"]))

    def test_prices_that_cannot_be_right_are_refused(self):
        def rows(*pairs):
            return [{"from_lp": lp, "isk_per_lp": rate} for lp, rate in pairs]

        for body, says in (
            ({"sell_isk_per_lp": 699}, "less than we pay"),
            ({"default_isk_per_lp": 726}, "less than we pay"),
            ({"sell_isk_per_lp": 740}, "less than 740"),
            ({"volume_discounts": rows((5, 750))}, "less than 750"),
            ({"volume_discounts": rows((5, 730), (9, 740))}, "less than 730"),
            ({"volume_discounts": rows((5, 699))}, "less than we pay"),
            ({"volume_discounts": rows((5, 740), (5, 730))}, "same LP"),
        ):
            with self.subTest(body):
                response = self._patch(**body)
                self.assertEqual(400, response.status_code)
                self.assertIn(says, response.json()["detail"])
        for body in (
            {"sell_isk_per_lp": 0},
            {"volume_discounts": rows((0, 740))},
            {"volume_discounts": rows(*((n, 740) for n in range(1, 12)))},
        ):
            with self.subTest(body):
                self.assertEqual(422, self._patch(**body).status_code)
        self.assertEqual(750, self._mine()["sell_isk_per_lp"])
        self.assertFalse(AuditEntry.objects.exists())

    def test_selling_can_be_paused(self):
        self.assertFalse(self._patch(allow_buy=False).json()["allow_buy"])
