"""Pilots buying LP, or blueprints bought with it (docs/industry/lp-sales.md)."""

import json
from datetime import timedelta
from unittest.mock import MagicMock, patch

import jwt
from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.db.models import signals
from django.db import connection
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import (
    EveCategory,
    EveGroup,
    EveIndustryActivityProduct,
    EveType,
)

from app.test import TestCase
from discord.models import DiscordUser
from eveonline.client import ERROR_CALLING_ESI, NO_VALID_ESI_TOKEN, EsiResponse
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter, EveCorporation
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncPilotFeaturesCommand,
)
from groups.models import AffiliationType, PilotFeature, UserAffiliation
from help_tickets.models import (
    HelpRequestCategory,
    HelpTicket,
    HelpTicketPanel,
)
from industry.helpers import lp_purchase_discord
from industry.helpers.corporation_names import eve_corporation_names
from industry.helpers.lp_ledger import account_balance, post_ledger_entry
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointAccount,
    IndustryLoyaltyPointMarketOrder,
    IndustryLoyaltyPointPriceHistory,
    IndustryLoyaltyPointPurchase,
    IndustryLpStoreOffer,
    IndustryLpStoreOfferRequiredItem,
)
from notifications.models import NotificationDelivery
from tribes.models import Tribe, TribeGroup, TribeGroupMembership
from users.test_service_account import grant_service_account

URL = "/api/industry/loyalty"
TLF = 1000182
TEMPEST, SCYTHE = 17732, 29336
MAIN, ALT = 999601, 999602
CORPORATION = 98700001
ALT_CORPORATION = 98700777


class LpPurchaseTestCase(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        for sender, uid, signal in (
            (Group, "group_post_save", signals.post_save),
            (User.groups.through, "user_group_changed", signals.m2m_changed),
            (
                EveCharacter,
                "populate_eve_character_public_data",
                signals.post_save,
            ),
            (
                EveCharacter,
                "populate_eve_character_private_data",
                signals.post_save,
            ),
        ):
            signal.disconnect(sender=sender, dispatch_uid=uid)
        self.client = Client()
        self.queued = []
        for path in (
            "industry.tasks.open_lp_purchase_ticket_task.apply_async",
            "industry.tasks.update_lp_purchase_ticket_task.apply_async",
        ):
            patcher = patch(path)
            self.queued.append(patcher.start())
            self.addCleanup(patcher.stop)
        patcher = patch("industry.helpers.lp_purchase_discord.tell_team")
        self.tell_team = patcher.start()
        self.addCleanup(patcher.stop)

        EveCorporation.objects.create(
            corporation_id=CORPORATION, name="Test Foundry"
        )
        self.main = EveCharacter.objects.create(
            character_id=MAIN,
            character_name="Test Builder",
            corporation_id=CORPORATION,
            user=self.user,
        )
        set_primary_character(self.user, self.main)
        self.currency, _ = IndustryLoyaltyPoint.objects.update_or_create(
            corporation_id=TLF,
            defaults={
                "name": "Tribal Liberation Force",
                "default_isk_per_lp": 700,
                "sell_isk_per_lp": 700,
                "is_active": True,
                "allow_buy": True,
                "purchase_contract_to": "Test Conversion",
            },
        )
        self.currency.volume_discounts.all().delete()
        self._store()

        group = Group.objects.create(name="Alliance LP purchases")
        self.alliance = AffiliationType.objects.create(
            name="Alliance", group=group, priority=910, default=False
        )
        UserAffiliation.objects.create(
            user=self.user, affiliation=self.alliance
        )
        self.manager = User.objects.create(username="lp team")
        self.manager_token = self._token(self.manager)
        team = TribeGroup.objects.create(
            tribe=Tribe.objects.create(name="Supply", slug="supply"),
            name="Loyalty Points",
            code="supply.loyalty-points",
        )
        TribeGroupMembership.objects.create(
            user=self.manager,
            tribe_group=team,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        SyncPilotFeaturesCommand().handle()
        PilotFeature.objects.get(code="industry.loyalty.buy").affiliations.set(
            [self.alliance]
        )
        PilotFeature.objects.get(
            code="industry.loyalty.manage"
        ).tribe_groups.set([team])
        self.category, _ = HelpRequestCategory.objects.update_or_create(
            code="supply.loyalty-points",
            defaults={"title": "Loyalty points", "is_active": True},
        )
        clear_feature_cache()

    def _token(self, user):
        return jwt.encode(
            {"user_id": user.id}, settings.SECRET_KEY, algorithm="HS256"
        )

    def _store(self):
        ships = EveGroup.objects.create(
            id=27,
            name="Battleship",
            published=True,
            eve_category=EveCategory.objects.create(
                id=6, name="Ship", published=True
            ),
        )
        blueprints = EveGroup.objects.create(
            id=107,
            name="Battleship Blueprint",
            published=True,
            eve_category=EveCategory.objects.create(
                id=9, name="Blueprint", published=True
            ),
        )
        for offer_id, (ship_id, name, lp, isk) in enumerate(
            (
                (TEMPEST, "Tempest Fleet Issue", 100_000, 20_000_000),
                (SCYTHE, "Scythe Fleet Issue", 18_000, 5_000_000),
            ),
            start=1,
        ):
            ship = EveType.objects.create(
                id=ship_id, name=name, published=True, eve_group=ships
            )
            blueprint = EveType.objects.create(
                id=ship_id + 1_000_000,
                name=f"{name} Blueprint",
                published=True,
                eve_group=blueprints,
            )
            EveIndustryActivityProduct.objects.create(
                eve_type=blueprint,
                activity_id=1,
                product_eve_type=ship,
                quantity=1,
            )
            IndustryLpStoreOffer.objects.create(
                offer_id=offer_id,
                corporation_id=TLF,
                type_id=blueprint.id,
                lp_cost=lp,
                isk_cost=isk,
            )

    def get(self, path, token=None):
        return self.client.get(
            f"{URL}{path}", HTTP_AUTHORIZATION=f"Bearer {token or self.token}"
        )

    def post(self, path, body, token=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                f"{URL}{path}",
                data=json.dumps(body),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {token or self.token}",
            )

    def order(self, token=None, **changes):
        body = {
            "loyalty_point_id": self.currency.pk,
            "delivery": "lp",
            "quantity": 810_000,
            "items": [],
            "send_to_id": CORPORATION,
            "total_isk": 567_000_000,
            **changes,
        }
        return self.post("/purchases", body, token)

    def act(self, purchase_id, action, token=None):
        return self.post(
            f"/purchases/{purchase_id}/action",
            {"action": action},
            token or self.manager_token,
        )

    def outsider(self):
        UserAffiliation.objects.filter(user=self.user).delete()
        clear_feature_cache()

    def options(self):
        return self.get(f"/buy-options?loyalty_point_id={self.currency.pk}")


class BuyOptionsTestCase(LpPurchaseTestCase):
    def test_ships_are_the_ones_sold_for_lp_and_isk_alone(self):
        asks = IndustryLpStoreOffer.objects.create(
            offer_id=50,
            corporation_id=TLF,
            type_id=TEMPEST + 1_000_000,
            lp_cost=10,
            isk_cost=0,
        )
        IndustryLpStoreOfferRequiredItem.objects.create(
            offer=asks, type_id=34, quantity=1
        )
        for offer_id, values in (
            (51, {"type_id": 34}),
            (52, {"type_id": TEMPEST + 1_000_000, "quantity": 5}),
            (53, {"type_id": TEMPEST + 1_000_000, "corporation_id": 1}),
        ):
            IndustryLpStoreOffer.objects.create(
                **{
                    "offer_id": offer_id,
                    "corporation_id": TLF,
                    "lp_cost": 10,
                    "isk_cost": 0,
                    **values,
                }
            )
        ships = self.options().json()["ships"]
        self.assertEqual(
            [
                ("Tempest Fleet Issue", 100_000, 20_000_000),
                ("Scythe Fleet Issue", 18_000, 5_000_000),
            ],
            [(s["name"], s["lp_cost"], s["isk_cost"]) for s in ships],
        )

    def test_only_a_players_corporation_can_get_the_lp(self):
        EveCorporation.objects.create(
            corporation_id=1000168, name="Test Academy"
        )
        EveCharacter.objects.create(
            character_id=ALT,
            character_name="Another Builder",
            corporation_id=1000168,
            user=self.user,
        )
        data = self.options().json()
        self.assertEqual(
            [{"id": CORPORATION, "name": "Test Foundry"}],
            data["corporations"],
        )
        self.assertEqual(
            ["Test Builder", "Another Builder"],
            [c["name"] for c in data["characters"]],
        )

    def test_not_for_sale_is_not_found(self):
        self.currency.allow_buy = False
        self.currency.save()
        self.assertEqual(404, self.options().status_code)


class CreatePurchaseTestCase(LpPurchaseTestCase):
    def test_lp_goes_straight_to_paying(self):
        response = self.order()
        self.assertEqual(201, response.status_code, response.json())
        data = response.json()
        self.assertEqual("awaiting_isk", data["status"])
        self.assertEqual("Test Conversion", data["contract_to"])
        self.assertEqual(f"LP {data['id']}", data["reference"])
        self.assertEqual(567_000_000, data["total_isk"])
        self.assertEqual(0, data["fee_isk"])
        self.tell_team.assert_called_once()
        self.queued[0].assert_not_called()

    def test_blueprints_cost_lp_store_isk_and_a_fee_on_the_lp(self):
        # 236,000 LP x 700 = 165.2M; store 50M; fee 10% of 165.2M = 16.52M.
        response = self.order(
            delivery="blueprints",
            quantity=1,
            items=[
                {"type_id": TEMPEST, "quantity": 2},
                {"type_id": SCYTHE, "quantity": 2},
            ],
            send_to_id=MAIN,
            total_isk=231_720_000,
        )
        self.assertEqual(201, response.status_code, response.json())
        data = response.json()
        self.assertEqual(236_000, data["quantity"])
        self.assertEqual(50_000_000, data["store_isk"])
        self.assertEqual(16_520_000, data["fee_isk"])
        self.assertEqual(10, data["conversion_fee_percent"])
        self.assertEqual("Test Builder", data["send_to_name"])

    def test_a_price_change_keeps_the_order_as_it_was(self):
        purchase_id = self.order().json()["id"]
        self.currency.sell_isk_per_lp = 900
        self.currency.save()
        mine = self.get("/purchases/mine").json()
        self.assertEqual([purchase_id], [p["id"] for p in mine])
        self.assertEqual(700, mine[0]["isk_per_lp"])
        self.assertEqual(567_000_000, mine[0]["total_isk"])

    def test_refused_when_the_price_changed_since_the_page(self):
        self.currency.sell_isk_per_lp = 701
        self.currency.save()
        response = self.order()
        self.assertEqual(409, response.status_code)
        self.assertIn("price changed", response.json()["detail"])
        self.assertFalse(IndustryLoyaltyPointPurchase.objects.exists())

    def test_refused_orders(self):
        ship = {"type_id": TEMPEST, "quantity": 1}
        for name, changes, says in (
            ("nothing", {"quantity": 0}, "Pick a ship"),
            ("negative", {"quantity": -5}, "Pick a ship"),
            ("too much", {"quantity": 2 * 10**9}, "at most"),
            ("no ships", {"delivery": "blueprints"}, "Pick the ships"),
            (
                "less than the ships need",
                {"quantity": 99_999, "items": [ship]},
                "less LP",
            ),
            (
                "not in the store",
                {"items": [{"type_id": 34, "quantity": 1}]},
                "isn't in the LP store",
            ),
            (
                "minus one ship",
                {"items": [{"type_id": TEMPEST, "quantity": -1}]},
                "at least 1",
            ),
            (
                "too many ships",
                {"items": [{"type_id": TEMPEST, "quantity": 1001}]},
                "1 to 1,000",
            ),
            ("someone else's", {"send_to_id": 5}, "your corporations"),
            (
                "blueprints to a corporation",
                {"delivery": "blueprints", "items": [ship]},
                "your characters",
            ),
        ):
            with self.subTest(name):
                response = self.order(**changes)
                self.assertEqual(409, response.status_code)
                self.assertIn(says, response.json()["detail"])
        self.assertFalse(IndustryLoyaltyPointPurchase.objects.exists())

    def test_nothing_is_sold_at_no_price(self):
        for price in (None, 0):
            with self.subTest(price):
                self.currency.sell_isk_per_lp = price
                self.currency.save()
                self.assertEqual(404, self.options().status_code)
                response = self.order(total_isk=0)
                self.assertEqual(409, response.status_code)
                self.assertIn("aren't selling", response.json()["detail"])

    def test_what_we_pay_does_not_change_what_buyers_pay(self):
        self.currency.default_isk_per_lp = 650
        self.currency.save()
        order = self.order().json()
        self.assertEqual(700, order["isk_per_lp"])
        self.assertEqual(567_000_000, order["total_isk"])

    def _discounts(self):
        self.currency.sell_isk_per_lp = 750
        self.currency.save()
        for from_lp, rate in ((5_000_000, 740), (10_000_000, 725)):
            self.currency.volume_discounts.create(
                from_lp=from_lp, isk_per_lp=rate
            )

    def test_a_volume_discount_counts_for_the_whole_order(self):
        self._discounts()
        for quantity, rate in (
            (4_999_999, 750),
            (5_000_000, 740),
            (9_999_999, 740),
            (10_000_000, 725),
            (50_000_000, 725),
        ):
            with self.subTest(quantity):
                response = self.order(
                    quantity=quantity, total_isk=quantity * rate
                )
                self.assertEqual(201, response.status_code, response.json())
                self.assertEqual(rate, response.json()["isk_per_lp"])
                self.act(response.json()["id"], "withdraw", self.token)
        refused = self.order(quantity=5_000_000, total_isk=5_000_000 * 750)
        self.assertIn("price changed", refused.json()["detail"])

    def test_blueprints_get_the_discount_and_the_fee_follows_it(self):
        self._discounts()
        order = self.order(
            delivery="blueprints",
            quantity=0,
            items=[{"type_id": TEMPEST, "quantity": 50}],
            send_to_id=MAIN,
            # 5M LP at 740, 50 x 20M for the LP store, 10% of the LP part.
            total_isk=3_700_000_000 + 1_000_000_000 + 370_000_000,
        )
        self.assertEqual(201, order.status_code, order.json())
        self.assertEqual(740, order.json()["isk_per_lp"])

    @override_settings(API_THROTTLE_DISABLED=False)
    def test_ordering_over_and_over_is_stopped(self):
        codes = [self.order(quantity=0).status_code for _ in range(21)]
        self.assertEqual([409] * 20 + [429], codes)

    def test_one_order_at_a_time(self):
        first = self.order().json()["id"]
        self.assertEqual(409, self.order().status_code)
        self.act(first, "withdraw", self.token)
        self.assertEqual(201, self.order().status_code)

    def test_an_outsider_gets_a_ticket(self):
        self.outsider()
        self.assertEqual(409, self.order().status_code)  # no Discord yet
        self.assertFalse(self.options().json()["has_discord"])
        DiscordUser.objects.create(id=5, discord_tag="b", user=self.user)
        response = self.order()
        self.assertEqual(201, response.status_code, response.json())
        self.assertEqual("answering", response.json()["status"])
        self.assertEqual("", response.json()["contract_to"])
        self.queued[0].assert_called_once()
        self.tell_team.assert_not_called()

    def test_everyone_gets_a_ticket_until_we_say_who_to_pay(self):
        self.assertFalse(self.options().json()["needs_ticket"])
        self.currency.purchase_contract_to = ""
        self.currency.save()
        self.assertTrue(self.options().json()["needs_ticket"])
        DiscordUser.objects.create(id=5, discord_tag="b", user=self.user)
        self.assertEqual("answering", self.order().json()["status"])


class PurchaseStepsTestCase(LpPurchaseTestCase):
    def test_paid_then_sent(self):
        stockpile = IndustryLoyaltyPointAccount.objects.create(
            loyalty_point=self.currency,
            name="Pot",
            role=IndustryLoyaltyPointAccount.Role.STOCKPILE,
        )
        post_ledger_entry(stockpile, 1_000_000, 700)
        pk = self.order().json()["id"]
        self.assertEqual(409, self.act(pk, "sent").status_code)
        self.assertEqual(
            "isk_received", self.act(pk, "isk_received").json()["status"]
        )
        self.assertEqual("completed", self.act(pk, "sent").json()["status"])
        self.assertEqual(409, self.act(pk, "sent").status_code)
        self.assertEqual(190_000, account_balance(stockpile))

    def test_the_isk_can_be_sent_back(self):
        pk = self.order().json()["id"]
        self.assertEqual(409, self.act(pk, "refund").status_code)
        self.act(pk, "isk_received")
        self.assertEqual(409, self.act(pk, "cant_fill").status_code)
        refused = self.act(pk, "refund", self.token)
        self.assertEqual(403, refused.status_code)
        self.assertEqual("refunded", self.act(pk, "refund").json()["status"])
        # Nothing is open any more, so they can order again.
        self.assertEqual(201, self.order().status_code)

    def test_without_a_ticket_both_sides_hear_each_step(self):
        pk = self.order().json()["id"]
        self.act(pk, "isk_received")
        self.act(pk, "sent")
        sent = NotificationDelivery.objects.filter(
            user=self.user, channel="discord"
        ).order_by("id")
        self.assertEqual(
            [f"We have your ISK for LP {pk}", f"LP {pk} is done"],
            [delivery.payload["title"] for delivery in sent],
        )
        for action, says in (
            ("cant_fill", "Don't send the ISK"),
            ("refund", "on its way back"),
        ):
            pk = self.order().json()["id"]
            if action == "refund":
                self.act(pk, "isk_received")
            self.act(pk, action)
            self.assertIn(says, sent.last().payload["body"])
        self.tell_team.reset_mock()
        pk = self.order().json()["id"]
        self.act(pk, "withdraw", self.token)
        self.assertEqual(
            ["placed", "withdrawn"],
            [call.args[1] for call in self.tell_team.call_args_list],
        )

    def test_a_short_ledger_never_blocks_an_order(self):
        IndustryLoyaltyPointAccount.objects.create(
            loyalty_point=self.currency,
            name="Pot",
            role=IndustryLoyaltyPointAccount.Role.STOCKPILE,
        )
        pk = self.order().json()["id"]
        self.act(pk, "isk_received")
        self.assertEqual("completed", self.act(pk, "sent").json()["status"])

    def test_who_may_do_what(self):
        pk = self.order().json()["id"]
        self.assertEqual(
            403, self.act(pk, "isk_received", self.token).status_code
        )
        self.assertEqual(403, self.act(pk, "withdraw").status_code)
        stranger = self._token(User.objects.create(username="stranger"))
        self.assertEqual(404, self.act(pk, "withdraw", stranger).status_code)
        self.assertEqual([], self.get("/purchases/mine", stranger).json())
        self.assertEqual(403, self.get("/purchases").status_code)
        self.assertEqual(
            [pk],
            [
                p["id"]
                for p in self.get("/purchases", self.manager_token).json()
            ],
        )

    def test_lists_cost_the_same_however_many_orders(self):
        def add(count):
            for _ in range(count):
                pk = self.order(
                    quantity=100_000,
                    items=[{"type_id": TEMPEST, "quantity": 1}],
                    total_isk=70_000_000,
                ).json()["id"]
                buyer = User.objects.create(username=f"buyer {pk}")
                IndustryLoyaltyPointPurchase.objects.filter(pk=pk).update(
                    buyer=buyer
                )

        def queries():
            with CaptureQueriesContext(connection) as captured:
                rows = self.get("/purchases", self.manager_token).json()
            return len(rows), len(captured)

        add(1)
        queries()  # fills the feature cache
        one, cost = queries()
        add(3)
        self.assertEqual((1, 4), (one, queries()[0]))
        self.assertEqual(cost, queries()[1])

    def test_no_withdrawing_once_the_isk_is_in(self):
        pk = self.order().json()["id"]
        self.act(pk, "isk_received")
        self.assertEqual(409, self.act(pk, "withdraw", self.token).status_code)
        self.assertEqual(409, self.act(pk, "cant_fill").status_code)

    def test_a_ticket_button_acts_for_the_person_who_pressed(self):
        self.outsider()
        DiscordUser.objects.create(id=5, discord_tag="b", user=self.user)
        DiscordUser.objects.create(id=6, discord_tag="m", user=self.manager)
        pk = self.order().json()["id"]
        path = f"/purchases/{pk}/discord-action"
        press = {"discord_user_id": 6, "action": "take"}
        self.assertEqual(
            403, self.post(path, press, self.manager_token).status_code
        )
        bot = User.objects.create(username="bot")
        grant_service_account(bot)
        token = self._token(bot)
        for discord_id in (5, 99):
            response = self.post(
                path, {**press, "discord_user_id": discord_id}, token
            )
            self.assertEqual(403, response.status_code)
        response = self.post(path, press, token)
        self.assertEqual("awaiting_isk", response.json()["status"])
        self.assertEqual("Test Conversion", response.json()["contract_to"])
        self.assertEqual(409, self.post(path, press, token).status_code)


class PurchaseTicketTestCase(LpPurchaseTestCase):
    def setUp(self):
        super().setUp()
        self.outsider()
        DiscordUser.objects.create(id=5, discord_tag="b", user=self.user)
        panel = HelpTicketPanel.get_solo()
        panel.channel_id = 77
        panel.save()
        patcher = patch.object(lp_purchase_discord, "discord")
        self.discord = patcher.start()
        self.addCleanup(patcher.stop)
        self.discord.guild_id = 1
        self.discord.create_private_thread.return_value = {"id": "88"}
        self.discord.create_message.return_value = MagicMock(
            json=lambda: {"id": "99"}
        )
        self.pk = self.order(
            quantity=236_000,
            items=[{"type_id": TEMPEST, "quantity": 2}],
            total_isk=165_200_000,
        ).json()["id"]

    def test_the_ticket_says_everything(self):
        lp_purchase_discord.open_ticket(self.pk)
        self.discord.create_private_thread.assert_called_once_with(
            77, "loyalty-points-test-builder"
        )
        payload = self.discord.create_message.call_args.kwargs["payload"]
        self.assertIn("<@5> wants to buy 236,000 LP", payload["content"])
        text = payload["embeds"][0]["description"]
        for part in (
            "2 × Tempest Fleet Issue: 200,000 LP",
            "Send to: Test Foundry",
            "165,200,000 ISK",
        ):
            self.assertIn(part, text)
        self.assertEqual(
            [
                f"lp_purchase:take:{self.pk}",
                f"lp_purchase:cant_fill:{self.pk}",
            ],
            [b["custom_id"] for b in payload["components"][0]["components"]],
        )
        mine = self.get("/purchases/mine").json()[0]
        self.assertEqual(
            "https://discord.com/channels/1/88", mine["ticket_url"]
        )

    def test_a_retry_opens_one_thread(self):
        self.discord.create_message.side_effect = RuntimeError("down")
        with self.assertRaises(RuntimeError):
            lp_purchase_discord.open_ticket(self.pk)
        self.discord.create_message.side_effect = None
        lp_purchase_discord.open_ticket(self.pk)
        lp_purchase_discord.open_ticket(self.pk)
        self.discord.create_private_thread.assert_called_once()
        self.assertEqual(2, self.discord.create_message.call_count)
        self.assertEqual(1, HelpTicket.objects.count())

    def test_each_step_is_said_and_the_last_closes_it(self):
        lp_purchase_discord.open_ticket(self.pk)
        for action, status, says in (
            ("take", "awaiting_isk", f"LP {self.pk}"),
            ("isk_received", "isk_received", "We have your ISK"),
            ("sent", "completed", "Ticket closed"),
        ):
            self.act(self.pk, action)
            lp_purchase_discord.post_update(self.pk, status)
            lp_purchase_discord.finish_ticket(self.pk)
            payload = self.discord.create_message.call_args.kwargs["payload"]
            self.assertIn(says, payload["content"])
            self.assertEqual(
                action == "sent", self.discord.close_thread.called
            )
        self.assertEqual("closed", HelpTicket.objects.get().status)

    def test_the_sweep_repairs_tickets(self):
        order = IndustryLoyaltyPointPurchase.objects.filter(pk=self.pk)
        later = timezone.now() + timedelta(minutes=11)
        with patch("industry.tasks.open_lp_purchase_ticket_task") as opens:
            lp_purchase_discord.sweep_tickets(timezone.now())
            opens.delay.assert_not_called()
            stats = lp_purchase_discord.sweep_tickets(later)
            opens.delay.assert_called_once_with(self.pk)
        self.assertEqual({"tickets_opened": 1, "tickets_closed": 0}, stats)

        # The thread was made, the message never came, the buyer withdrew.
        self.discord.create_message.side_effect = RuntimeError("down")
        with self.assertRaises(RuntimeError):
            lp_purchase_discord.open_ticket(self.pk)
        self.act(self.pk, "withdraw", self.token)
        self.assertIsNone(order.get().ticket_message_id)
        stats = lp_purchase_discord.sweep_tickets(later)
        self.assertEqual({"tickets_opened": 0, "tickets_closed": 1}, stats)
        self.discord.close_thread.assert_called_once_with(88)
        self.assertEqual("closed", HelpTicket.objects.get().status)

    def test_the_isk_sent_back_is_said_in_the_ticket(self):
        lp_purchase_discord.open_ticket(self.pk)
        for action in ("take", "isk_received"):
            self.act(self.pk, action)
        lp_purchase_discord.post_update(self.pk, "isk_received")
        payload = self.discord.create_message.call_args.kwargs["payload"]
        self.assertEqual(
            [
                f"lp_purchase:sent:{self.pk}",
                f"lp_purchase:refund:{self.pk}",
            ],
            [b["custom_id"] for b in payload["components"][0]["components"]],
        )
        self.act(self.pk, "refund")
        lp_purchase_discord.post_update(self.pk, "refunded")
        payload = self.discord.create_message.call_args.kwargs["payload"]
        self.assertIn("on its way back", payload["content"])

    def test_withdrawn_before_the_ticket_opened(self):
        self.act(self.pk, "withdraw", self.token)
        lp_purchase_discord.open_ticket(self.pk)
        self.discord.create_private_thread.assert_not_called()


class TellTeamTestCase(LpPurchaseTestCase):
    def test_the_team_hears_who_pays_what(self):
        purchase = IndustryLoyaltyPointPurchase.objects.get(
            pk=self.order().json()["id"]
        )
        patch.stopall()
        with patch.object(
            lp_purchase_discord, "lp_conversion_alert_channel_id"
        ) as channel, patch.object(
            lp_purchase_discord, "queue_channel_message"
        ) as queue:
            channel.return_value = 0
            lp_purchase_discord.tell_team(purchase)
            queue.assert_not_called()
            channel.return_value = 12
            lp_purchase_discord.tell_team(purchase)
        text = queue.call_args.kwargs["payload"]["content"]
        self.assertIn("810,000 LP for 567,000,000 ISK", text)
        self.assertIn(purchase.reference, text)
        with patch.object(
            lp_purchase_discord,
            "lp_conversion_alert_channel_id",
            return_value=12,
        ), patch.object(lp_purchase_discord, "queue_channel_message") as queue:
            lp_purchase_discord.tell_team(purchase, "withdrawn")
        text = queue.call_args.kwargs["payload"]["content"]
        self.assertIn(f"withdrew {purchase.reference}", text)


class SettingsTestCase(LpPurchaseTestCase):
    def patch_currency(self, **body):
        self.make_superuser()
        return self.client.patch(
            f"{URL}/settings/currencies/{self.currency.pk}",
            data=json.dumps(body),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )

    def test_the_fee_is_changed_and_recorded(self):
        response = self.patch_currency(
            conversion_fee_percent=12,
            purchase_contract_to="Another Conversion",
        )
        self.assertEqual(200, response.status_code, response.json())
        self.assertEqual(12, response.json()["conversion_fee_percent"])
        self.assertEqual(
            "Another Conversion", response.json()["purchase_contract_to"]
        )
        change = IndustryLoyaltyPointPriceHistory.objects.filter(
            loyalty_point=self.currency, tier="conversion_fee"
        ).latest("id")
        self.assertEqual(
            (10, 12, self.user),
            (change.old_isk_per_lp, change.new_isk_per_lp, change.changed_by),
        )

    def test_a_fee_is_a_percent(self):
        for fee in (-1, 101):
            response = self.patch_currency(conversion_fee_percent=fee)
            self.assertEqual(422, response.status_code)


class MyLpTestCase(LpPurchaseTestCase):
    def my_lp(self):
        return self.get(f"/my-lp?loyalty_point_id={self.currency.pk}").json()

    @patch("industry.helpers.character_lp.live_esi_allowed", lambda: True)
    @patch("industry.helpers.character_lp.EsiClient")
    def test_each_characters_lp(self, client):
        for pk, name in ((ALT, "Alt A"), (999603, "Alt B")):
            EveCharacter.objects.create(
                character_id=pk, character_name=name, user=self.user
            )
        answers = {
            MAIN: EsiResponse(
                0, data=[{"corporation_id": TLF, "loyalty_points": 1840000}]
            ),
            ALT: EsiResponse(NO_VALID_ESI_TOKEN),
            999603: EsiResponse(ERROR_CALLING_ESI),
        }
        client.side_effect = lambda pk: MagicMock(
            get_character_loyalty_points=lambda: answers[pk]
        )
        rows = self.my_lp()
        self.assertEqual(
            [
                ("Test Builder", 1_840_000, False),
                ("Alt A", None, True),
                ("Alt B", None, False),
            ],
            [(r["character_name"], r["lp"], r["needs_access"]) for r in rows],
        )
        self.assertEqual(rows, self.my_lp())
        # The second time everything came from the cache.
        self.assertEqual(3, client.call_count)

    @patch("industry.helpers.character_lp.live_esi_allowed", lambda: True)
    @patch("industry.helpers.character_lp.EsiClient")
    def test_reading_stops_when_eve_says_stop(self, client):
        EveCharacter.objects.create(
            character_id=ALT, character_name="Alt A", user=self.user
        )
        read = client.return_value.get_character_loyalty_points
        for code in (420, 429, 502):
            with self.subTest(code):
                cache.clear()
                read.reset_mock()
                read.return_value = EsiResponse(code)
                rows = self.my_lp()
                self.assertEqual([None, None], [r["lp"] for r in rows])
                read.assert_called_once()
        cache.clear()
        read.reset_mock()
        with patch(
            "industry.helpers.character_lp.pause_remaining", return_value=30
        ):
            self.assertEqual(2, len(self.my_lp()))
        with patch("industry.helpers.character_lp.DEADLINE_SECONDS", -1):
            self.assertEqual(2, len(self.my_lp()))
        read.assert_not_called()

    def sell(self, **changes):
        PilotFeature.objects.get(
            code="industry.loyalty.trade"
        ).affiliations.set([self.alliance])
        clear_feature_cache()
        with patch(
            "industry.tasks.notify_lp_buyback_order_created_task.delay"
        ):
            return self.post(
                "/orders",
                {
                    "loyalty_point_id": self.currency.pk,
                    "side": "sell",
                    "quantity": 100_000,
                    "seller_character_id": MAIN,
                    **changes,
                },
            )

    def alt_corporation(self, corporation_id=ALT_CORPORATION):
        """An alt whose corporation isn't in our own table, as most aren't."""
        EveCharacter.objects.create(
            character_id=ALT,
            character_name="Alt A",
            corporation_id=corporation_id,
            user=self.user,
        )
        return patch(
            "industry.helpers.lp_purchases.eve_corporation_names",
            side_effect=lambda ids: {
                pk: "Alt Holdings" for pk in ids if pk == ALT_CORPORATION
            },
        )

    def test_the_corporations_to_sell_from_are_the_pilots_own(self):
        with self.alt_corporation():
            mine = self.get("/sell-options").json()["corporations"]
            theirs = self.get("/sell-options", self.manager_token).json()
        self.assertEqual(
            [
                {"id": CORPORATION, "name": "Test Foundry"},
                {"id": ALT_CORPORATION, "name": "Alt Holdings"},
            ],
            mine,
        )
        self.assertNotIn(
            ALT_CORPORATION, [c["id"] for c in theirs["corporations"]]
        )

    def test_an_npc_corporation_has_no_lp_to_sell(self):
        with self.alt_corporation(1_000_168) as names:
            mine = self.get("/sell-options").json()["corporations"]
            refused = self.sell(
                seller_character_id=None, seller_corporation_id=1_000_168
            )
        self.assertEqual([CORPORATION], [c["id"] for c in mine])
        self.assertEqual(400, refused.status_code)
        self.assertNotIn(1_000_168, set().union(*names.call_args.args))

    def test_a_corporation_eve_cant_name_is_left_out(self):
        with self.alt_corporation() as names:
            names.side_effect = lambda ids: {}
            mine = self.get("/sell-options").json()["corporations"]
        self.assertEqual([CORPORATION], [c["id"] for c in mine])

    @patch("industry.helpers.corporation_names.EsiClient")
    def test_eves_corporation_names_are_kept_when_eve_is_down(self, client):
        ask = client.return_value.resolve_universe_names
        ask.return_value = EsiResponse(
            200, data=[{"id": 981, "name": "Kept", "category": "corporation"}]
        )
        self.assertEqual({981: "Kept"}, eve_corporation_names({981}))
        ask.return_value = EsiResponse(ERROR_CALLING_ESI)
        for _ in range(2):
            self.assertEqual({981: "Kept"}, eve_corporation_names({981, 982}))
        # Asked for the new one only, and not again right away.
        self.assertEqual([[981], [982]], [c.args[0] for c in ask.mock_calls])

    def test_eve_is_asked_before_the_purchase_takes_its_lock(self):
        depth = len(connection.savepoint_ids)
        seen = []

        def names(*_):
            seen.append(len(connection.savepoint_ids) - depth)
            return {}

        with patch(
            "industry.helpers.lp_purchases.eve_corporation_names", names
        ):
            self.order()
        self.assertEqual(0, seen[0])

    def test_selling_from_a_corporation_names_it_on_the_order(self):
        with self.alt_corporation():
            made = self.sell(
                seller_character_id=None,
                seller_corporation_id=ALT_CORPORATION,
            )
        self.assertEqual(201, made.status_code, made.json())
        (mine,) = self.get("/orders/mine").json()
        for order in (made.json(), mine):
            self.assertEqual(ALT_CORPORATION, order["seller_corporation_id"])
            self.assertEqual("Alt Holdings", order["seller_corporation_name"])
            self.assertIsNone(order["seller_character_id"])

    def test_selling_from_a_corporation_must_be_yours_and_the_only_one(self):
        with self.alt_corporation():
            for changes in (
                {"seller_character_id": None, "seller_corporation_id": 98_999},
                {"seller_corporation_id": ALT_CORPORATION},
            ):
                with self.subTest(changes):
                    self.assertEqual(400, self.sell(**changes).status_code)
        self.assertFalse(
            IndustryLoyaltyPointMarketOrder.objects.exists(),
        )

    def test_selling_at_another_price_than_the_page_said_is_refused(self):
        refused = self.sell(expected_isk_per_lp=701)
        self.assertEqual(400, refused.status_code)
        self.assertIn("price changed", refused.json()["detail"])
        self.assertEqual(201, self.sell(expected_isk_per_lp=700).status_code)
        self.currency.default_isk_per_lp = 0
        self.currency.save()
        refused = self.sell(expected_isk_per_lp=0)
        self.assertIn("aren't buying", refused.json()["detail"])

    def test_selling_from_a_character_must_be_yours(self):
        PilotFeature.objects.get(
            code="industry.loyalty.trade"
        ).affiliations.set([self.alliance])
        clear_feature_cache()
        body = {
            "loyalty_point_id": self.currency.pk,
            "side": "sell",
            "quantity": 100_000,
        }
        with patch(
            "industry.tasks.notify_lp_buyback_order_created_task.delay"
        ):
            refused = self.post("/orders", {**body, "seller_character_id": 1})
            self.assertEqual(400, refused.status_code)
            made = self.post("/orders", {**body, "seller_character_id": MAIN})
        self.assertEqual(201, made.status_code, made.json())
        self.assertEqual("Test Builder", made.json()["seller_character_name"])
        mine = self.get("/orders/mine").json()
        self.assertEqual([made.json()["id"]], [o["id"] for o in mine])
        self.assertEqual(
            [], self.get("/orders/mine", self.manager_token).json()
        )
