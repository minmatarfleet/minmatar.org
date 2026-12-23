from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, TestCase
from django.urls import reverse

from industry.admin_views import industry_loyalty_home_view
from industry.forms import IndustryLoyaltyPointAccountAdminForm
from industry.helpers.lp_ledger import account_balance, post_ledger_entry
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointAccount,
    IndustryLoyaltyPointLedgerEntry,
    IndustryLoyaltyPointMarketOrder,
    IndustryLoyaltyPointPriceHistory,
)

User = get_user_model()
TLIB_CORP_ID = 1000182


class LpAccountAdminFormTestCase(TestCase):
    def setUp(self):
        self.currency, _ = IndustryLoyaltyPoint.objects.update_or_create(
            corporation_id=TLIB_CORP_ID,
            defaults={
                "name": "Tribal Liberation Force",
                "default_isk_per_lp": 800,
                "is_active": True,
            },
        )
        self.account = IndustryLoyaltyPointAccount.objects.create(
            loyalty_point=self.currency,
            name="Alliance pot",
            role=IndustryLoyaltyPointAccount.Role.STOCKPILE,
            isk_per_lp=840,
        )

    def test_post_credit_via_form(self):
        form = IndustryLoyaltyPointAccountAdminForm(
            data={
                "loyalty_point": self.currency.pk,
                "name": self.account.name,
                "role": self.account.role,
                "isk_per_lp": 840,
                "corporation_name": "",
                "is_active": True,
                "notes": "",
                "ledger_direction": "credit",
                "ledger_quantity": 200000,
                "ledger_isk_per_lp": 825,
                "ledger_notes": "order A",
            },
            instance=self.account,
        )
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        entry = form.post_ledger_if_requested()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.amount, 200000)
        self.assertEqual(entry.isk_per_lp, 825)
        self.assertEqual(account_balance(self.account), 200000)

    def test_debit_overdraft_fails_clean(self):
        post_ledger_entry(self.account, 10_000, 825)
        form = IndustryLoyaltyPointAccountAdminForm(
            data={
                "loyalty_point": self.currency.pk,
                "name": self.account.name,
                "role": self.account.role,
                "isk_per_lp": 840,
                "corporation_name": "",
                "is_active": True,
                "notes": "",
                "ledger_direction": "debit",
                "ledger_quantity": 50_000,
                "ledger_isk_per_lp": 840,
                "ledger_notes": "",
            },
            instance=self.account,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("ledger_quantity", form.errors)


class LpAdminViewsTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(
            username="lp_admin",
            email="lp_admin@example.com",
            password="test",
        )
        self.client.force_login(self.user)
        self.currency, _ = IndustryLoyaltyPoint.objects.update_or_create(
            corporation_id=TLIB_CORP_ID,
            defaults={
                "name": "Tribal Liberation Force",
                "default_isk_per_lp": 800,
                "is_active": True,
            },
        )
        self.account = IndustryLoyaltyPointAccount.objects.create(
            loyalty_point=self.currency,
            name="Alliance pot",
            role=IndustryLoyaltyPointAccount.Role.STOCKPILE,
            isk_per_lp=840,
        )

    def test_loyalty_point_change_page_loads(self):
        url = reverse(
            "admin:industry_industryloyaltypoint_change",
            args=[self.currency.pk],
        )
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Alliance pot")
        self.assertContains(response, "default_isk_per_lp")
        self.assertContains(response, 'name="express_isk_per_lp"')

    def test_account_change_page_has_post_ledger_fields(self):
        url = reverse(
            "admin:industry_industryloyaltypointaccount_change",
            args=[self.account.pk],
        )
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Post ledger entry")
        self.assertContains(response, "ledger_quantity")
        self.assertContains(response, "Remaining lots")

    def test_account_post_credit_from_change_view(self):
        url = reverse(
            "admin:industry_industryloyaltypointaccount_change",
            args=[self.account.pk],
        )
        response = self.client.post(
            url,
            {
                "loyalty_point": self.currency.pk,
                "name": self.account.name,
                "role": self.account.role,
                "isk_per_lp": 840,
                "corporation_name": "",
                "is_active": "on",
                "notes": "",
                "ledger_direction": "credit",
                "ledger_quantity": "100000",
                "ledger_isk_per_lp": "850",
                "ledger_notes": "buy order",
                "contacts-TOTAL_FORMS": "0",
                "contacts-INITIAL_FORMS": "0",
                "contacts-MIN_NUM_FORMS": "0",
                "contacts-MAX_NUM_FORMS": "1000",
                "volume_discounts-TOTAL_FORMS": "0",
                "volume_discounts-INITIAL_FORMS": "0",
                "price_history-TOTAL_FORMS": "0",
                "price_history-INITIAL_FORMS": "0",
                "price_history-MIN_NUM_FORMS": "0",
                "price_history-MAX_NUM_FORMS": "1000",
                "ledger_entries-TOTAL_FORMS": "0",
                "ledger_entries-INITIAL_FORMS": "0",
                "ledger_entries-MIN_NUM_FORMS": "0",
                "ledger_entries-MAX_NUM_FORMS": "1000",
                "_continue": "Save and continue editing",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(account_balance(self.account), 100000)
        entry = IndustryLoyaltyPointLedgerEntry.objects.get(
            account=self.account
        )
        self.assertEqual(entry.amount, 100000)
        self.assertEqual(entry.isk_per_lp, 850)

    def test_ledger_add_page_loads(self):
        url = reverse("admin:industry_industryloyaltypointledgerentry_add")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Direction")
        self.assertContains(response, "LP quantity")

    def test_ledger_add_posts_credit(self):
        url = reverse("admin:industry_industryloyaltypointledgerentry_add")
        response = self.client.post(
            url,
            {
                "account": self.account.pk,
                "direction": "credit",
                "quantity": "250000",
                "isk_per_lp": "825",
                "notes": "admin add",
                "_continue": "Save and continue editing",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(account_balance(self.account), 250000)
        entry = IndustryLoyaltyPointLedgerEntry.objects.get(
            account=self.account
        )
        self.assertEqual(entry.amount, 250000)
        self.assertEqual(entry.isk_per_lp, 825)
        self.assertEqual(entry.notes, "admin add")
        self.assertEqual(entry.created_by, self.user)
        self.assertEqual(
            IndustryLoyaltyPointLedgerEntry.objects.filter(
                account=self.account
            ).count(),
            1,
        )

    def test_ledger_change_page_loads(self):
        entry = post_ledger_entry(
            self.account,
            100_000,
            850,
            notes="seed",
            user=self.user,
        )
        url = reverse(
            "admin:industry_industryloyaltypointledgerentry_change",
            args=[entry.pk],
        )
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Alliance pot")
        self.assertContains(response, "850")

    def test_ledger_change_updates_notes(self):
        entry = post_ledger_entry(
            self.account,
            100_000,
            850,
            notes="seed",
            user=self.user,
        )
        url = reverse(
            "admin:industry_industryloyaltypointledgerentry_change",
            args=[entry.pk],
        )
        response = self.client.post(
            url,
            {
                "notes": "updated note",
                "_continue": "Save and continue editing",
            },
        )
        self.assertEqual(response.status_code, 302)
        entry.refresh_from_db()
        self.assertEqual(entry.notes, "updated note")
        self.assertEqual(entry.amount, 100_000)
        self.assertEqual(account_balance(self.account), 100_000)

    def test_market_order_change_page_loads(self):
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=100_000,
            isk_per_lp=850,
            created_by=self.user,
        )
        url = reverse(
            "admin:industry_industryloyaltypointmarketorder_change",
            args=[order.pk],
        )
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Total ISK")
        self.assertContains(response, "Ledger entries")

    def test_loyalty_home_hub_loads(self):
        url = reverse("admin:industry_loyalty_home")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Loyalty points")
        self.assertContains(response, "Currencies")
        self.assertContains(response, "Accounts")
        self.assertContains(response, "Price history")
        self.assertContains(response, "Ledger entries")
        self.assertContains(response, "Market orders")
        self.assertContains(response, "LP store offers")
        self.assertContains(response, "Open public catalog")
        self.assertContains(response, "/industry/loyalty/offers/")

    def test_currency_change_records_price_history(self):
        url = reverse(
            "admin:industry_industryloyaltypoint_change",
            args=[self.currency.pk],
        )
        response = self.client.post(
            url,
            {
                "name": self.currency.name,
                "corporation_id": self.currency.corporation_id,
                "default_isk_per_lp": "900",
                "sell_isk_per_lp": self.currency.sell_isk_per_lp or "",
                "conversion_fee_percent": "10",
                "is_active": "on",
                "notes": "",
                "accounts-TOTAL_FORMS": "0",
                "accounts-INITIAL_FORMS": "0",
                "accounts-MIN_NUM_FORMS": "0",
                "accounts-MAX_NUM_FORMS": "1000",
                "volume_discounts-TOTAL_FORMS": "0",
                "volume_discounts-INITIAL_FORMS": "0",
                "price_history-TOTAL_FORMS": "0",
                "price_history-INITIAL_FORMS": "0",
                "price_history-MIN_NUM_FORMS": "0",
                "price_history-MAX_NUM_FORMS": "1000",
                "_continue": "Save and continue editing",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.currency.refresh_from_db()
        self.assertEqual(self.currency.default_isk_per_lp, 900)
        row = IndustryLoyaltyPointPriceHistory.objects.get(
            loyalty_point=self.currency, account=None
        )
        self.assertEqual(row.old_isk_per_lp, 800)
        self.assertEqual(row.new_isk_per_lp, 900)
        self.assertEqual(row.changed_by, self.user)

    def _post_currency_change(self, **fields):
        url = reverse(
            "admin:industry_industryloyaltypoint_change",
            args=[self.currency.pk],
        )
        return self.client.post(
            url,
            {
                "name": self.currency.name,
                "corporation_id": self.currency.corporation_id,
                "default_isk_per_lp": "800",
                "sell_isk_per_lp": self.currency.sell_isk_per_lp or "",
                "express_isk_per_lp": "",
                "conversion_fee_percent": "10",
                "is_active": "on",
                "allow_buy": "on",
                "allow_sell": "on",
                "notes": "",
                "accounts-TOTAL_FORMS": "0",
                "accounts-INITIAL_FORMS": "0",
                "accounts-MIN_NUM_FORMS": "0",
                "accounts-MAX_NUM_FORMS": "1000",
                "volume_discounts-TOTAL_FORMS": "0",
                "volume_discounts-INITIAL_FORMS": "0",
                "price_history-TOTAL_FORMS": "0",
                "price_history-INITIAL_FORMS": "0",
                "price_history-MIN_NUM_FORMS": "0",
                "price_history-MAX_NUM_FORMS": "1000",
                "_continue": "Save and continue editing",
                **fields,
            },
        )

    def test_currency_change_sets_and_clears_express_rate(self):
        response = self._post_currency_change(express_isk_per_lp="760")
        self.assertEqual(response.status_code, 302)
        self.currency.refresh_from_db()
        self.assertEqual(self.currency.express_isk_per_lp, 760)
        self.assertEqual(self.currency.default_isk_per_lp, 800)
        row = IndustryLoyaltyPointPriceHistory.objects.get(
            loyalty_point=self.currency, tier="express"
        )
        self.assertIsNone(row.old_isk_per_lp)
        self.assertEqual(row.new_isk_per_lp, 760)
        self.assertEqual(row.changed_by, self.user)

        # Clearing the field switches express off.
        response = self._post_currency_change(express_isk_per_lp="")
        self.assertEqual(response.status_code, 302)
        self.currency.refresh_from_db()
        self.assertIsNone(self.currency.express_isk_per_lp)

    def test_currency_changelist_edits_express_rate_inline(self):
        url = reverse("admin:industry_industryloyaltypoint_changelist")
        response = self.client.get(url)
        self.assertContains(response, 'name="form-0-express_isk_per_lp"')

        currencies = list(IndustryLoyaltyPoint.objects.order_by("name"))
        data = {
            "form-TOTAL_FORMS": str(len(currencies)),
            "form-INITIAL_FORMS": str(len(currencies)),
            "form-MIN_NUM_FORMS": "0",
            "form-MAX_NUM_FORMS": "1000",
            "_save": "Save",
        }
        for i, currency in enumerate(currencies):
            data.update(
                {
                    f"form-{i}-id": str(currency.pk),
                    f"form-{i}-default_isk_per_lp": str(
                        currency.default_isk_per_lp
                    ),
                    f"form-{i}-express_isk_per_lp": (
                        "745" if currency.pk == self.currency.pk else ""
                    ),
                    f"form-{i}-is_active": "on",
                    f"form-{i}-allow_buy": "on",
                    f"form-{i}-allow_sell": "on",
                }
            )
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 302)
        self.currency.refresh_from_db()
        self.assertEqual(self.currency.express_isk_per_lp, 745)

    def test_account_change_records_offer_price_history(self):
        url = reverse(
            "admin:industry_industryloyaltypointaccount_change",
            args=[self.account.pk],
        )
        response = self.client.post(
            url,
            {
                "loyalty_point": self.currency.pk,
                "name": self.account.name,
                "role": self.account.role,
                "isk_per_lp": "860",
                "corporation_name": "",
                "is_active": "on",
                "notes": "",
                "ledger_direction": "credit",
                "ledger_quantity": "",
                "ledger_isk_per_lp": "",
                "ledger_notes": "",
                "contacts-TOTAL_FORMS": "0",
                "contacts-INITIAL_FORMS": "0",
                "contacts-MIN_NUM_FORMS": "0",
                "contacts-MAX_NUM_FORMS": "1000",
                "volume_discounts-TOTAL_FORMS": "0",
                "volume_discounts-INITIAL_FORMS": "0",
                "price_history-TOTAL_FORMS": "0",
                "price_history-INITIAL_FORMS": "0",
                "price_history-MIN_NUM_FORMS": "0",
                "price_history-MAX_NUM_FORMS": "1000",
                "ledger_entries-TOTAL_FORMS": "0",
                "ledger_entries-INITIAL_FORMS": "0",
                "ledger_entries-MIN_NUM_FORMS": "0",
                "ledger_entries-MAX_NUM_FORMS": "1000",
                "_continue": "Save and continue editing",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.account.refresh_from_db()
        self.assertEqual(self.account.isk_per_lp, 860)
        row = IndustryLoyaltyPointPriceHistory.objects.get(
            account=self.account
        )
        self.assertEqual(row.old_isk_per_lp, 840)
        self.assertEqual(row.new_isk_per_lp, 860)
        self.assertEqual(row.loyalty_point, self.currency)
        self.assertEqual(row.changed_by, self.user)


class LpLoyaltyHubPermissionTestCase(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.staff = User.objects.create_user(
            username="lp-hub-viewer",
            password="test",
            is_staff=True,
            is_superuser=False,
        )
        self.view_perm = Permission.objects.get(
            codename="view_industryloyaltypoint",
            content_type=ContentType.objects.get(
                app_label="industry", model="industryloyaltypoint"
            ),
        )

    def test_loyalty_home_requires_permission(self):
        request = self.factory.get(reverse("admin:industry_loyalty_home"))
        request.user = self.staff
        with self.assertRaises(PermissionDenied):
            industry_loyalty_home_view(request)

        self.staff.user_permissions.add(self.view_perm)
        self.staff = User.objects.get(pk=self.staff.pk)
        request.user = self.staff
        response = industry_loyalty_home_view(request)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Catalog & holders")
