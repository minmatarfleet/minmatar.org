"""Tests for LP buyback market orders API and Discord mirror."""

import json
from datetime import timedelta
from unittest.mock import MagicMock, patch

import jwt
from django.conf import settings
from django.core.cache import cache
from django.contrib.auth.models import Group, User
from django.db import connection
from django.db.models import signals
from django.test.utils import CaptureQueriesContext
from django.test import Client
from django.utils.dateparse import parse_datetime

from app.test import TestCase as AppTestCase
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter, EveCorporation
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncPilotFeaturesCommand,
)
from groups.models import (
    AffiliationType,
    PilotFeature,
    UserAffiliation,
)
from discord.forwarding.matching import Event
from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
    DiscordUser,
)
from discord.testing import alliance_rule
from industry.helpers.lp_buyback_discord import (
    _awaiting_isk_message,
    _stalled_reminder_message,
    _awaiting_lp_message,
    notify_order_created,
    notify_order_status_changed,
    order_starter_message,
    order_thread_title,
    starter_mentions,
)
from industry.helpers.lp_buyback_discord_buttons import (
    isk_sent_custom_id,
    lp_sent_components,
    lp_sent_custom_id,
)
from industry.helpers.lp_market_orders import MAX_SELL_LP, format_lp_quantity
from industry.helpers.lp_ledger import account_balance, post_ledger_entry
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointAccount,
    IndustryLoyaltyPointLedgerEntry,
    IndustryLoyaltyPointMarketOrder,
    IndustryLoyaltyPointMarketOrderClaim,
)
from industry.tasks import (
    close_lp_buyback_discord_thread_task,
    resolve_lp_corporation_ids_task,
)
from tribes.models import Tribe, TribeGroup, TribeGroupMembership
from tribes.tests.publishing_fixtures import ROLE_ID, make_tribe_group
from users.test_service_account import grant_service_account

TLIB_CORP_ID = 1000182


class LpMarketOrderHelpersTestCase(AppTestCase):
    def test_format_lp_quantity(self):
        self.assertEqual(format_lp_quantity(2_500_000), "2.5M")
        self.assertEqual(format_lp_quantity(850_000), "850K")
        self.assertEqual(format_lp_quantity(500), "500")


class LoyaltyBuybackApiTestCase(AppTestCase):
    def setUp(self):
        super().setUp()
        signals.post_save.disconnect(
            sender=Group,
            dispatch_uid="group_post_save",
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through,
            dispatch_uid="user_group_changed",
        )
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_private_data",
        )
        clear_feature_cache()
        self.client = Client()
        self.character = EveCharacter.objects.create(
            character_id=999501,
            character_name="LP Seller",
            user=self.user,
        )
        set_primary_character(self.user, self.character)

        self.currency, _ = IndustryLoyaltyPoint.objects.update_or_create(
            corporation_id=TLIB_CORP_ID,
            defaults={
                "name": "Tribal Liberation Force",
                "default_isk_per_lp": 800,
                "is_active": True,
            },
        )
        for corp_id, name in (
            (1000179, "24th Imperial Crusade"),
            (1000180, "State Protectorate"),
            (1000181, "Federal Defense Union"),
        ):
            IndustryLoyaltyPoint.objects.update_or_create(
                corporation_id=corp_id,
                defaults={
                    "name": name,
                    "default_isk_per_lp": 800,
                    "is_active": True,
                },
            )

        self.stockpile = IndustryLoyaltyPointAccount.objects.create(
            loyalty_point=self.currency,
            name="FL33T TLIB pot",
            role=IndustryLoyaltyPointAccount.Role.STOCKPILE,
        )
        post_ledger_entry(self.stockpile, 100_000, 800)

        affiliation_group = Group.objects.create(name="Alliance LP Test")
        affiliation = AffiliationType.objects.create(
            name="Alliance",
            group=affiliation_group,
            priority=910,
            default=False,
        )
        UserAffiliation.objects.create(user=self.user, affiliation=affiliation)

        self.manager = User.objects.create(username="conversion")
        manager_char = EveCharacter.objects.create(
            character_id=999502,
            character_name="LP Buyer",
            user=self.manager,
        )
        set_primary_character(self.manager, manager_char)
        manager_payload = {"user_id": self.manager.id}
        self.manager_token = jwt.encode(
            manager_payload, settings.SECRET_KEY, algorithm="HS256"
        )

        tribe = Tribe.objects.create(
            name="Supply", slug="supply", chief=self.manager
        )
        self.lp_tribe_group = TribeGroup.objects.create(
            tribe=tribe,
            name="Loyalty Points",
            code="supply.loyalty-points",
        )
        TribeGroupMembership.objects.create(
            user=self.manager,
            tribe_group=self.lp_tribe_group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )

        SyncPilotFeaturesCommand().handle()
        trade = PilotFeature.objects.get(code="industry.loyalty.trade")
        trade.affiliations.set([affiliation])
        manage = PilotFeature.objects.get(code="industry.loyalty.manage")
        manage.tribe_groups.set([self.lp_tribe_group])
        clear_feature_cache()

    def test_get_currencies_public(self):
        IndustryLoyaltyPoint.objects.filter(corporation_id=1000179).update(
            allow_sell=False
        )
        response = self.client.get("/api/industry/loyalty/currencies")
        self.assertEqual(response.status_code, 200)
        rows = {row["name"]: row for row in response.json()}
        self.assertIn("Tribal Liberation Force", rows)
        self.assertEqual(len(rows), 4)
        self.assertTrue(rows["Tribal Liberation Force"]["allow_sell"])
        self.assertTrue(rows["Tribal Liberation Force"]["allow_buy"])
        self.assertFalse(rows["24th Imperial Crusade"]["allow_sell"])
        self.assertTrue(rows["24th Imperial Crusade"]["allow_buy"])

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_sell_rejected_when_currency_disallows_sell(
        self, unused_notify
    ):
        self.currency.allow_sell = False
        self.currency.save()
        response = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 100_000,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("disabled", response.json()["detail"])
        self.assertFalse(IndustryLoyaltyPointMarketOrder.objects.exists())

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_buy_rejected_when_currency_disallows_buy(
        self, unused_notify
    ):
        self.currency.allow_buy = False
        self.currency.save()
        response = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "buy",
                    "quantity": 100_000,
                    "destination_character_name": "LP Buyer",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("disabled", response.json()["detail"])
        # Sell side is still allowed for the same currency.
        response = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 100_000,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 201, response.content)

    def test_capabilities_for_manager_and_trader(self):
        anon = self.client.get("/api/industry/loyalty/capabilities")
        self.assertEqual(anon.status_code, 401)

        trader = self.client.get(
            "/api/industry/loyalty/capabilities",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(trader.status_code, 200)
        self.assertFalse(trader.json()["can_manage"])
        self.assertTrue(trader.json()["can_trade"])

        manager = self.client.get(
            "/api/industry/loyalty/capabilities",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(manager.status_code, 200)
        self.assertTrue(manager.json()["can_manage"])
        # Manage is tribe-gated; trade is affiliation-gated. This manager has
        # Conversion tribe membership only, so can_trade stays false.
        self.assertFalse(manager.json()["can_trade"])

    def test_get_ledger_returns_chronological_entries(self):
        seller = IndustryLoyaltyPointAccount.objects.create(
            loyalty_point=self.currency,
            name="External seller",
            role=IndustryLoyaltyPointAccount.Role.SELLER,
        )
        older = post_ledger_entry(seller, 50_000, 825, notes="admin intake")
        newer = post_ledger_entry(self.stockpile, -10_000, 800, notes="draw")

        response = self.client.get(
            "/api/industry/loyalty/ledger",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertGreaterEqual(len(data), 3)
        ids = [row["id"] for row in data]
        self.assertLess(ids.index(newer.pk), ids.index(older.pk))

        stockpile_row = next(row for row in data if row["id"] == newer.pk)
        self.assertEqual(stockpile_row["account_name"], "FL33T TLIB pot")
        self.assertEqual(stockpile_row["amount"], -10_000)
        self.assertEqual(stockpile_row["isk_per_lp"], 800)
        self.assertEqual(stockpile_row["balance_after"], 90_000)
        self.assertEqual(stockpile_row["notes"], "draw")
        self.assertEqual(
            stockpile_row["loyalty_point_name"], "Tribal Liberation Force"
        )

        filtered = self.client.get(
            f"/api/industry/loyalty/ledger?account_id={seller.pk}",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(filtered.status_code, 200)
        filtered_ids = {row["id"] for row in filtered.json()}
        self.assertIn(older.pk, filtered_ids)
        self.assertNotIn(newer.pk, filtered_ids)

    def test_get_ledger_respects_limit(self):
        for i in range(3):
            post_ledger_entry(self.stockpile, 1_000, 800, notes=f"lot {i}")
        response = self.client.get(
            "/api/industry/loyalty/ledger?limit=2",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 2)

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_sell_requires_trade_feature(self, unused_notify):
        response = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": MAX_SELL_LP,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["side"], "sell")
        self.assertEqual(body["quantity"], MAX_SELL_LP)
        self.assertEqual(body["isk_per_lp"], 800)
        self.assertEqual(body["status"], "open")

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_sell_ignores_seller_isk_per_lp(self, unused_notify):
        """A seller can't name their own price (#3451, IND-5)."""
        response = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 500_000,
                    "isk_per_lp": 5_000,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["isk_per_lp"], 800)
        order = IndustryLoyaltyPointMarketOrder.objects.get(
            pk=response.json()["id"]
        )
        self.assertEqual(order.isk_per_lp, 800)

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_buy_may_name_isk_per_lp(self, unused_notify):
        response = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "buy",
                    "quantity": 500_000,
                    "isk_per_lp": 750,
                    "destination_character_name": "LP Buyer",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["isk_per_lp"], 750)

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_sell_at_max_lp_allowed(self, unused_notify):
        response = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": MAX_SELL_LP,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["quantity"], MAX_SELL_LP)

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_sell_over_max_lp_rejected(self, unused_notify):
        response = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": MAX_SELL_LP + 1,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("2,500,000", response.json()["detail"])

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_sell_requires_100k_increment(self, unused_notify):
        response = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 150_000,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("100,000", response.json()["detail"])
        self.assertFalse(IndustryLoyaltyPointMarketOrder.objects.exists())

    def _post_sell_as(self, quantity=1_000_000, currency=None, token=None):
        return self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": (currency or self.currency).pk,
                    "side": "sell",
                    "quantity": quantity,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token or self.token}",
        )

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_second_sell_rejected_while_one_active(self, unused_notify):
        first = self._post_sell_as()
        self.assertEqual(first.status_code, 201, first.content)
        order = IndustryLoyaltyPointMarketOrder.objects.get(
            pk=first.json()["id"]
        )
        for status in (
            IndustryLoyaltyPointMarketOrder.Status.OPEN,
            IndustryLoyaltyPointMarketOrder.Status.CLAIMED,
            IndustryLoyaltyPointMarketOrder.Status.AWAITING_LP,
            IndustryLoyaltyPointMarketOrder.Status.AWAITING_ISK,
        ):
            order.status = status
            order.save(update_fields=["status"])
            second = self._post_sell_as()
            self.assertEqual(second.status_code, 400, status)
            self.assertIn(
                "already have a sell order in progress",
                second.json()["detail"],
            )
        self.assertEqual(IndustryLoyaltyPointMarketOrder.objects.count(), 1)

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_sell_limit_applies_across_currencies(self, unused_notify):
        other = IndustryLoyaltyPoint.objects.get(corporation_id=1000180)
        other.allow_sell = True
        other.save(update_fields=["allow_sell"])
        self.assertEqual(self._post_sell_as().status_code, 201)
        response = self._post_sell_as(currency=other)
        self.assertEqual(response.status_code, 400, response.content)

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_sell_allowed_again_after_order_finishes(self, unused_notify):
        first = self._post_sell_as()
        order = IndustryLoyaltyPointMarketOrder.objects.get(
            pk=first.json()["id"]
        )
        for status in (
            IndustryLoyaltyPointMarketOrder.Status.CANCELLED,
            IndustryLoyaltyPointMarketOrder.Status.COMPLETED,
        ):
            order.status = status
            order.save(update_fields=["status"])
            response = self._post_sell_as()
            self.assertEqual(response.status_code, 201, response.content)
            order = IndustryLoyaltyPointMarketOrder.objects.get(
                pk=response.json()["id"]
            )

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_sell_limit_is_per_pilot_and_ignores_buys(self, unused_notify):
        self.assertEqual(self._post_sell_as().status_code, 201)
        buy = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "buy",
                    "quantity": 500_000,
                    "destination_character_name": "LP Buyer",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(buy.status_code, 201, buy.content)
        UserAffiliation.objects.create(
            user=self.manager,
            affiliation=UserAffiliation.objects.get(
                user=self.user
            ).affiliation,
        )
        clear_feature_cache()
        other_seller = self._post_sell_as(token=self.manager_token)
        self.assertEqual(other_seller.status_code, 201, other_seller.content)

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_buy_not_bound_to_100k_increment(self, unused_notify):
        response = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "buy",
                    "quantity": 150_000,
                    "destination_character_name": "LP Buyer",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["quantity"], 150_000)

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_buy_over_max_sell_lp_allowed(self, unused_notify):
        response = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "buy",
                    "quantity": MAX_SELL_LP + 500_000,
                    "destination_character_name": "Buyer Corp",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["quantity"], MAX_SELL_LP + 500_000)
        self.assertEqual(
            response.json()["destination_character_name"], "Buyer Corp"
        )

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_buy_requires_destination(self, unused_notify):
        response = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "buy",
                    "quantity": 1_000_000,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("destination", response.json()["detail"].lower())

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_buy_requires_manage(self, unused_notify):
        denied = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "buy",
                    "quantity": 1_000_000,
                    "destination_character_name": "Buyer Corp",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(denied.status_code, 403)

        ok = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "buy",
                    "quantity": 1_000_000,
                    "destination_character_name": "Buyer Corp",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(ok.status_code, 201, ok.content)

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_claimed_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_status_changed_task.delay")
    def test_claim_and_settle_lifecycle(
        self,
        unused_status_notify,
        unused_claim_notify,
        unused_create_notify,
    ):
        create = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 500_000,
                    "isk_per_lp": 800,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(create.status_code, 201, create.content)
        order_id = create.json()["id"]

        claim = self.client.post(
            f"/api/industry/loyalty/orders/{order_id}/claim",
            data=json.dumps(
                {"destination_character_name": "tactical warfare trading"}
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(claim.status_code, 200, claim.content)
        self.assertEqual(claim.json()["status"], "awaiting_lp")
        self.assertEqual(claim.json()["quantity_claimed"], 500_000)
        self.assertEqual(claim.json()["quantity_remaining"], 0)
        self.assertEqual(len(claim.json()["claims"]), 1)
        self.assertEqual(
            claim.json()["destination_character_name"],
            "tactical warfare trading",
        )

        awaiting_isk = self.client.patch(
            f"/api/industry/loyalty/orders/{order_id}",
            data=json.dumps({"status": "awaiting_isk"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(awaiting_isk.status_code, 200)
        self.assertEqual(awaiting_isk.json()["status"], "awaiting_isk")

        completed = self.client.patch(
            f"/api/industry/loyalty/orders/{order_id}",
            data=json.dumps({"status": "completed"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(completed.json()["status"], "completed")
        self.assertIsNotNone(completed.json()["completed_at"])

        entry = IndustryLoyaltyPointLedgerEntry.objects.get(
            market_order_id=order_id
        )
        self.assertEqual(entry.account_id, self.stockpile.pk)
        self.assertEqual(entry.amount, 500_000)
        self.assertEqual(entry.isk_per_lp, 800)
        self.assertEqual(entry.seller_user_id, self.user.pk)
        self.assertEqual(entry.seller_character_name, "LP Seller")
        self.assertEqual(entry.counterparty_user_id, self.manager.pk)
        self.assertEqual(
            entry.counterparty_character_name,
            "tactical warfare trading",
        )
        self.assertEqual(account_balance(self.stockpile), 600_000)

        ledger = self.client.get(
            "/api/industry/loyalty/ledger",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(ledger.status_code, 200)
        row = next(r for r in ledger.json() if r["id"] == entry.pk)
        self.assertEqual(row["market_order_id"], order_id)
        self.assertEqual(row["seller_character_name"], "LP Seller")
        self.assertEqual(
            row["counterparty_character_name"],
            "tactical warfare trading",
        )
        self.assertEqual(row["seller_user_id"], self.user.pk)
        self.assertEqual(row["counterparty_user_id"], self.manager.pk)

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_claimed_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_status_changed_task.delay")
    def test_buy_completion_does_not_post_ledger(
        self,
        unused_status_notify,
        unused_claim_notify,
        unused_create_notify,
    ):
        create = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "buy",
                    "quantity": 250_000,
                    "isk_per_lp": 800,
                    "destination_character_name": "Buyer LP Corp",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(create.status_code, 201, create.content)
        order_id = create.json()["id"]
        self.assertEqual(
            create.json()["destination_character_name"], "Buyer LP Corp"
        )

        claim = self.client.post(
            f"/api/industry/loyalty/orders/{order_id}/claim",
            data=json.dumps(
                {
                    "destination_corporation_name": "Seller ISK Wallet Corp",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(claim.status_code, 200, claim.content)
        self.assertEqual(claim.json()["status"], "awaiting_lp")
        # Buy claim ISK dest must not overwrite order LP destination.
        self.assertEqual(
            claim.json()["destination_character_name"], "Buyer LP Corp"
        )
        self.assertEqual(
            claim.json()["claims"][0]["destination_corporation_name"],
            "Seller ISK Wallet Corp",
        )

        for status in ("awaiting_isk", "completed"):
            response = self.client.patch(
                f"/api/industry/loyalty/orders/{order_id}",
                data=json.dumps({"status": status}),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
            )
            self.assertEqual(response.status_code, 200, response.content)

        self.assertFalse(
            IndustryLoyaltyPointLedgerEntry.objects.filter(
                market_order_id=order_id
            ).exists()
        )
        self.assertEqual(account_balance(self.stockpile), 100_000)

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_claimed_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_status_changed_task.delay")
    def test_partial_claims_until_fully_claimed(
        self,
        unused_status_notify,
        unused_claim_notify,
        unused_create_notify,
    ):
        create = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 1_000_000,
                    "isk_per_lp": 800,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(create.status_code, 201, create.content)
        order_id = create.json()["id"]

        first = self.client.post(
            f"/api/industry/loyalty/orders/{order_id}/claim",
            data=json.dumps(
                {
                    "amount": 400_000,
                    "destination_character_name": "LP Buyer",
                    "destination_corporation_name": "Minmatar Fleet Holdings",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual(first.json()["status"], "open")
        self.assertEqual(first.json()["quantity_claimed"], 400_000)
        self.assertEqual(first.json()["quantity_remaining"], 600_000)
        self.assertEqual(len(first.json()["claims"]), 1)
        self.assertEqual(
            first.json()["claims"][0]["destination_corporation_name"],
            "Minmatar Fleet Holdings",
        )

        over = self.client.post(
            f"/api/industry/loyalty/orders/{order_id}/claim",
            data=json.dumps({"amount": 700_000}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(over.status_code, 400)
        self.assertIn("remaining", over.json()["detail"].lower())

        zero = self.client.post(
            f"/api/industry/loyalty/orders/{order_id}/claim",
            data=json.dumps({"amount": 0}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(zero.status_code, 400)

        second = self.client.post(
            f"/api/industry/loyalty/orders/{order_id}/claim",
            data=json.dumps(
                {
                    "amount": 600_000,
                    "destination_character_name": "tactical warfare trading",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(second.status_code, 200, second.content)
        self.assertEqual(second.json()["status"], "awaiting_lp")
        self.assertEqual(second.json()["quantity_claimed"], 1_000_000)
        self.assertEqual(second.json()["quantity_remaining"], 0)
        self.assertEqual(len(second.json()["claims"]), 2)
        self.assertEqual(
            IndustryLoyaltyPointMarketOrderClaim.objects.filter(
                order_id=order_id
            ).count(),
            2,
        )

        third = self.client.post(
            f"/api/industry/loyalty/orders/{order_id}/claim",
            data=json.dumps({"amount": 1}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(third.status_code, 400)

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_creator_can_cancel_open(self, unused_notify):
        create = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 100_000,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        order_id = create.json()["id"]
        cancel = self.client.patch(
            f"/api/industry/loyalty/orders/{order_id}",
            data=json.dumps({"status": "cancelled"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(cancel.status_code, 200)
        self.assertEqual(cancel.json()["status"], "cancelled")

    @patch("industry.tasks.notify_lp_buyback_order_cancelled_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_cancel_via_api_announces_who_cancelled(
        self, unused_notify, cancelled_notify
    ):
        create = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 100_000,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        order_id = create.json()["id"]
        IndustryLoyaltyPointMarketOrder.objects.filter(pk=order_id).update(
            discord_thread_id=4242
        )
        with self.captureOnCommitCallbacks(execute=True):
            cancel = self.client.patch(
                f"/api/industry/loyalty/orders/{order_id}",
                data=json.dumps({"status": "cancelled"}),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        self.assertEqual(cancel.status_code, 200)
        cancelled_notify.assert_called_once_with(order_id, self.user.pk, "")

    @patch("industry.tasks.notify_lp_buyback_order_claims_released_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_claimed_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_status_changed_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_claim_and_release_notify_only_after_commit(
        self, unused_created, status_notify, claimed_notify, released_notify
    ):
        """A worker that ran before commit saw the order still open and
        posted nothing, so the thread never showed the claim."""
        create = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 200_000,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        order_id = create.json()["id"]

        def claim(amount):
            return self.client.post(
                f"/api/industry/loyalty/orders/{order_id}/claim",
                data=json.dumps(
                    {
                        "amount": amount,
                        "destination_corporation_name": "Claim Corp",
                    }
                ),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
            )

        with self.captureOnCommitCallbacks(execute=False) as partial_cbs:
            partial = claim(100_000)
        self.assertEqual(partial.status_code, 200, partial.content)
        claimed_notify.assert_not_called()
        for callback in partial_cbs:
            callback()
        claim_id = partial.json()["claims"][0]["id"]
        claimed_notify.assert_called_once_with(order_id, claim_id)

        with self.captureOnCommitCallbacks(execute=False) as full_cbs:
            full = claim(100_000)
        self.assertEqual(full.json()["status"], "awaiting_lp")
        status_notify.assert_not_called()
        for callback in full_cbs:
            callback()
        status_notify.assert_called_once_with(order_id)

        with self.captureOnCommitCallbacks(execute=False) as release_cbs:
            release = self.client.delete(
                f"/api/industry/loyalty/orders/{order_id}/claim",
                HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
            )
        self.assertEqual(release.status_code, 200, release.content)
        released_notify.assert_not_called()
        for callback in release_cbs:
            callback()
        released_notify.assert_called_once_with(
            order_id, self.manager.pk, 200_000
        )

    @patch("industry.tasks.notify_lp_buyback_order_claims_released_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_status_changed_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_manager_can_release_claim_and_reopen(
        self, unused_created, unused_status, unused_released
    ):
        create = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 100_000,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        order_id = create.json()["id"]
        claim = self.client.post(
            f"/api/industry/loyalty/orders/{order_id}/claim",
            data=json.dumps(
                {
                    "amount": 100_000,
                    "destination_corporation_name": "Gallifrey Security Services",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(claim.status_code, 200, claim.content)
        self.assertEqual(claim.json()["status"], "awaiting_lp")

        release = self.client.delete(
            f"/api/industry/loyalty/orders/{order_id}/claim",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(release.status_code, 200, release.content)
        data = release.json()
        self.assertEqual(data["status"], "open")
        self.assertEqual(data["quantity_claimed"], 0)
        self.assertEqual(data["quantity_remaining"], 100_000)
        self.assertEqual(data["claims"], [])
        self.assertIsNone(data["claimed_by_user_id"])
        self.assertEqual(data["destination_character_name"], "")
        self.assertEqual(
            IndustryLoyaltyPointMarketOrderClaim.objects.filter(
                order_id=order_id
            ).count(),
            0,
        )

    @patch("industry.tasks.notify_lp_buyback_order_status_changed_task.delay")
    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_release_rejected_after_lp_received(
        self, unused_created, unused_status
    ):
        create = self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 100_000,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        order_id = create.json()["id"]
        self.client.post(
            f"/api/industry/loyalty/orders/{order_id}/claim",
            data=json.dumps(
                {
                    "amount": 100_000,
                    "destination_corporation_name": "Gallifrey Security Services",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.client.patch(
            f"/api/industry/loyalty/orders/{order_id}",
            data=json.dumps({"status": "awaiting_isk"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        release = self.client.delete(
            f"/api/industry/loyalty/orders/{order_id}/claim",
            HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
        )
        self.assertEqual(release.status_code, 400)

    def _awaiting_lp_sell_order(self):
        """A sell order claimed by the manager: the seller owes LP."""
        with patch(
            "industry.tasks.notify_lp_buyback_order_created_task.delay"
        ):
            create = self.client.post(
                "/api/industry/loyalty/orders",
                data=json.dumps(
                    {
                        "loyalty_point_id": self.currency.pk,
                        "side": "sell",
                        "quantity": 100_000,
                    }
                ),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
        order_id = create.json()["id"]
        with patch(
            "industry.tasks.notify_lp_buyback_order_claimed_task.delay"
        ):
            claim = self.client.post(
                f"/api/industry/loyalty/orders/{order_id}/claim",
                data=json.dumps(
                    {"destination_corporation_name": "tungsten corporation"}
                ),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.manager_token}",
            )
        self.assertEqual(claim.json()["status"], "awaiting_lp")
        return order_id

    def _patch(self, order_id, body, token):
        return self.client.patch(
            f"/api/industry/loyalty/orders/{order_id}",
            data=json.dumps(body),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

    @patch("industry.tasks.notify_lp_buyback_order_status_changed_task.delay")
    def test_seller_confirms_lp_sent_on_the_web(self, unused_notify):
        order_id = self._awaiting_lp_sell_order()
        stranger = User.objects.create(username="lp-stranger")
        stranger_token = jwt.encode(
            {"user_id": stranger.id}, settings.SECRET_KEY, algorithm="HS256"
        )

        denied = self._patch(
            order_id, {"status": "awaiting_isk"}, stranger_token
        )
        self.assertEqual(denied.status_code, 403)
        # The seller can't pay themselves or move the LP destination.
        early = self._patch(order_id, {"status": "completed"}, self.token)
        self.assertEqual(early.status_code, 403)
        moved = self._patch(
            order_id,
            {"status": "awaiting_isk", "destination_character_name": "x"},
            self.token,
        )
        self.assertEqual(moved.status_code, 403)

        sent = self._patch(order_id, {"status": "awaiting_isk"}, self.token)
        self.assertEqual(sent.status_code, 200, sent.content)
        self.assertEqual(sent.json()["status"], "awaiting_isk")

        # The claimer owes the ISK and confirms it the same way.
        again = self._patch(order_id, {"status": "completed"}, self.token)
        self.assertEqual(again.status_code, 403)

    def test_get_one_order_with_destination_logo_id(self):
        cache.clear()
        EveCorporation.objects.create(
            corporation_id=98780683, name="Tungsten Corporation"
        )
        with patch(
            "industry.helpers.lp_corporation_ids.EsiClient"
        ) as esi_mock:
            order_id = self._awaiting_lp_sell_order()
            response = self.client.get(
                f"/api/industry/loyalty/orders/{order_id}"
            )
            esi_mock.assert_not_called()
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["id"], order_id)
        self.assertEqual(body["destination_corporation_id"], 98780683)
        self.assertEqual(
            body["claims"][0]["destination_corporation_id"], 98780683
        )

        listed = self.client.get("/api/industry/loyalty/orders").json()
        row = next(o for o in listed["items"] if o["id"] == order_id)
        self.assertEqual(row["destination_corporation_id"], 98780683)

        missing = self.client.get("/api/industry/loyalty/orders/999999")
        self.assertEqual(missing.status_code, 404)

    # Six live orders from one seller; the one-active-sell limit isn't under
    # test here.
    @patch(
        "industry.helpers.lp_market_orders.MAX_ACTIVE_SELL_ORDERS_PER_PILOT",
        99,
    )
    def test_order_list_queries_do_not_grow_with_orders(self):
        def count_queries():
            with CaptureQueriesContext(connection) as ctx:
                response = self.client.get("/api/industry/loyalty/orders")
            self.assertEqual(response.status_code, 200)
            return len(ctx.captured_queries), len(response.json()["items"])

        self._awaiting_lp_sell_order()
        few, few_items = count_queries()
        for _ in range(5):
            self._awaiting_lp_sell_order()
        many, many_items = count_queries()
        self.assertEqual((few_items, many_items), (1, 6))
        self.assertEqual(few, many)

    def test_unknown_destination_logo_resolves_off_the_request(self):
        cache.clear()
        with patch(
            "industry.tasks.resolve_lp_corporation_ids_task.delay"
        ) as queued:
            order_id = self._awaiting_lp_sell_order()
            first = self.client.get(f"/api/industry/loyalty/orders/{order_id}")
            # A second page view doesn't queue the same lookup again.
            self.client.get(f"/api/industry/loyalty/orders/{order_id}")
        self.assertIsNone(first.json()["destination_corporation_id"])
        queued.assert_called_once_with(["tungsten corporation"])

        esi = MagicMock()
        esi.return_value.resolve_universe_ids.return_value.success.return_value = (
            True
        )
        esi.return_value.resolve_universe_ids.return_value.results.return_value = {
            "corporations": [{"id": 98780683, "name": "Tungsten Corporation"}]
        }
        with patch("industry.helpers.lp_corporation_ids.EsiClient", esi):
            resolve_lp_corporation_ids_task(["tungsten corporation"])
        again = self.client.get(f"/api/industry/loyalty/orders/{order_id}")
        self.assertEqual(again.json()["destination_corporation_id"], 98780683)

    def test_get_orders_defaults_to_active(self):
        open_order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=1000,
            isk_per_lp=800,
            created_by=self.user,
        )
        IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=1000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.COMPLETED,
            created_by=self.user,
        )
        response = self.client.get("/api/industry/loyalty/orders")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        ids = {row["id"] for row in body["items"]}
        self.assertIn(open_order.pk, ids)
        self.assertEqual(len(ids), 1)
        self.assertEqual(body["total"], 1)
        self.assertIsNone(body["limit"])
        self.assertEqual(body["offset"], 0)

    def _make_history_orders(self):
        other_currency = IndustryLoyaltyPoint.objects.get(
            corporation_id=1000179
        )
        completed = []
        for index in range(3):
            completed.append(
                IndustryLoyaltyPointMarketOrder.objects.create(
                    loyalty_point=self.currency,
                    side=IndustryLoyaltyPointMarketOrder.Side.SELL,
                    quantity=100_000 * (index + 1),
                    isk_per_lp=800,
                    status=IndustryLoyaltyPointMarketOrder.Status.COMPLETED,
                    created_by=self.user,
                )
            )
        cancelled = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=100_000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.CANCELLED,
            created_by=self.user,
        )
        other = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=other_currency,
            side=IndustryLoyaltyPointMarketOrder.Side.BUY,
            quantity=100_000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.COMPLETED,
            created_by=self.manager,
            destination_character_name="LP Buyer",
        )
        return completed, cancelled, other

    def test_get_orders_paginates_history(self):
        completed, cancelled, other = self._make_history_orders()
        response = self.client.get(
            "/api/industry/loyalty/orders",
            {
                "status": "completed,cancelled",
                "ordering": "-updated_at",
                "limit": 2,
                "offset": 0,
            },
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["total"], 5)
        self.assertEqual(body["limit"], 2)
        self.assertEqual(body["offset"], 0)
        self.assertEqual(len(body["items"]), 2)
        self.assertEqual(
            [row["id"] for row in body["items"]],
            [other.pk, cancelled.pk],
        )

        response = self.client.get(
            "/api/industry/loyalty/orders",
            {
                "status": "completed,cancelled",
                "ordering": "-updated_at",
                "limit": 2,
                "offset": 4,
            },
        )
        body = response.json()
        self.assertEqual(body["total"], 5)
        self.assertEqual(
            [row["id"] for row in body["items"]], [completed[0].pk]
        )

    def test_get_orders_filters_by_status_and_currency(self):
        completed, cancelled, other = self._make_history_orders()
        response = self.client.get(
            "/api/industry/loyalty/orders", {"status": "cancelled"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.json()["items"]], [cancelled.pk]
        )

        response = self.client.get(
            "/api/industry/loyalty/orders",
            {
                "status": "completed",
                "loyalty_point_id": other.loyalty_point_id,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.json()["items"]], [other.pk]
        )

        response = self.client.get(
            "/api/industry/loyalty/orders",
            {"status": "completed", "loyalty_point_id": self.currency.pk},
        )
        ids = {row["id"] for row in response.json()["items"]}
        self.assertEqual(ids, {order.pk for order in completed})

    def test_get_orders_rejects_unknown_status_or_ordering(self):
        response = self.client.get(
            "/api/industry/loyalty/orders", {"status": "bogus"}
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.get(
            "/api/industry/loyalty/orders", {"ordering": "quantity"}
        )
        self.assertEqual(response.status_code, 400)

    def _post_sell(self, **extra):
        return self.client.post(
            "/api/industry/loyalty/orders",
            data=json.dumps(
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 500_000,
                    **extra,
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_defaults_to_standard_tier(self, unused_notify):
        response = self._post_sell()
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["tier"], "standard")
        self.assertEqual(body["isk_per_lp"], 800)
        self.assertIsNone(body["express_due_at"])

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_express_uses_express_rate_and_sets_due(self, unused_notify):
        self.currency.express_isk_per_lp = 760
        self.currency.save()
        # A client-sent rate cannot undercut or beat the express price.
        response = self._post_sell(tier="express", isk_per_lp=900)
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["tier"], "express")
        self.assertEqual(body["isk_per_lp"], 760)
        order = IndustryLoyaltyPointMarketOrder.objects.get(pk=body["id"])
        self.assertEqual(order.tier, "express")
        self.assertIsNotNone(body["express_due_at"])
        due = order.created_at + timedelta(hours=24)
        self.assertAlmostEqual(
            parse_datetime(body["express_due_at"]),
            due,
            delta=timedelta(milliseconds=1),
        )

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_express_rejected_without_express_rate(self, unused_notify):
        response = self._post_sell(tier="express")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Express", response.json()["detail"])
        self.assertFalse(IndustryLoyaltyPointMarketOrder.objects.exists())

    @patch("industry.tasks.notify_lp_buyback_order_created_task.delay")
    def test_post_unknown_tier_rejected(self, unused_notify):
        response = self._post_sell(tier="overnight")
        self.assertEqual(response.status_code, 400)

    def test_cancelled_express_order_has_no_due(self):
        self.currency.express_isk_per_lp = 760
        self.currency.save()
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=100_000,
            isk_per_lp=760,
            tier=IndustryLoyaltyPointMarketOrder.Tier.EXPRESS,
            status=IndustryLoyaltyPointMarketOrder.Status.CANCELLED,
            created_by=self.user,
        )
        response = self.client.get(
            "/api/industry/loyalty/orders", {"status": "cancelled"}
        )
        row = response.json()["items"][0]
        self.assertEqual(row["id"], order.pk)
        self.assertEqual(row["tier"], "express")
        self.assertIsNone(row["express_due_at"])

    def test_currencies_include_express_rate(self):
        self.currency.express_isk_per_lp = 760
        self.currency.save()
        rows = {
            row["corporation_id"]: row
            for row in self.client.get(
                "/api/industry/loyalty/currencies"
            ).json()
        }
        self.assertEqual(rows[TLIB_CORP_ID]["express_isk_per_lp"], 760)
        self.assertIsNone(rows[1000179]["express_isk_per_lp"])


class LoyaltyBuybackDiscordTestCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.currency, _ = IndustryLoyaltyPoint.objects.update_or_create(
            corporation_id=TLIB_CORP_ID,
            defaults={
                "name": "Tribal Liberation Force",
                "default_isk_per_lp": 800,
                "is_active": True,
            },
        )
        self.guild, _ = DiscordGuild.objects.get_or_create(
            guild_id=555444333,
            defaults={"name": "LP Buyback Test Guild", "is_active": True},
        )
        self.lp_channel, _ = DiscordChannel.objects.update_or_create(
            channel_id=1189194652511911976,
            defaults={
                "guild": self.guild,
                "name": "lp-buyback",
                "channel_type": DiscordChannel.FORUM,
            },
        )
        alliance_rule(self.lp_channel, Event.LP_BUYBACK)
        self.order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=2_500_000,
            isk_per_lp=800,
            created_by=self.user,
        )

    def test_get_one_order_links_its_thread(self):
        no_thread = self.client.get(
            f"/api/industry/loyalty/orders/{self.order.pk}"
        ).json()
        self.assertEqual(no_thread["discord_thread_url"], "")

        self.order.discord_thread_id = 777
        self.order.save(update_fields=["discord_thread_id"])
        body = self.client.get(
            f"/api/industry/loyalty/orders/{self.order.pk}"
        ).json()
        self.assertEqual(
            body["discord_thread_url"],
            "https://discord.com/channels/555444333/777",
        )

    def test_thread_title(self):
        self.assertEqual(order_thread_title(self.order), "WTS 2.5M TLIB @800")

    def test_express_thread_title_and_starter(self):
        self.order.tier = IndustryLoyaltyPointMarketOrder.Tier.EXPRESS
        self.assertEqual(
            order_thread_title(self.order), "WTS 2.5M TLIB @800 Express"
        )
        due = int((self.order.created_at + timedelta(hours=24)).timestamp())
        self.assertIn(f"<t:{due}:R>", order_starter_message(self.order))
        self.order.tier = IndustryLoyaltyPointMarketOrder.Tier.STANDARD
        self.assertNotIn("Express", order_starter_message(self.order))

    def test_express_starter_pings_conversion_team(self):
        team = make_tribe_group(
            "Loyalty Points",
            "supply.loyalty-points",
            role_id=ROLE_ID,
        )
        no_role = make_tribe_group(
            "LP Trainees", "supply.lp-trainees", tribe=team.tribe, role_id=None
        )
        SyncPilotFeaturesCommand().handle()
        manage = PilotFeature.objects.get(code="industry.loyalty.manage")
        manage.tribe_groups.set([team, no_role])

        self.order.tier = IndustryLoyaltyPointMarketOrder.Tier.EXPRESS
        first_line = order_starter_message(self.order).split("\n")[0]
        self.assertEqual(first_line, f"test <@&{ROLE_ID}>")
        # Only the team's role may ping, never one typed in the order notes.
        self.assertEqual(
            {"parse": ["users"], "roles": [str(ROLE_ID)]},
            starter_mentions(self.order),
        )

        self.order.tier = IndustryLoyaltyPointMarketOrder.Tier.STANDARD
        self.assertNotIn(f"<@&{ROLE_ID}>", order_starter_message(self.order))
        self.assertEqual(
            {"parse": ["users"], "roles": []}, starter_mentions(self.order)
        )

        manage.is_active = False
        manage.save()
        self.order.tier = IndustryLoyaltyPointMarketOrder.Tier.EXPRESS
        self.assertNotIn(f"<@&{ROLE_ID}>", order_starter_message(self.order))

    @patch("industry.helpers.lp_buyback_discord.discord")
    def test_notify_order_created_skips_order_with_thread(self, discord_mock):
        # The hourly retry and a late create task must not both post.
        IndustryLoyaltyPointMarketOrder.objects.filter(
            pk=self.order.pk
        ).update(discord_thread_id=111)
        notify_order_created(self.order)
        discord_mock.create_forum_thread.assert_not_called()

    @patch("industry.helpers.lp_buyback_discord.discord")
    def test_notify_order_created_closes_thread_that_lost_the_race(
        self, discord_mock
    ):
        def create_and_lose(**_kwargs):
            IndustryLoyaltyPointMarketOrder.objects.filter(
                pk=self.order.pk
            ).update(discord_thread_id=111)
            response = MagicMock()
            response.json.return_value = {"id": "222"}
            return response

        discord_mock.create_forum_thread.side_effect = create_and_lose
        notify_order_created(self.order)
        self.order.refresh_from_db()
        self.assertEqual(self.order.discord_thread_id, 111)
        discord_mock.close_thread.assert_called_once_with(channel_id=222)

    @patch("industry.helpers.lp_buyback_discord.discord")
    def test_notify_order_created_stores_thread_id(self, discord_mock):
        response = MagicMock()
        response.json.return_value = {"id": "555666777"}
        discord_mock.create_forum_thread.return_value = response
        channel_response = {
            "available_tags": [
                {"id": "111", "name": "misc"},
                {"id": "222", "name": "Open"},
            ],
            "flags": 16,
        }
        discord_mock.get_channel.return_value = channel_response

        notify_order_created(self.order)
        self.order.refresh_from_db()
        self.assertEqual(self.order.discord_thread_id, 555666777)
        discord_mock.create_forum_thread.assert_called_once()
        kwargs = discord_mock.create_forum_thread.call_args.kwargs
        self.assertEqual(kwargs["channel_id"], self.lp_channel.channel_id)
        self.assertIn("WTS 2.5M TLIB @800", kwargs["title"])
        self.assertEqual(kwargs["applied_tags"], ["222"])
        discord_mock.get_channel.assert_called_once_with(
            self.lp_channel.channel_id
        )

    @patch("industry.helpers.lp_buyback_discord.discord")
    def test_notify_order_created_without_forum_tags(self, discord_mock):
        response = MagicMock()
        response.json.return_value = {"id": "555666778"}
        discord_mock.create_forum_thread.return_value = response
        channel_response = {"available_tags": [], "flags": 0}
        discord_mock.get_channel.return_value = channel_response

        notify_order_created(self.order)
        self.order.refresh_from_db()
        self.assertEqual(self.order.discord_thread_id, 555666778)
        kwargs = discord_mock.create_forum_thread.call_args.kwargs
        self.assertEqual(kwargs["applied_tags"], [])

    @patch("industry.helpers.lp_buyback_discord.discord")
    def test_notify_skips_without_designated_channel(self, discord_mock):
        DiscordChannelForwardingRule.objects.filter(
            event="lp_buyback"
        ).delete()
        notify_order_created(self.order)
        self.order.refresh_from_db()
        self.assertIsNone(self.order.discord_thread_id)
        discord_mock.create_forum_thread.assert_not_called()

    @patch("industry.helpers.lp_buyback_discord.discord")
    def test_notify_order_created_skips_cancelled(self, discord_mock):
        IndustryLoyaltyPointMarketOrder.objects.filter(
            pk=self.order.pk
        ).update(
            status=IndustryLoyaltyPointMarketOrder.Status.CANCELLED,
            discord_thread_id=777,
        )
        self.order.refresh_from_db()
        notify_order_created(self.order)
        discord_mock.create_forum_thread.assert_not_called()
        discord_mock.close_thread.assert_called_once_with(channel_id=777)

    @patch("industry.helpers.lp_buyback_discord.discord")
    def test_notify_order_created_closes_if_deleted_during_create(
        self, discord_mock
    ):
        self._stub_forum_create(discord_mock, "888999000")

        def _create_then_delete(*args, **kwargs):
            self.order.delete()
            return discord_mock.create_forum_thread.return_value

        discord_mock.create_forum_thread.side_effect = _create_then_delete
        notify_order_created(self.order)
        discord_mock.close_thread.assert_called_once_with(channel_id=888999000)

    @patch("industry.helpers.lp_buyback_discord.discord")
    def test_notify_order_created_closes_if_cancelled_during_create(
        self, discord_mock
    ):
        self._stub_forum_create(discord_mock, "888999001")

        def _create_then_cancel(*args, **kwargs):
            IndustryLoyaltyPointMarketOrder.objects.filter(
                pk=self.order.pk
            ).update(status=IndustryLoyaltyPointMarketOrder.Status.CANCELLED)
            return discord_mock.create_forum_thread.return_value

        discord_mock.create_forum_thread.side_effect = _create_then_cancel
        notify_order_created(self.order)
        discord_mock.close_thread.assert_called_once_with(channel_id=888999001)
        self.order.refresh_from_db()
        self.assertIsNone(self.order.discord_thread_id)

    def _stub_forum_create(self, discord_mock, thread_id: str):
        response = MagicMock()
        response.json.return_value = {"id": thread_id}
        discord_mock.create_forum_thread.return_value = response
        channel_response = {"available_tags": [], "flags": 0}
        discord_mock.get_channel.return_value = channel_response


class LpBuybackDiscordButtonsTestCase(AppTestCase):
    def test_custom_id_format(self):
        self.assertEqual(lp_sent_custom_id(42), "lp_buyback:lp:42")
        self.assertEqual(isk_sent_custom_id(7), "lp_buyback:isk:7")

    def test_lp_sent_components(self):
        button = lp_sent_components(99)[0]["components"][0]
        self.assertEqual(button["label"], "LP sent")
        self.assertEqual(button["custom_id"], "lp_buyback:lp:99")
        self.assertEqual(button["style"], 3)


class LpBuybackSideAwareMessagingTestCase(AppTestCase):
    def setUp(self):
        super().setUp()
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_public_data",
        )
        signals.post_save.disconnect(
            sender=EveCharacter,
            dispatch_uid="populate_eve_character_private_data",
        )
        self.currency, _ = IndustryLoyaltyPoint.objects.update_or_create(
            corporation_id=TLIB_CORP_ID,
            defaults={
                "name": "Tribal Liberation Force",
                "default_isk_per_lp": 800,
                "is_active": True,
            },
        )
        self.seller = self.user
        seller_char = EveCharacter.objects.create(
            character_id=888001,
            character_name="WTS Pilot",
            user=self.seller,
        )
        set_primary_character(self.seller, seller_char)
        DiscordUser.objects.create(
            id=1001, discord_tag="seller#0001", user=self.seller
        )
        self.claimer = User.objects.create(username="wtb_claimer")
        claimer_char = EveCharacter.objects.create(
            character_id=888002,
            character_name="BearThatCares",
            user=self.claimer,
        )
        set_primary_character(self.claimer, claimer_char)
        DiscordUser.objects.create(
            id=1002, discord_tag="bear#0001", user=self.claimer
        )

    def test_wts_awaiting_lp_tags_poster(self):
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=1000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.AWAITING_LP,
            created_by=self.seller,
            claimed_by=self.claimer,
            destination_character_name="CT Alt",
        )
        msg = _awaiting_lp_message(order)
        self.assertIn("<@1001>", msg)
        self.assertIn("Send LP to: **CT Alt**", msg)
        self.assertIn(
            "Take a screenshot of the LP transfer and paste it in this thread.",
            msg,
        )

    def test_wtb_awaiting_lp_tags_claimer(self):
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.BUY,
            quantity=1000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.AWAITING_LP,
            created_by=self.seller,
            claimed_by=self.claimer,
            destination_character_name="Ballah Inc.",
        )
        msg = _awaiting_lp_message(order)
        self.assertIn("<@1002>", msg)
        self.assertIn("Send LP to: **Ballah Inc.**", msg)
        self.assertIn(
            "Take a screenshot of the LP transfer and paste it in this thread.",
            msg,
        )

    def test_thread_says_which_corporation_the_lp_comes_from(self):
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=100_000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.AWAITING_LP,
            created_by=self.seller,
            claimed_by=self.claimer,
            destination_character_name="CT Alt",
        )
        for message in (order_starter_message, _awaiting_lp_message):
            self.assertNotIn("LP wallet", message(order))
        order.seller_corporation_name = "Alt Holdings"
        self.assertIn(
            "LP comes from: **Alt Holdings**", order_starter_message(order)
        )
        self.assertIn(
            "Send LP to: **CT Alt**, from **Alt Holdings**'s LP wallet",
            _awaiting_lp_message(order),
        )

    def test_wtb_starter_includes_lp_destination(self):
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.BUY,
            quantity=1000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.OPEN,
            created_by=self.seller,
            destination_character_name="Buyer LP Corp",
        )
        msg = order_starter_message(order)
        self.assertIn("Send LP to: **Buyer LP Corp**", msg)

    def test_wtb_awaiting_isk_uses_claim_destination(self):
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.BUY,
            quantity=1000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.AWAITING_ISK,
            created_by=self.seller,
            claimed_by=self.claimer,
            destination_character_name="Buyer LP Corp",
        )
        IndustryLoyaltyPointMarketOrderClaim.objects.create(
            order=order,
            amount=1000,
            destination_corporation_name="Seller ISK Corp",
            claimed_by=self.claimer,
        )
        msg = _awaiting_isk_message(order)
        self.assertIn("<@1001>", msg)
        self.assertIn("Pay **800,000 ISK** to **Seller ISK Corp**", msg)
        self.assertIn("1,000 LP @ 800 ISK/LP", msg)

    def test_wtb_awaiting_isk_falls_back_to_claimer_name(self):
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.BUY,
            quantity=1000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.AWAITING_ISK,
            created_by=self.seller,
            claimed_by=self.claimer,
        )
        msg = _awaiting_isk_message(order)
        self.assertIn("<@1001>", msg)
        self.assertIn("Pay **800,000 ISK** to **BearThatCares**", msg)
        self.assertIn("1,000 LP @ 800 ISK/LP", msg)

    def _split_order(self, side, parts):
        """An order waiting for its ISK, shared by the pilots in `parts`."""
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=side,
            quantity=sum(amount for _, amount, _ in parts),
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.AWAITING_ISK,
            created_by=self.seller,
            claimed_by=parts[0][0],
        )
        for pilot, amount, corporation in parts:
            IndustryLoyaltyPointMarketOrderClaim.objects.create(
                order=order,
                amount=amount,
                destination_corporation_name=corporation,
                claimed_by=pilot,
            )
        return order

    def _second_claimer(self):
        pilot = User.objects.create(username="second_claimer")
        DiscordUser.objects.create(
            id=1003, discord_tag="second#0001", user=pilot
        )
        return pilot

    def test_split_sale_asks_each_buyer_for_their_part(self):
        order = self._split_order(
            IndustryLoyaltyPointMarketOrder.Side.SELL,
            [
                (self.claimer, 1000, "Corp A"),
                (self._second_claimer(), 250, "Corp B"),
            ],
        )
        reminder = _stalled_reminder_message(order, waited_hours=48)
        for msg in (_awaiting_isk_message(order), reminder):
            self.assertIn(
                "<@1002>: pay **800,000 ISK** to **WTS Pilot** (1,000 LP", msg
            )
            self.assertIn(
                "<@1003>: pay **200,000 ISK** to **WTS Pilot** (250 LP", msg
            )
            self.assertNotIn("1,000,000", msg)
            # The button completes the whole order.
            self.assertIn(
                "<@1002>: press **ISK sent** once every part is paid.", msg
            )

    def test_split_purchase_lists_what_each_seller_gets(self):
        order = self._split_order(
            IndustryLoyaltyPointMarketOrder.Side.BUY,
            [
                (self.claimer, 1000, "Seller ISK Corp"),
                (self._second_claimer(), 250, ""),
            ],
        )
        msg = _awaiting_isk_message(order)
        self.assertIn(
            "<@1001>: pay **800,000 ISK** to **Seller ISK Corp**", msg
        )
        self.assertIn(
            "<@1001>: pay **200,000 ISK** to **second_claimer**", msg
        )

    def test_a_sale_split_many_ways_fits_in_a_message(self):
        order = self._split_order(
            IndustryLoyaltyPointMarketOrder.Side.SELL,
            [(self.claimer, 999_999_999, "Corp")] * 40,
        )
        msg = _awaiting_isk_message(order)
        self.assertLess(len(msg), 2000)
        self.assertIn("…and 30 more on the site", msg)

    def test_wts_awaiting_isk_includes_isk_amount(self):
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=267_000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.AWAITING_ISK,
            created_by=self.seller,
            claimed_by=self.claimer,
        )
        IndustryLoyaltyPointMarketOrderClaim.objects.create(
            order=order,
            amount=267_000,
            destination_corporation_name="Rattini Tribe",
            claimed_by=self.claimer,
        )
        msg = _awaiting_isk_message(order)
        self.assertIn("<@1002>", msg)
        self.assertIn("Pay **213,600,000 ISK** to **WTS Pilot**", msg)
        self.assertIn("267,000 LP @ 800 ISK/LP", msg)

    @patch("industry.helpers.lp_buyback_discord.discord")
    def test_awaiting_lp_posts_lp_sent_button(self, discord_mock):
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=1000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.AWAITING_LP,
            created_by=self.seller,
            claimed_by=self.claimer,
            destination_character_name="CT Alt",
            discord_thread_id=555,
        )
        notify_order_status_changed(order)
        kwargs = discord_mock.create_message.call_args.kwargs
        self.assertEqual(
            kwargs["payload"]["components"][0]["components"][0]["custom_id"],
            f"lp_buyback:lp:{order.pk}",
        )

    @patch.object(
        close_lp_buyback_discord_thread_task,
        "apply_async",
        wraps=close_lp_buyback_discord_thread_task.apply_async,
    )
    @patch("industry.helpers.lp_buyback_discord.discord")
    def test_completed_posts_then_closes_thread(
        self, discord_mock, close_later
    ):
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=1000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.COMPLETED,
            created_by=self.seller,
            claimed_by=self.claimer,
            discord_thread_id=555,
        )
        notify_order_status_changed(order)
        discord_mock.create_message.assert_called_once()
        payload = discord_mock.create_message.call_args.kwargs["payload"]
        self.assertIn("ISK sent — order completed", payload["content"])
        self.assertIn("**800,000 ISK** for 1,000 LP", payload["content"])
        self.assertIn("<@1001>", payload["content"])
        close_later.assert_called_once_with(args=[555], countdown=5)
        discord_mock.close_thread.assert_called_once_with(channel_id=555)
        self.assertEqual(
            [
                call[0]
                for call in discord_mock.method_calls
                if call[0] in ("create_message", "close_thread")
            ],
            ["create_message", "close_thread"],
        )

    @patch.object(
        close_lp_buyback_discord_thread_task,
        "apply_async",
        wraps=close_lp_buyback_discord_thread_task.apply_async,
    )
    @patch("industry.helpers.lp_buyback_discord.discord")
    def test_cancelled_posts_notice_then_closes_thread(
        self, discord_mock, close_later
    ):
        order = IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=1000,
            isk_per_lp=800,
            created_by=self.seller,
            claimed_by=self.claimer,
            discord_thread_id=777,
        )
        order.status = IndustryLoyaltyPointMarketOrder.Status.CANCELLED
        order.set_cancel_notice(cancelled_by_id=self.claimer.pk)
        with self.captureOnCommitCallbacks(execute=True):
            order.save()
        payload = discord_mock.create_message.call_args.kwargs["payload"]
        self.assertIn("<@1001> <@1002>", payload["content"])
        self.assertIn(
            ":x: Order cancelled by **BearThatCares**", payload["content"]
        )
        close_later.assert_called_once_with(args=[777], countdown=5)
        discord_mock.close_thread.assert_called_once_with(channel_id=777)
        self.assertEqual(
            [
                call[0]
                for call in discord_mock.method_calls
                if call[0] in ("create_message", "close_thread")
            ],
            ["create_message", "close_thread"],
        )


class LpBuybackThreadCloseSignalTestCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.currency, _ = IndustryLoyaltyPoint.objects.update_or_create(
            corporation_id=TLIB_CORP_ID,
            defaults={
                "name": "Tribal Liberation Force",
                "default_isk_per_lp": 800,
                "is_active": True,
            },
        )

    def _open_order(self, thread_id=555):
        return IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=1000,
            isk_per_lp=800,
            created_by=self.user,
            discord_thread_id=thread_id,
        )

    @patch("industry.signals._close_market_order_discord_thread")
    def test_delete_order_enqueues_thread_close(self, enqueue_mock):
        order = self._open_order()
        order.delete()
        enqueue_mock.assert_called_once_with(555)

    @patch("industry.signals._close_market_order_discord_thread")
    def test_delete_user_keeps_order_and_does_not_close_thread(
        self, enqueue_mock
    ):
        # created_by is SET_NULL on user delete — the order survives, so the
        # pre_delete close-thread signal does not run.
        order = self._open_order(thread_id=666)
        self.user.delete()
        order.refresh_from_db()
        self.assertIsNone(order.created_by_id)
        self.assertEqual(order.discord_thread_id, 666)
        enqueue_mock.assert_not_called()

    @patch("industry.tasks.notify_lp_buyback_order_cancelled_task.delay")
    def test_cancel_enqueues_cancel_notice(self, enqueue_mock):
        order = self._open_order()
        order.status = IndustryLoyaltyPointMarketOrder.Status.CANCELLED
        order.set_cancel_notice(cancelled_by_id=self.user.pk, reason="why")
        with self.captureOnCommitCallbacks(execute=True):
            order.save()
        enqueue_mock.assert_called_once_with(order.pk, self.user.pk, "why")

    @patch("industry.tasks.notify_lp_buyback_order_cancelled_task.delay")
    def test_resaving_cancelled_order_does_not_reannounce(self, enqueue_mock):
        order = self._open_order()
        order.status = IndustryLoyaltyPointMarketOrder.Status.CANCELLED
        with self.captureOnCommitCallbacks(execute=True):
            order.save()
        enqueue_mock.reset_mock()
        reloaded = IndustryLoyaltyPointMarketOrder.objects.get(pk=order.pk)
        reloaded.notes = "updated"
        with self.captureOnCommitCallbacks(execute=True):
            reloaded.save()
            order.save(update_fields=["notes", "updated_at"])
        enqueue_mock.assert_not_called()

    @patch("industry.tasks.notify_lp_buyback_order_cancelled_task.delay")
    def test_cancel_without_thread_does_not_enqueue(self, enqueue_mock):
        order = self._open_order(thread_id=None)
        order.status = IndustryLoyaltyPointMarketOrder.Status.CANCELLED
        with self.captureOnCommitCallbacks(execute=True):
            order.save()
        enqueue_mock.assert_not_called()

    @patch("industry.tasks.notify_lp_buyback_order_cancelled_task.delay")
    def test_refresh_from_db_keeps_status_tracking_in_step(self, enqueue_mock):
        order = self._open_order()
        other = IndustryLoyaltyPointMarketOrder.objects.get(pk=order.pk)
        other.status = IndustryLoyaltyPointMarketOrder.Status.CANCELLED
        other.save()
        cancelled_at = other.status_changed_at

        order.refresh_from_db()
        order.notes = "after refresh"
        with self.captureOnCommitCallbacks(execute=True):
            order.save()
        enqueue_mock.assert_not_called()
        order.refresh_from_db()
        self.assertEqual(order.status_changed_at, cancelled_at)

    @patch("industry.tasks.notify_lp_buyback_order_cancelled_task.delay")
    def test_deferred_status_change_is_still_tracked(self, enqueue_mock):
        order = self._open_order()
        before = order.status_changed_at
        deferred = IndustryLoyaltyPointMarketOrder.objects.only(
            "id", "discord_thread_id"
        ).get(pk=order.pk)
        deferred.status = IndustryLoyaltyPointMarketOrder.Status.CANCELLED
        with self.captureOnCommitCallbacks(execute=True):
            deferred.save()
        enqueue_mock.assert_called_once_with(order.pk, None, "")
        order.refresh_from_db()
        self.assertGreater(order.status_changed_at, before)

    def test_status_changed_at_tracks_status_only(self):
        order = self._open_order()
        first = order.status_changed_at
        self.assertIsNotNone(first)
        order.stalled_reminder_at = first
        order.save()
        order = IndustryLoyaltyPointMarketOrder.objects.get(pk=order.pk)
        order.notes = "note"
        order.save(update_fields=["notes", "updated_at"])
        order.refresh_from_db()
        self.assertEqual(order.status_changed_at, first)
        self.assertEqual(order.stalled_reminder_at, first)
        order = IndustryLoyaltyPointMarketOrder.objects.get(pk=order.pk)
        order.status = IndustryLoyaltyPointMarketOrder.Status.CLAIMED
        order.save(update_fields=["status", "updated_at"])
        order.refresh_from_db()
        self.assertGreater(order.status_changed_at, first)
        self.assertIsNone(order.stalled_reminder_at)


class LpBuybackDiscordAckApiTestCase(LoyaltyBuybackApiTestCase):
    def setUp(self):
        super().setUp()
        DiscordUser.objects.create(
            id=2001, discord_tag="seller#0001", user=self.user
        )
        DiscordUser.objects.create(
            id=2002, discord_tag="manager#0001", user=self.manager
        )
        self.staff = User.objects.create(username="bot_service", is_staff=True)
        grant_service_account(self.staff)
        self.staff_token = jwt.encode(
            {"user_id": self.staff.id},
            settings.SECRET_KEY,
            algorithm="HS256",
        )
        self.bystander = User.objects.create(username="bystander")
        DiscordUser.objects.create(
            id=2003, discord_tag="bystander#0001", user=self.bystander
        )

    def _sell_order_awaiting_lp(self):
        return IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.currency,
            side=IndustryLoyaltyPointMarketOrder.Side.SELL,
            quantity=100_000,
            isk_per_lp=800,
            status=IndustryLoyaltyPointMarketOrder.Status.AWAITING_LP,
            created_by=self.user,
            claimed_by=self.manager,
            destination_character_name="CT Alt",
        )

    @patch("industry.tasks.notify_lp_buyback_order_status_changed_task.delay")
    def test_lp_sent_by_expected_party(self, unused_notify):
        order = self._sell_order_awaiting_lp()
        response = self.client.post(
            f"/api/industry/loyalty/orders/{order.pk}/discord-ack",
            data=json.dumps({"discord_user_id": 2001, "action": "lp_sent"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.staff_token}",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "awaiting_isk")

    @patch("industry.tasks.notify_lp_buyback_order_status_changed_task.delay")
    def test_isk_sent_by_manager(self, unused_notify):
        order = self._sell_order_awaiting_lp()
        order.status = IndustryLoyaltyPointMarketOrder.Status.AWAITING_ISK
        order.save(update_fields=["status"])
        response = self.client.post(
            f"/api/industry/loyalty/orders/{order.pk}/discord-ack",
            data=json.dumps({"discord_user_id": 2002, "action": "isk_sent"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.staff_token}",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "completed")

    def test_wrong_user_rejected(self):
        order = self._sell_order_awaiting_lp()
        response = self.client.post(
            f"/api/industry/loyalty/orders/{order.pk}/discord-ack",
            data=json.dumps({"discord_user_id": 2003, "action": "lp_sent"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.staff_token}",
        )
        self.assertEqual(response.status_code, 403)

    def test_wrong_status_rejected(self):
        order = self._sell_order_awaiting_lp()
        response = self.client.post(
            f"/api/industry/loyalty/orders/{order.pk}/discord-ack",
            data=json.dumps({"discord_user_id": 2002, "action": "isk_sent"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.staff_token}",
        )
        self.assertEqual(response.status_code, 400)
