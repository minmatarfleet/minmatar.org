"""Orders an assistant fills in and the pilot places on the site (#3850,
step 5): buyback stock, LP, a message to a refiner and industry orders."""

from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.utils import timezone

from agent_access.tests.test_change_tools import ChangeCase
from app.testing import auth_headers
from buyback.models import (
    BuybackLedgerEntry,
    BuybackPurchaseOrder,
)
from buyback.tests.helpers import ensure_type
from campaigns.models import Campaign, CampaignStatus
from discord.models import DiscordUser
from eveonline.helpers.characters import set_primary_character
from eveonline.models import (
    EveCharacterSkill,
    EveCorporation,
    EveLocation,
)
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointMarketOrder,
    IndustryLoyaltyPointPurchase,
    IndustryManageAudit,
    IndustryOrder,
    IndustryOrderItem,
    IndustryOrderItemAssignment,
    RefiningHelper,
)
from manage_hub.models import AssistantRequest
from market.models import EveMarketItemLocationPrice
from notifications.models import (
    NotificationDelivery,
    NotificationPreference,
)
from tribes.models import Tribe, TribeGroup, TribeGroupChief

STOCK = "order_from_buyback"
LP = "order_lp"
ASK = "ask_a_refiner"
PLACE = "place_industry_order"
CANCEL = "cancel_industry_order"
FOUNDRY = 98000077


class PilotApprovesCase(ChangeCase):
    """`self.pilot` is a member whose main is "First Pilot"."""

    def setUp(self):
        super().setUp()
        EveCorporation.objects.create(
            corporation_id=FOUNDRY, name="Test Foundry"
        )
        self.main.corporation_id = FOUNDRY
        self.main.save()
        set_primary_character(self.pilot, self.main)
        SyncCommand().handle()
        clear_feature_cache()
        # Several refusals in one test aren't an assistant stuck in a loop.
        patcher = mock.patch("agent_access.rules.SAME_MISTAKES", 99)
        patcher.start()
        self.addCleanup(patcher.stop)
        for task in (
            "notifications.service.deliver_notification",
            "buyback.helpers.purchase_orders"
            ".notify_buyback_purchase_created_task",
            "industry.tasks.notify_lp_buyback_order_created_task",
            "industry.helpers.lp_purchase_discord.tell_team",
            "industry.endpoints.orders.post_order"
            ".compute_order_profit_breakdown_task",
            "industry.endpoints.orders.post_order"
            ".emit_order_created_notification",
        ):
            patcher = mock.patch(task)
            patcher.start()
            self.addCleanup(patcher.stop)

    def filed(self, tool, /, **args) -> AssistantRequest:
        """Preview and confirm: the request the pilot decides on."""
        preview = self.preview(tool, **args)
        data, result = self.result(tool, **args, **self.confirmed(preview))
        self.assertFalse(result["isError"], result)
        self.assertFalse(data["saved"])
        return AssistantRequest.objects.get(pk=data["request"])

    def approve(self, request, user=None):
        """What the page shows, then Approve."""
        url = f"/api/manage/requests/{request.pk}"
        headers = auth_headers(user or self.pilot)
        rows = self.client.get(url, **headers).json().get("changes", [])
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                f"{url}/approve",
                {"changes": [{"id": r["id"], "now": r["now"]} for r in rows]},
                content_type="application/json",
                **headers,
            )

    def approved(self, request):
        answer = self.approve(request)
        self.assertEqual(200, answer.status_code, answer.content)

    def make_chief(self, code):
        tribe, _ = Tribe.objects.get_or_create(name="Supply", slug="supply")
        group = TribeGroup.objects.create(
            tribe=tribe, name=code.split(".")[1], code=code
        )
        TribeGroupChief.objects.create(tribe_group=group, user=self.pilot)
        SyncCommand().handle()
        clear_feature_cache()


class BuybackStockTest(PilotApprovesCase):
    """Buyback has 50 Water at 100 ISK."""

    def setUp(self):
        super().setUp()
        water = ensure_type(
            type_id=3645,
            name="Water",
            group_id=1042,
            group_name="Basic Commodities - Tier 1",
            category_id=43,
            category_name="Planetary Commodities",
        )
        jita = EveLocation.objects.create(
            location_id=60003760,
            location_name="Jita IV - Moon 4",
            solar_system_id=30000142,
            solar_system_name="Jita",
            short_name="Jita",
            region_id=10000002,
            price_baseline=True,
            prices_active=True,
        )
        self.price = EveMarketItemLocationPrice.objects.create(
            location=jita,
            item=water,
            buy_price=Decimal(100),
            sell_price=Decimal(100),
            split_price=Decimal(100),
        )
        BuybackLedgerEntry.objects.create(
            eve_type=water,
            quantity=50,
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            source_id="in:water",
            occurred_at=timezone.now(),
        )
        self.args = {"action": "order", "paste": "Water\t10"}

    def test_the_pilot_approves_the_items_and_the_total(self):
        request = self.filed(STOCK, **self.args)
        self.assertFalse(BuybackPurchaseOrder.objects.exists())
        shown = request.changes.get().new
        self.assertIn("10 × Water at 100.00 ISK", shown)
        self.assertIn("You pay 1,000 ISK", shown)
        self.approved(request)
        order = BuybackPurchaseOrder.objects.get()
        self.assertEqual(
            (self.pilot, 1000, "First Pilot"),
            (order.created_by, order.contract_total, order.character_name),
        )

    def test_what_is_not_in_stock_is_left_out_and_said(self):
        preview = self.preview(
            STOCK, action="order", paste="Water\t80\nNo Such Thing\t1"
        )
        self.assertIn("50 × Water at", preview["after"])
        self.assertIn("30 × Water", preview["after"])
        self.assertIn("No Such Thing", preview["after"])

    def test_a_price_that_moved_is_not_paid(self):
        request = self.filed(STOCK, **self.args)
        EveMarketItemLocationPrice.objects.update(
            buy_price=500, sell_price=500, split_price=500
        )
        self.assertEqual(409, self.approve(request).status_code)
        self.assertFalse(BuybackPurchaseOrder.objects.exists())

    def test_nothing_in_stock_or_too_many_waiting_is_refused(self):
        self.refused(
            "the site said no", STOCK, action="order", paste="Tritanium\t5"
        )
        for _ in range(3):
            BuybackPurchaseOrder.objects.create(
                created_by=self.pilot,
                source="stockpile",
                paste="",
                contract_total=1,
                sell_markup=0,
            )
        text = self.refused("the site said no", STOCK, **self.args)
        self.assertIn("pending purchases", text)

    def test_only_with_the_pilots_own_character(self):
        self.refused("one clear target", STOCK, **self.args, character="Rurik")


class LpTest(PilotApprovesCase):
    def setUp(self):
        super().setUp()
        self.currency, _ = IndustryLoyaltyPoint.objects.update_or_create(
            corporation_id=1000182,
            defaults={
                "name": "Tribal Liberation Force",
                "default_isk_per_lp": 600,
                "sell_isk_per_lp": 700,
                "express_isk_per_lp": 0,
                "is_active": True,
                "allow_buy": True,
                "allow_sell": True,
                "purchase_contract_to": "Test Conversion",
            },
        )
        self.currency.volume_discounts.all().delete()
        DiscordUser.objects.create(id=78, discord_tag="First", user=self.pilot)
        self.buy = {
            "side": "buy",
            "loyalty_point_id": self.currency.pk,
            "delivery": "lp",
            "quantity": 5000,
            "send_to": "Test Foundry",
        }
        self.sell = {
            "side": "sell",
            "loyalty_point_id": self.currency.pk,
            "quantity": 100_000,
            "character": "First Pilot",
        }

    def test_buying_costs_what_the_pilot_approved(self):
        request = self.filed(LP, **self.buy)
        self.assertFalse(IndustryLoyaltyPointPurchase.objects.exists())
        shown = request.changes.get().new
        self.assertIn("sent to Test Foundry", shown)
        self.assertIn("You pay 3,500,000 ISK in all", shown)
        self.approved(request)
        order = IndustryLoyaltyPointPurchase.objects.get()
        self.assertEqual(
            (self.pilot, 5000, 3_500_000, FOUNDRY),
            (order.buyer, order.quantity, order.total_isk, order.send_to_id),
        )

    def test_selling_is_at_the_published_price(self):
        request = self.filed(LP, **self.sell)
        shown = request.changes.get().new
        self.assertIn("We pay you 60,000,000 ISK", shown)
        self.approved(request)
        order = IndustryLoyaltyPointMarketOrder.objects.get()
        self.assertEqual(
            (self.pilot, "sell", 100_000, 600, "First Pilot"),
            (
                order.created_by,
                order.side,
                order.quantity,
                order.isk_per_lp,
                order.seller_character_name,
            ),
        )
        text = self.refused("the site said no", LP, **self.sell)
        self.assertIn("already have a sell order", text)

    def test_selling_from_a_corporation(self):
        self.refused(
            "a value that fits", LP, **self.sell, corporation="Test Foundry"
        )
        self.sell.pop("character")
        self.refused(
            "one clear target", LP, **self.sell, corporation="Someone Else"
        )
        request = self.filed(LP, **self.sell, corporation="Test Foundry")
        self.assertIn(
            "from Test Foundry's LP wallet", request.changes.get().new
        )
        self.approved(request)
        order = IndustryLoyaltyPointMarketOrder.objects.get()
        self.assertEqual(
            (FOUNDRY, "Test Foundry", None),
            (
                order.seller_corporation_id,
                order.seller_corporation_name,
                order.seller_character_id,
            ),
        )

    def test_a_price_that_moved_places_nothing(self):
        requests = [self.filed(LP, **self.buy), self.filed(LP, **self.sell)]
        IndustryLoyaltyPoint.objects.update(
            default_isk_per_lp=500, sell_isk_per_lp=900
        )
        for request in requests:
            self.assertEqual(409, self.approve(request).status_code)
        self.assertFalse(IndustryLoyaltyPointPurchase.objects.exists())
        self.assertFalse(IndustryLoyaltyPointMarketOrder.objects.exists())

    def test_what_the_site_refuses_is_said_before_the_pilot_is_asked(self):
        for args in (
            {**self.sell, "quantity": 150_001},
            {**self.sell, "quantity": 2_600_000},
            {**self.sell, "speed": "express"},
            {**self.buy, "quantity": 1_000_000_001},
            {**self.buy, "loyalty_point_id": self.currency.pk + 999},
        ):
            self.refused("the site said no", LP, **args)
        IndustryLoyaltyPoint.objects.update(allow_sell=False, allow_buy=False)
        self.refused("the site said no", LP, **self.sell)
        self.refused("the site said no", LP, **self.buy)

    def test_lp_goes_to_the_pilots_own_corporation_only(self):
        EveCorporation.objects.create(corporation_id=98000078, name="Other")
        self.refused(
            "one clear target", LP, **{**self.buy, "send_to": "Other"}
        )
        # Blueprints go to a character.
        self.refused(
            "one clear target", LP, **{**self.buy, "delivery": "blueprints"}
        )

    def test_no_tool_places_a_buy_order_for_the_conversion_team(self):
        self.approved(self.filed(LP, **self.buy))
        self.assertFalse(IndustryLoyaltyPointMarketOrder.objects.exists())


class RefinerTest(PilotApprovesCase):
    def setUp(self):
        super().setUp()
        self.other = self.character(self.member("busy"), 9100)
        self.other.character_name = "Busy"
        self.other.save()
        DiscordUser.objects.create(
            id=77, discord_tag="Busy", user=self.other.user
        )
        self.offer = RefiningHelper.objects.create(
            character=self.other, user=self.other.user
        )
        for skill_id in (3385, 3389):
            EveCharacterSkill.objects.create(
                character=self.other,
                skill_id=skill_id,
                skill_level=5,
                skill_points=1,
            )
        self.args = {
            "action": "send",
            "refiner": "Busy",
            "message": "Can you refine 3 Rorquals of ore on Sunday?",
        }

    def sent(self):
        return NotificationDelivery.objects.filter(
            user=self.other.user, notification_type__contains="refin"
        )

    def test_the_message_goes_once_the_pilot_approves_it(self):
        request = self.filed(ASK, **self.args)
        self.assertFalse(self.sent().exists())
        self.assertEqual(self.args["message"], request.changes.get().new)
        self.approved(request)
        self.assertTrue(self.sent().exists())

    def test_only_someone_who_offers_and_takes_messages(self):
        for channel in ("discord", "web", "eve_mail"):
            NotificationPreference.objects.update_or_create(
                user=self.other.user,
                notification_type="industry.refining.asked",
                channel=channel,
                defaults={"enabled": False},
            )
        text = self.refused("the site said no", ASK, **self.args)
        self.assertIn("doesn't take these messages", text)
        self.offer.delete()
        self.refused("one clear target", ASK, **self.args)

    def test_a_ping_in_the_message_is_refused(self):
        _, result = self.result(
            ASK, **{**self.args, "message": "@everyone refine this"}
        )
        self.assertTrue(result["isError"], result)


class IndustryOrderTest(PilotApprovesCase):
    def setUp(self):
        super().setUp()
        self.make_chief("supply.production")
        self.place = EveLocation.objects.create(
            location_id=1040000000001,
            location_name="Amamake - Fleet Home",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            short_name="Home",
            staging_active=True,
        )
        self.campaign = Campaign.objects.create(
            name="Summer Push",
            slug="summer-push",
            short_code="SUM",
            status=CampaignStatus.ACTIVE,
            start_at=timezone.now(),
            end_at=timezone.now() + timedelta(days=60),
        )
        self.hidden = Campaign.objects.create(
            name="Quiet Plan",
            slug="quiet-plan",
            short_code="QUI",
            status=CampaignStatus.ACTIVE,
            start_at=timezone.now(),
            end_at=timezone.now() + timedelta(days=60),
            undisclosed=True,
        )
        self.rifter = ensure_type(
            type_id=587,
            name="Rifter",
            group_id=25,
            group_name="Frigate",
            category_id=6,
            category_name="Ship",
        )
        self.day = (timezone.now() + timedelta(days=20)).date().isoformat()
        self.args = {
            "action": "place",
            "paste": "Rifter\t5",
            "needed_by": self.day,
            "location": "Home",
            "contract_to": "Test Foundry",
        }

    def order(self, character=None) -> IndustryOrder:
        order = IndustryOrder.objects.create(
            needed_by=self.day,
            character=character or self.main,
            location=self.place,
            contract_to="Test Foundry",
            public_short_code="ABC",
        )
        item = IndustryOrderItem.objects.create(
            order=order, eve_type=self.rifter, quantity=5
        )
        IndustryOrderItemAssignment.objects.create(
            order_item=item,
            character=self.character(self.member("builder"), 9200),
            quantity=2,
        )
        return order

    def test_an_order_is_placed_as_approved(self):
        request = self.filed(PLACE, **self.args, campaign="Summer Push")
        self.assertFalse(IndustryOrder.objects.exists())
        shown = request.changes.get().new
        for words in (
            "5 × Rifter",
            f"Needed by {self.day} at Home",
            "contracted to Test Foundry",
            "For Summer Push",
        ):
            self.assertIn(words, shown)
        self.approved(request)
        order = IndustryOrder.objects.get()
        self.assertEqual(
            (self.main, self.campaign, "Test Foundry", self.day),
            (
                order.character,
                order.campaign,
                order.contract_to,
                order.needed_by.isoformat(),
            ),
        )
        item = order.items.get()
        self.assertEqual((587, 5), (item.eve_type_id, item.quantity))

    def test_what_the_order_form_refuses(self):
        for rule, changed in (
            ("a value that fits", {"needed_by": "next week"}),
            ("a value that fits", {"paste": "Rifter\t5\nNo Such Thing\t1"}),
            ("the site said no", {"needed_by": "2020-01-01"}),
            ("one clear target", {"location": "Jita"}),
            ("one clear target", {"contract_to": "Someone Else"}),
        ):
            self.refused(rule, PLACE, **{**self.args, **changed})

    def test_market_members_order_only_what_is_produced(self):
        TribeGroupChief.objects.all().delete()
        self.assertNotIn(PLACE, self.tool_names(self.key))
        with mock.patch(
            "industry.helpers.order_submit.user_can_submit_produced_orders",
            return_value=True,
        ):
            text = self.refused("the site said no", PLACE, **self.args)
        self.assertIn("Only produced supply-chain", text)

    def test_the_campaign_is_set_and_cleared(self):
        order = self.order()
        on = {"action": "set_campaign", "order_id": order.pk}
        self.approved(self.filed(PLACE, **on, campaign="Summer"))
        order.refresh_from_db()
        self.assertEqual(self.campaign, order.campaign)
        self.approved(
            self.filed(PLACE, action="clear_campaign", order_id=order.pk)
        )
        order.refresh_from_db()
        self.assertIsNone(order.campaign)

    def test_an_undisclosed_campaign_is_never_named(self):
        order = self.order()
        text = self.refused(
            "one clear target",
            PLACE,
            action="set_campaign",
            order_id=order.pk,
            campaign="Quiet Plan",
        )
        self.assertNotIn("quiet-plan", text)
        order.campaign = self.hidden
        order.save()
        EveLocation.objects.create(
            location_id=1040000000002,
            location_name="Quiet Forward Base",
            solar_system_id=30002538,
            solar_system_name="Vard",
            short_name="Quiet Base",
            industry_delivery=True,
            deployment_campaign=self.hidden,
        )
        for rule, args in (
            (
                "the site said no",
                {"action": "clear_campaign", "order_id": order.pk},
            ),
            ("one clear target", {**self.args, "location": "Nowhere"}),
        ):
            self.assertNotIn("Quiet", self.refused(rule, PLACE, **args))

    def test_the_owner_cancels_their_own(self):
        order = self.order()
        request = self.filed(CANCEL, action="cancel", order_id=order.pk)
        row = request.changes.get()
        self.assertIn("5 × Rifter, for First Pilot", row.old)
        self.assertIn("1 characters took work", row.old)
        self.assertTrue(IndustryOrder.objects.exists())
        self.approved(request)
        self.assertFalse(IndustryOrder.objects.exists())

    def test_a_chief_cancels_anothers_and_says_why(self):
        order = self.order(self.character(self.member("owner"), 9300))
        args = {"action": "cancel", "order_id": order.pk}
        self.refused("a value that fits", CANCEL, **args)
        why = "The doctrine dropped this ship"
        self.approved(self.filed(CANCEL, **args, message=why))
        self.assertFalse(IndustryOrder.objects.exists())
        self.assertEqual(why, IndustryManageAudit.objects.get().reason)

    def test_nobody_else_cancels_or_moves_it(self):
        self.order()
        theirs = self.order_of_another()
        TribeGroupChief.objects.all().delete()
        # They still own an order, so the tool is there for that one.
        self.assertIn(CANCEL, self.tool_names(self.key))
        self.refused(
            "the site said no", CANCEL, action="cancel", order_id=theirs.pk
        )
        IndustryOrder.objects.filter(character=self.main).delete()
        self.assertNotIn(CANCEL, self.tool_names(self.key))

    def order_of_another(self) -> IndustryOrder:
        return IndustryOrder.objects.create(
            needed_by=self.day,
            character=self.character(self.member("owner"), 9300),
            public_short_code="XYZ",
        )

    def test_a_chief_who_lost_the_role_cannot_approve(self):
        order = self.order(self.character(self.member("owner"), 9300))
        request = self.filed(
            CANCEL,
            action="cancel",
            order_id=order.pk,
            message="The doctrine dropped this ship",
        )
        TribeGroupChief.objects.all().delete()
        self.assertEqual(409, self.approve(request).status_code)
        self.assertTrue(IndustryOrder.objects.filter(pk=order.pk).exists())
