"""The pilot's own fitting buy orders through an assistant (#3850, step 5)."""

from agent_access.tests.test_change_tools import ChangeCase
from fittings.models import EveFitting, EveFittingModuleSubstitution
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import PilotFeature
from market.helpers.fitting_buy_plan import (
    build_shopping_plan,
    sync_order_items,
)
from market.models.fitting_buy_order import (
    FittingBuyOrder,
    FittingBuyOrderLine,
)
from market.tests.test_fitting_buy_orders import _type

TOOL = "change_market_order"


class BuyOrderTest(ChangeCase):
    """`self.pilot` buys ten Probes: a Damage Control II and an
    Afterburner each."""

    def setUp(self):
        super().setUp()
        SyncCommand().handle()
        clear_feature_cache()
        self.hull = _type(1619, "Probe")
        self.control = _type(2048, "Damage Control II")
        self.burner = _type(583, "1MN Afterburner II")
        self.cheap = _type(2046, "Damage Control I")
        self.probe = self.fitted("Probe Fit")
        self.order = FittingBuyOrder.objects.create(owner=self.pilot)
        FittingBuyOrderLine.objects.create(
            order=self.order, fitting=self.probe, quantity=10
        )
        sync_order_items(self.order)

    def fitted(self, name):
        return EveFitting.objects.create(
            name=name,
            ship_id=self.hull.id,
            description="test",
            eft_format=(
                f"[Probe, {name}]\nDamage Control II\n1MN Afterburner II\n"
            ),
        )

    def on(self, action, **more):
        return {"action": action, "order_id": self.order.pk, **more}

    def to_buy(self):
        fresh = FittingBuyOrder.objects.get(pk=self.order.pk)
        return build_shopping_plan(fresh).buy

    def test_an_order_is_started(self):
        data = self.change(
            TOOL, action="start", fitting_id=self.probe.pk, quantity=3
        )
        self.assertEqual(
            (data["before"], data["now"]), ("1 orders", "2 orders")
        )
        order = FittingBuyOrder.objects.latest("pk")
        self.assertEqual(order.owner, self.pilot)
        self.assertEqual(order.lines.get().quantity, 3)

    def test_fits_are_added_changed_and_taken_off(self):
        other = self.fitted("Scanner")
        args = self.on("set_fit", fitting_id=other.pk, quantity=2)
        data = self.change(TOOL, **args)
        self.assertEqual(data["now"], "10 × Probe Fit, 2 × Scanner")
        self.change(TOOL, **{**args, "quantity": 4})
        data = self.change(TOOL, **self.on("remove_fit", fit="Scanner"))
        self.assertEqual(data["now"], "10 × Probe Fit")

    def test_a_swap_changes_the_shopping_list(self):
        args = self.on(
            "swap_module",
            module="Damage Control II",
            replacement="damage control i",
        )
        preview = self.preview(TOOL, **args)
        self.assertIn("Damage Control II → Damage Control I", preview["after"])
        # The preview tried it out and took it back.
        self.assertEqual(self.order.lines.get().swaps, [])
        self.assertEqual(self.to_buy()[self.control.id], 10)
        self.change(TOOL, **args)
        self.assertEqual(self.to_buy()[self.cheap.id], 10)

    def test_a_module_is_split_and_the_split_undone(self):
        EveFittingModuleSubstitution.objects.create(
            fitting=self.probe,
            preferred_module=self.control,
            substitute_module=self.cheap,
        )
        args = self.on("split_module", module="Damage Control II")
        data = self.change(
            TOOL,
            **args,
            paste="Damage Control I x 4; Damage Control II x 6",
        )
        self.assertIn("4 × Damage Control I", data["now"])
        self.assertEqual(self.change(TOOL, **args)["now"], "not split")

    def test_a_split_with_an_item_nobody_knows(self):
        self.refused(
            "a value that fits",
            TOOL,
            **self.on(
                "split_module",
                module="Damage Control II",
                paste="Damage Control II x 6\nMade Up Thing x 4",
            ),
        )

    def test_stock_and_prices_are_pasted(self):
        self.change(
            TOOL, **self.on("paste_stock", paste="Damage Control II\t4")
        )
        self.assertEqual(self.to_buy()[self.control.id], 6)
        args = self.on("paste_prices", paste="Damage Control II\t12345.67")
        preview = self.preview(TOOL, **args)
        self.assertEqual(preview["prices"][0]["price"], "12345.67")
        item = self.order.items.get(eve_type=self.control)
        self.assertIsNone(item.unit_price)
        self.change(TOOL, **args)
        item.refresh_from_db()
        self.assertEqual(str(item.unit_price), "12345.67")

    def test_hulls_are_counted_or_not(self):
        args = self.on("count_hulls", switch="on")
        self.assertEqual(self.change(TOOL, **args)["now"], "on")
        self.assertEqual(self.to_buy()[self.hull.id], 10)
        self.refused("nothing to change", TOOL, **args)

    def test_only_the_owner_changes_an_order(self):
        FittingBuyOrder.objects.update(owner=self.member("other"))
        for args in (
            self.on("set_fit", fitting_id=self.probe.pk, quantity=1),
            self.on("remove_fit", fit="Probe Fit"),
            self.on("swap_module", module="Probe", replacement="Probe"),
            self.on("split_module", module="Probe"),
            self.on("paste_stock", paste="Probe 1"),
            self.on("paste_prices", paste="Probe 1"),
            self.on("count_hulls", switch="on"),
        ):
            with self.subTest(args["action"]):
                self.refused("the site said no", TOOL, **args)

    def test_staff_do_not_change_others_orders_with_an_assistant(self):
        FittingBuyOrder.objects.update(owner=self.member("other"))
        self.pilot.is_staff = True
        self.pilot.save()
        self.refused(
            "the site said no", TOOL, **self.on("count_hulls", switch="on")
        )

    def test_a_pilot_who_may_not_order_starts_nothing(self):
        PilotFeature.objects.get(
            code="market.fitting_buy_orders.create"
        ).affiliations.clear()
        clear_feature_cache()
        args = {
            "action": "start",
            "fitting_id": self.probe.pk,
            "quantity": 1,
        }
        self.refused("the site said no", TOOL, **args)
        self.assertEqual(FittingBuyOrder.objects.count(), 1)

    def test_reading_one_order(self):
        data = self.data(
            self.key,
            "get_market",
            section="fitting_order",
            order_id=self.order.pk,
        )
        self.assertNotIn("stock_paste", data)
        self.assertNotIn("fits_eft", data)

    def test_an_action_says_what_it_needs(self):
        for args in (
            {"action": "start", "quantity": 1},
            {"action": "start", "fitting_id": 1},
            {"action": "count_hulls", "switch": "on"},
            self.on("count_hulls"),
            self.on("remove_fit"),
            self.on("swap_module", module="Damage Control II"),
            self.on("paste_stock"),
        ):
            with self.subTest(args):
                self.refused("a value that fits", TOOL, **args)
