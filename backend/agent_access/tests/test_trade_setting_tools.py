"""Buyback, LP, sourcing and delivery locations through an assistant (#3850,
step 5): who may ask, the price rules, and that only a chief approves."""

import json

from agent_access import rules
from agent_access.models import AgentPilotCall
from agent_access.tests.test_change_tools import ChangeCase
from app.testing import auth_headers
from buyback.models import (
    BUYBACK_CORPORATION_ID,
    BuybackAcceptedItem,
    BuybackContract,
    EveBuybackSettings,
)
from buyback.tests.helpers import ensure_type
from eveonline.models import EveLocation
from eveuniverse.models import EveIndustryActivityProduct
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from industry.models import (
    IndustryLoyaltyPoint,
    IndustryLoyaltyPointMarketOrder,
    IndustryLoyaltyPointPriceHistory,
    IndustryProduct,
)
from industry.models.product import Strategy
from manage_hub.assistant_requests import THE_PILOT
from manage_hub.models import AssistantRequest
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
)

VELDSPAR = 1230


class TradeCase(ChangeCase):
    """`self.pilot` is a chief of the Supply group in `code`."""

    code = "supply.mining"

    def setUp(self):
        super().setUp()
        self.supply = Tribe.objects.create(name="Supply", slug="supply")
        self.group = self.supply_group(self.code)
        self.join(self.pilot)
        TribeGroupChief.objects.create(tribe_group=self.group, user=self.pilot)
        SyncCommand().handle()
        clear_feature_cache()

    def supply_group(self, code):
        return TribeGroup.objects.create(
            tribe=self.supply, name=code.split(".")[1], code=code
        )

    def join(self, user):
        TribeGroupMembership.objects.create(
            user=user,
            tribe_group=self.group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )

    def request(self, tool, /, **args):
        """Preview, confirm and send: the request a chief decides on."""
        preview = self.preview(tool, **args)
        self.assertEqual(preview["mode"], rules.NEEDS_APPROVAL)
        data, result = self.result(tool, **args, **self.confirmed(preview))
        self.assertFalse(result["isError"], result)
        self.assertFalse(data["saved"])
        with self.captureOnCommitCallbacks(execute=True):
            _, result = self.result("send_request", code=data["draft"]["code"])
        self.assertFalse(result["isError"], result)
        return AssistantRequest.objects.get()

    def approve(self, request, now, user=None):
        change = request.changes.get()
        response = self.client.post(
            f"/api/manage/requests/{request.pk}/approve",
            json.dumps({"changes": [{"id": change.pk, "now": now}]}),
            content_type="application/json",
            **auth_headers(user or self.pilot),
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["state"], "approved")


class BuybackTest(TradeCase):
    def setUp(self):
        super().setUp()
        settings = EveBuybackSettings.load()
        settings.demand_jita_buy = 0.9
        settings.save()
        veldspar = ensure_type(
            type_id=VELDSPAR,
            name="Veldspar",
            group_id=450,
            group_name="Veldspar",
            category_id=25,
            category_name="Asteroid",
        )
        self.item, _ = BuybackAcceptedItem.objects.update_or_create(
            eve_type=veldspar,
            defaults={
                "active": True,
                "category": BuybackAcceptedItem.Category.values[0],
            },
        )
        for number in (701, 702):
            self.contract(number)

    def contract(self, number, assignee=BUYBACK_CORPORATION_ID):
        return BuybackContract.objects.create(
            contract_id=number,
            corporation=self.corporation(98100000 + number),
            type="item_exchange",
            status="finished",
            issuer_id=1,
            assignee_id=assignee,
            price=25_000_000,
        )

    def rate(self, value, evidence="contract 701", **more):
        return {
            "change": "rate",
            "field": "demand_jita_buy",
            "value": str(value),
            "evidence": evidence,
            **more,
        }

    def test_a_rate_waits_for_a_chief(self):
        preview = self.preview("change_buyback", **self.rate(95))
        self.assertEqual(
            (preview["current"], preview["after"]), ("90%", "95%")
        )
        self.assertIn("25.0M ISK", preview["evidence"][0]["text"])
        self.assertEqual(len(preview["effect"]), 3)
        request = self.request("change_buyback", **self.rate(95))
        self.assertEqual(request.approver_group, "supply.mining")
        self.assertEqual(EveBuybackSettings.load().demand_jita_buy, 0.9)
        self.approve(request, 0.9)
        self.assertEqual(EveBuybackSettings.load().demand_jita_buy, 0.95)

    def test_a_rate_needs_evidence_about_buyback(self):
        self.contract(800, assignee=1)
        for evidence in ("contract 800", "contract 999", "killmail 1"):
            with self.subTest(evidence):
                self.refused(
                    "bring evidence",
                    "change_buyback",
                    **self.rate(95, evidence=evidence),
                )

    def test_a_big_step_needs_two(self):
        self.refused("bring evidence", "change_buyback", **self.rate(67))
        self.preview(
            "change_buyback",
            **self.rate(67, evidence="contract 701, contract 702"),
        )

    def test_a_rate_cannot_drift_far_in_a_week(self):
        self.approve(
            self.request(
                "change_buyback",
                **self.rate(65, evidence="contract 701, contract 702"),
            ),
            0.9,
        )
        AssistantRequest.objects.all().delete()
        self.refused(
            "price drift",
            "change_buyback",
            **self.rate(45, evidence="contract 701, contract 702"),
        )

    def test_an_item_is_switched_off_by_a_chief(self):
        request = self.request(
            "change_buyback", change="item", item="Veldspar", value="off"
        )
        self.assertEqual(request.approver_group, "supply.mining")
        self.item.refresh_from_db()
        self.assertTrue(self.item.active)
        self.approve(request, True)
        self.item.refresh_from_db()
        self.assertFalse(self.item.active)

    def test_what_does_not_fit(self):
        for args in (
            {"change": "item", "value": "off"},
            {"change": "item", "item": "Veldspar", "value": "85"},
            {"change": "rate", "value": "85"},
        ):
            with self.subTest(args):
                self.refused("a value that fits", "change_buyback", **args)

    def test_a_member_asks_and_cannot_approve(self):
        member = self.member("miner")
        self.join(member)
        clear_feature_cache()
        self.key = self.token(member)
        request = self.request("change_buyback", **self.rate(95))
        response = self.client.post(
            f"/api/manage/requests/{request.pk}/approve",
            json.dumps(
                {"changes": [{"id": request.changes.get().pk, "now": 0.9}]}
            ),
            content_type="application/json",
            **auth_headers(member),
        )
        self.assertIn(response.status_code, (403, 404))
        self.assertEqual(EveBuybackSettings.load().demand_jita_buy, 0.9)


class LpPriceTest(TradeCase):
    code = "supply.loyalty-points"

    def setUp(self):
        super().setUp()
        self.lp, _ = IndustryLoyaltyPoint.objects.get_or_create(
            corporation_id=1000182,
            defaults={"name": "Tribal Liberation Force"},
        )
        self.lp.volume_discounts.all().delete()
        self.lp.default_isk_per_lp, self.lp.sell_isk_per_lp = 700, 900
        self.lp.is_active = True
        self.lp.save()
        IndustryLoyaltyPointPriceHistory.objects.all().delete()
        self.order = self.lp_order()

    def lp_order(self, **fields):
        return IndustryLoyaltyPointMarketOrder.objects.create(
            loyalty_point=self.lp,
            side="sell",
            quantity=100_000,
            isk_per_lp=700,
            created_by=self.pilot,
            **fields,
        )

    def price(self, value, field="default_isk_per_lp", evidence=None):
        return {
            "change": "price",
            "lp": self.lp.name,
            "field": field,
            "value": str(value),
            "evidence": evidence or f"order {self.order.pk}",
        }

    def test_a_price_waits_for_a_chief(self):
        preview = self.preview("change_lp_price", **self.price(750))
        self.assertIn("100,000 LP at 700", preview["evidence"][0]["text"])
        self.assertIn(
            "We pay 750 and sell at 900 ISK per LP", preview["effect"]
        )
        request = self.request("change_lp_price", **self.price(750))
        self.assertEqual(request.approver_group, self.code)
        self.approve(request, 700)
        self.lp.refresh_from_db()
        self.assertEqual(self.lp.default_isk_per_lp, 750)
        # That step counts toward the week.
        AssistantRequest.objects.all().delete()
        other = self.lp_order()
        self.refused(
            "price drift",
            "change_lp_price",
            **self.price(
                1090, evidence=f"order {self.order.pk}, order {other.pk}"
            ),
        )

    def test_a_cancelled_order_is_no_evidence(self):
        order = self.lp_order(status="cancelled")
        self.refused(
            "bring evidence",
            "change_lp_price",
            **self.price(750, evidence=f"order {order.pk}"),
        )

    def test_buying_is_switched_off_without_evidence(self):
        args = {
            "change": "price",
            "lp": self.lp.name,
            "field": "allow_buy",
            "value": "off" if self.lp.allow_buy else "on",
        }
        self.assertEqual(
            self.preview("change_lp_price", **args)["after"], args["value"]
        )


class IndustrySettingTest(TradeCase):
    code = "supply.production"

    def setUp(self):
        super().setUp()
        self.thing = ensure_type(
            type_id=999301,
            name="Thing",
            group_id=1,
            group_name="G",
            category_id=1,
            category_name="C",
        )
        self.product = IndustryProduct.objects.create(
            eve_type=self.thing, strategy=Strategy.IMPORTED
        )
        self.place = EveLocation.objects.create(
            location_id=1999101,
            location_name="Delivery Keepstar",
            short_name="DK",
            solar_system_id=300101,
            solar_system_name="Sys",
        )

    def test_a_strategy_waits_for_a_chief(self):
        request = self.request(
            "change_product_strategy",
            change="strategy",
            product="Thing",
            strategy="supplied",
        )
        self.assertEqual(request.approver_group, self.code)
        self.product.refresh_from_db()
        self.assertEqual(self.product.strategy, "imported")
        self.approve(request, "imported")
        self.product.refresh_from_db()
        self.assertEqual(self.product.strategy, "supplied")

    def test_what_has_no_blueprint_cannot_be_built(self):
        self.refused(
            "a value that fits",
            "change_product_strategy",
            change="strategy",
            product="Thing",
            strategy="produced",
        )

    def buildable(self, pk, name):
        ship, blueprint = (
            ensure_type(
                type_id=number,
                name=label,
                group_id=1,
                group_name="G",
                category_id=1,
                category_name="C",
            )
            for number, label in ((pk, name), (pk + 1, f"{name} Blueprint"))
        )
        EveIndustryActivityProduct.objects.create(
            eve_type=blueprint,
            activity_id=1,
            product_eve_type=ship,
            quantity=1,
        )
        return ship

    def test_products_are_added_once_the_pilot_approves(self):
        tool = "change_product_strategy"
        self.buildable(999310, "Scorpion")
        self.buildable(999320, "Scorpion Navy Issue")
        args = {"change": "add", "product": "scorpion, 999320"}
        preview = self.preview(tool, **args)
        self.assertEqual(preview["mode"], rules.NEEDS_APPROVAL)
        data, result = self.result(tool, **args, **self.confirmed(preview))
        self.assertFalse(result["isError"], result)
        self.assertFalse(data["saved"])
        request = AssistantRequest.objects.get(pk=data["request"])
        self.assertEqual(request.approver_group, THE_PILOT)
        added = IndustryProduct.objects.filter(strategy=Strategy.PRODUCED)
        self.assertFalse(added.exists())
        self.approve(
            request,
            "Scorpion: not a product yet, "
            "Scorpion Navy Issue: not a product yet",
        )
        self.assertEqual(
            list(
                added.order_by("eve_type_id").values_list(
                    "eve_type__name", flat=True
                )
            ),
            ["Scorpion", "Scorpion Navy Issue"],
        )

    def test_what_cannot_be_added(self):
        self.buildable(999310, "Scorpion")
        for product, more, rule in (
            ("Scorp", {}, "one clear target"),
            ("Scorpion, Nothing", {}, "one clear target"),
            (" , ", {}, "a value that fits"),
            ("Thing", {}, "a value that fits"),  # a product already
            ("Scorpion Blueprint", {}, "a value that fits"),
            ("Scorpion", {"strategy": "imported"}, "a value that fits"),
            (",".join(["Scorpion"] * 21), {}, "a value that fits"),
        ):
            with self.subTest(product=product[:20], **more):
                self.refused(
                    rule,
                    "change_product_strategy",
                    change="add",
                    product=product,
                    **more,
                )
                AgentPilotCall.objects.all().delete()
        self.refused(
            "a value that fits",
            "change_product_strategy",
            change="strategy",
            product="Thing",
        )

    def location(self, change, **more):
        return {"change": change, "location": "Delivery Keepstar", **more}

    def test_a_location_is_added_renamed_and_switched(self):
        tool = "change_delivery_location"
        self.refused("one clear target", tool, **self.location("switch_off"))
        for change, more, now in (
            ("add", {}, "DK, takes deliveries"),
            ("rename", {"short_name": "Keep"}, "Keep, takes deliveries"),
            ("switch_off", {}, "Keep, off"),
        ):
            with self.subTest(change):
                data = self.change(tool, **self.location(change, **more))
                self.assertEqual(data["now"], now)
        self.place.refresh_from_db()
        self.assertFalse(self.place.industry_delivery)

    def test_a_location_that_is_already_there_or_needs_a_name(self):
        tool = "change_delivery_location"
        self.change(tool, **self.location("add"))
        self.refused("one clear target", tool, **self.location("add"))
        self.refused("a value that fits", tool, **self.location("rename"))
        self.refused(
            "a value that fits",
            tool,
            **self.location("switch_off", short_name="Other"),
        )


class WhoGetsTheToolsTest(TradeCase):
    def test_a_plain_member_gets_none_of_the_settings(self):
        names = self.tool_names(self.token(self.member("plain")))
        for tool in (
            "change_buyback",
            "change_lp_price",
            "change_product_strategy",
            "change_delivery_location",
        ):
            self.assertNotIn(tool, names)
        for tool in (
            "take_industry_work",
            "save_build_plan",
            "change_market_order",
        ):
            self.assertIn(tool, names)
