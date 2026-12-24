"""Ship orders: pricing, ordering, supplying and the contracts (#3882)."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.db import connection
from django.db.models import signals
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from app.testing import auth_headers
from eveonline.character_sync import (
    CONTRACT_ITEMS,
    CONTRACTS,
    SECTIONS_BY_NAME,
    SHIP_HAUL_INTERVAL,
    load_audiences,
)
from eveonline.client import NO_VALID_ACCESS_TOKEN, EsiClient, EsiResponse
from eveonline.models import (
    EveCharacter,
    EveCharacterContract,
    EveCharacterContractItem,
    EveCharacterSyncState,
    EveLocation,
    EvePlayer,
)
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting
from freight.models import EveFreightRoute
from freight.tests_contract_queue import make_hauler
from groups.helpers.feature_access import clear_feature_cache
from groups.models import AffiliationType, PilotFeature, UserAffiliation
from market.models import (
    EveMarketContract,
    EveMarketItemLocationPrice,
    FittingBuyOrderStatus,
    ShipOrder,
    ShipOrderSettings,
)
from market.ship_orders import pricing
from market.ship_orders.follow import follow_orders
from notifications.models import NotificationDelivery

BASE = "/api/market/ship-orders"
MILLION = 1_000_000
JITA, AMAMAKE, HUOLA = 9001, 9002, 9003
TYPHOON, GUARDIAN, CHIMERA, GUN, AMMO = 644, 11987, 23915, 501, 502
Status = ShipOrder.Status


class ShipOrderBase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.addCleanup(clear_feature_cache)
        cache.clear()
        self._universe()
        self._places()
        scopes = patch(
            "market.ship_orders.service.has_scopes", return_value=True
        )
        self.has_scopes = scopes.start()
        self.addCleanup(scopes.stop)
        jita_check = patch("market.ship_orders.service.ensure_jita_check")
        self.jita_check = jita_check.start()
        self.addCleanup(jita_check.stop)
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        self.alliance = AffiliationType.objects.create(
            name="Alliance",
            priority=10,
            group=Group.objects.create(name="Alliance Group"),
        )
        # Also links every feature.
        make_hauler(User.objects.create(username="member"))
        self.testers = Group.objects.create(name="Ship Orders Testers")
        PilotFeature.objects.get(code="market.ship_orders").auth_groups.set(
            [self.testers]
        )
        self.buyer = self.make_pilot("Mara Oske", 101)
        self.supplier = self.make_pilot("Kara Voss", 201)
        self.other = self.make_pilot("Tovil Harn", 301)
        self.outsider = self.make_pilot("Nils Vard", 401, tester=False)
        clear_feature_cache()

    def _universe(self):
        for pk, name in ((6, "Ship"), (7, "Module"), (8, "Charge")):
            EveCategory.objects.create(id=pk, name=name, published=True)
        for pk, category in ((27, 6), (547, 6), (55, 7), (83, 8)):
            EveGroup.objects.create(
                id=pk,
                name=f"Group {pk}",
                eve_category_id=category,
                published=True,
            )
        for pk, name, group, packaged in (
            (TYPHOON, "Typhoon", 27, 50_000),
            (GUARDIAN, "Guardian", 27, 10_000),
            (CHIMERA, "Chimera", 547, 1_300_000),
            (GUN, "Launcher", 55, 20),
            (AMMO, "Torpedo", 83, 0.1),
        ):
            EveType.objects.create(
                id=pk,
                name=name,
                eve_group_id=group,
                volume=packaged * 5,
                packaged_volume=packaged,
                published=True,
            )
        self.doctrine = EveDoctrine.objects.create(name="Typhoons")
        self.fits = {}
        for pk, eft in (
            (TYPHOON, "Launcher, Torpedo\nLauncher, Torpedo\n\nTorpedo x98"),
            (GUARDIAN, "Launcher"),
            (CHIMERA, "Launcher"),
        ):
            name = EveType.objects.get(pk=pk).name
            fitting = EveFitting.objects.create(
                name=f"[FL33T] {name}",
                ship_id=pk,
                eft_format=f"[{name}, [FL33T] {name}]\n{eft}\n",
            )
            EveDoctrineFitting.objects.create(
                doctrine=self.doctrine, fitting=fitting, role="primary"
            )
            self.fits[pk] = fitting

    def _places(self):
        self.places = {
            pk: EveLocation.objects.create(
                location_id=pk,
                location_name=f"{name} - Keepstar",
                short_name=f"{name} K",
                solar_system_id=pk,
                solar_system_name=name,
                freight_active=True,
                **extra,
            )
            for pk, name, extra in (
                (JITA, "Jita", {"price_baseline": True}),
                (AMAMAKE, "Amamake", {"staging_active": True}),
                (HUOLA, "Huola", {}),
            )
        }
        self.route = self.make_route(AMAMAKE)
        for type_id, price in (
            (TYPHOON, 200 * MILLION),
            (GUARDIAN, 100 * MILLION),
            (GUN, MILLION),
            (AMMO, 1000),
        ):
            EveMarketItemLocationPrice.objects.create(
                item_id=type_id,
                location=self.places[JITA],
                sell_price=price,
                buy_price=price // 2,
                split_price=price,
            )

    def make_route(self, destination, **extra):
        return EveFreightRoute.objects.create(
            origin_location=self.places[JITA],
            destination_location=self.places[destination],
            **{
                "isk_per_m3": 400,
                "collateral_modifier": 0.01,
                "min_fee_millions": 20,
                "days_to_complete": 3,
                **extra,
            },
        )

    def make_pilot(self, name, character_id, tester=True):
        user = User.objects.create(username=name)
        character = EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=user
        )
        EvePlayer.objects.update_or_create(
            user=user,
            defaults={"primary_character": character, "nickname": name},
        )
        UserAffiliation.objects.get_or_create(
            user=user, affiliation=self.alliance
        )
        if tester:
            user.groups.add(self.testers)
        return user

    # Calls

    def call(self, method, user, path="", body=None, status=200):
        extra = {"data": body} if body is not None else {}
        with self.captureOnCommitCallbacks(execute=True):
            response = getattr(self.client, method)(
                f"{BASE}{path}",
                content_type="application/json",
                **auth_headers(user),
                **extra,
            )
        self.assertEqual(status, response.status_code, response.content)
        return response.json() if response.content else None

    def order(self, ships=None, price=10**12, destination=AMAMAKE, status=200):
        ships = ships or {TYPHOON: 2, GUARDIAN: 1}
        return self.call(
            "post",
            self.buyer,
            body={
                "destination_id": destination,
                "ships": [
                    {"fitting_id": self.fits[pk].pk, "quantity": count}
                    for pk, count in ships.items()
                ],
                "price": price,
            },
            status=status,
        )

    def move(self, action, user=None, order=None, status=200):
        order = order or ShipOrder.objects.latest("pk")
        return self.call(
            "patch",
            user or self.supplier,
            f"/{order.pk}",
            {"action": action},
            status,
        )

    def taken(self) -> ShipOrder:
        self.order()
        self.move("take")
        return ShipOrder.objects.latest("pk")

    CONTENTS = {TYPHOON: 2, GUARDIAN: 1, GUN: 5, AMMO: 200}

    def contract(self, pk=1, contents=None, wants=None, **fields):
        contract = EveCharacterContract.objects.create(
            contract_id=pk,
            character=EveCharacter.objects.get(character_id=101),
            **{
                "type": "item_exchange",
                "status": "outstanding",
                "issuer_id": 201,
                "issuer_corporation_id": 1,
                "assignee_id": 101,
                "acceptor_id": 0,
                "availability": "personal",
                "for_corporation": False,
                "price": 1,
                "date_issued": timezone.now(),
                "date_expired": timezone.now() + timedelta(days=14),
                "start_location_id": AMAMAKE,
                "items_fetched_at": timezone.now(),
                **fields,
            },
        )
        rows = [(k, v, True) for k, v in (contents or self.CONTENTS).items()]
        rows += [(k, v, False) for k, v in (wants or {}).items()]
        for index, (type_id, quantity, included) in enumerate(rows):
            EveCharacterContractItem.objects.create(
                contract=contract,
                record_id=index,
                type_id=type_id,
                quantity=quantity,
                is_included=included,
            )
        return contract

    def told(self, user, kind="buyer") -> list[str]:
        return list(
            NotificationDelivery.objects.filter(
                user=user,
                notification_type=f"market.ship_orders.{kind}",
                channel="discord",
            )
            .order_by("pk")
            .values_list("payload__title", flat=True)
        )


class AccessTestCase(ShipOrderBase):
    def test_only_added_pilots_can_call_any_endpoint(self):
        self.order()
        pk = ShipOrder.objects.get().pk
        for method, path, body in (
            ("get", "", None),
            ("get", "/mine", None),
            ("get", "/supply", None),
            (
                "post",
                "",
                {
                    "destination_id": AMAMAKE,
                    "ships": [{"fitting_id": 1, "quantity": 1}],
                    "price": 1,
                },
            ),
            ("patch", f"/{pk}", {"action": "take"}),
            ("delete", f"/{pk}", None),
            ("post", f"/{pk}/open", None),
        ):
            with self.subTest(method=method, path=path):
                self.call(method, self.outsider, path, body, status=403)
        self.assertEqual(Status.OPEN, ShipOrder.objects.get().status)

    def test_a_shadow_route_shows_only_to_who_may_see_it(self):
        self.make_route(HUOLA, shadow_contracts=True)
        with patch(
            "freight.helpers.permissions.can_view_shadow_contracts",
            side_effect=lambda user: user == self.buyer,
        ):
            names = [
                row["name"]
                for row in self.call("get", self.buyer)["destinations"]
            ]
            self.assertEqual(["Amamake", "Huola"], names)
            self.assertEqual(
                1, len(self.call("get", self.other)["destinations"])
            )
            self.order(destination=HUOLA)
            self.assertEqual(
                [], self.call("get", self.supplier, "/supply")["open"]
            )
            self.move("take", status=400)
        self.assertEqual([], self.told(self.supplier, "supplier"))


class CatalogTestCase(ShipOrderBase):
    def test_price_is_parts_freight_and_markup(self):
        data = self.call("get", self.buyer)
        fits = {row["ship_id"]: row for row in data["fits"]}
        # A capital doesn't fit in a courier contract.
        self.assertEqual({TYPHOON, GUARDIAN}, set(fits))
        # Hull, 2 launchers, 2 loaded and 98 spare torpedoes.
        parts = 200 * MILLION + 2 * MILLION + 100 * 1000
        m3 = 50_000 + 2 * 20 + 100 * 0.1
        freight = m3 * 400 + parts * 0.01
        self.assertAlmostEqual(
            (parts + freight) * 1.1, fits[TYPHOON]["price"], delta=2
        )
        self.assertEqual(50_000, data["minimum_m3"])
        self.assertEqual(20 * MILLION, data["minimum_fee"])
        self.assertEqual("Amamake", data["destination"]["name"])
        self.assertEqual(
            str(pricing.today() + timedelta(days=6)), data["ready_on"]
        )

    def test_markup_is_a_setting(self):
        before = self.call("get", self.buyer)["fits"][0]["price"]
        ShipOrderSettings.objects.create(markup_pct=20)
        after = self.call("get", self.buyer)["fits"][0]["price"]
        self.assertAlmostEqual(before / 1.1 * 1.2, after, delta=2)

    def test_a_part_without_a_price_or_a_type_stops_the_fit(self):
        EveMarketItemLocationPrice.objects.filter(item_id=AMMO).delete()
        guardian = self.fits[GUARDIAN]
        guardian.eft_format += "Unknown Thing\n"
        guardian.save()
        prices = {row["price"] for row in self.call("get", self.buyer)["fits"]}
        self.assertEqual({None}, prices)
        self.order(status=400)

    def test_counts_contracts_already_up(self):
        for index, status in enumerate(("outstanding", "finished")):
            EveMarketContract.objects.create(
                id=index + 1,
                title="Typhoon",
                price=1,
                status=status,
                issuer_external_id=1,
                location=self.places[AMAMAKE],
                fitting=self.fits[TYPHOON],
            )
        stock = {
            row["ship_id"]: row["on_contract"]
            for row in self.call("get", self.buyer)["fits"]
        }
        self.assertEqual({TYPHOON: 1, GUARDIAN: 0}, stock)

    def test_no_route_from_jita_is_an_empty_page(self):
        self.route.delete()
        data = self.call("get", self.buyer)
        self.assertEqual(
            ([], None, []),
            tuple(
                data[key] for key in ("destinations", "destination", "fits")
            ),
        )

    def test_flat_fee_routes_are_left_out(self):
        self.make_route(HUOLA, route_type="fixed", fixed_fee_millions=50)
        self.assertEqual(1, len(self.call("get", self.buyer)["destinations"]))

    def test_queries_dont_grow_with_fits(self):
        with CaptureQueriesContext(
            connection,
        ) as few:
            self.call("get", self.buyer)
        for index in range(5):
            EveDoctrineFitting.objects.create(
                doctrine=self.doctrine,
                fitting=EveFitting.objects.create(
                    name=f"Extra {index}",
                    ship_id=GUARDIAN,
                    eft_format=f"[Guardian, Extra {index}]\nLauncher\n",
                ),
                role="primary",
            )
        with CaptureQueriesContext(connection) as many:
            self.call("get", self.buyer)
        self.assertLessEqual(len(many), len(few))


class OrderTestCase(ShipOrderBase):
    def test_an_order_keeps_the_price_shown(self):
        shown = {
            row["ship_id"]: row["price"]
            for row in self.call("get", self.buyer)["fits"]
        }
        total = 2 * shown[TYPHOON] + shown[GUARDIAN]
        order = self.order(price=total)["orders"][0]
        self.assertEqual(total, order["price"])
        self.assertEqual(3, order["ship_count"])
        self.assertTrue(order["can_cancel"])
        EveMarketItemLocationPrice.objects.update(sell_price=1)
        again = self.call("get", self.buyer, "/mine")["orders"][0]
        self.assertEqual(total, again["price"])
        row = ShipOrder.objects.get()
        self.assertEqual(
            row.price, row.parts_isk + row.freight_isk + row.supplier_isk
        )
        self.assertGreater(row.supplier_isk, 0)
        self.assertEqual(
            ["New ship order: 3 ships to Amamake"],
            self.told(self.supplier, "supplier"),
        )
        self.assertEqual([], self.told(self.buyer, "supplier"))
        self.assertEqual([], self.told(self.outsider, "supplier"))

    def test_a_dearer_price_is_asked_first(self):
        detail = self.order(price=1000, status=400)["detail"]
        self.assertIn("The price is now", detail)
        self.assertFalse(ShipOrder.objects.exists())

    def test_an_order_under_the_freight_minimum_is_refused(self):
        # 4 x 10,020 m³ is under the 50,000 m³ that cover 20M; 5 are over.
        self.order({GUARDIAN: 4}, status=400)
        self.order({GUARDIAN: 5})

    def test_refused_orders(self):
        self.order({TYPHOON: 51}, status=422)
        self.order({TYPHOON: 30, GUARDIAN: 30}, status=400)
        self.order({CHIMERA: 1}, status=400)
        self.order(destination=HUOLA, status=400)
        self.has_scopes.return_value = False
        self.assertIn("contract access", self.order(status=400)["detail"])
        self.assertFalse(self.call("get", self.buyer)["can_order"])

    def test_a_pilot_has_ten_live_orders_at_most(self):
        for _ in range(10):
            self.order()
        self.order(status=400)

    def test_a_large_order_takes_several_freight_contracts(self):
        self.order({TYPHOON: 10})
        row = self.call("get", self.supplier, "/supply")["open"][0]
        self.assertEqual(2, row["freight_contracts"])
        self.assertEqual(250_250, row["contract_m3"])
        self.assertEqual(501_000 - 500, row["volume_m3"])

    def test_the_minimum_fee_counts_for_every_freight_contract(self):
        # 606M of parts at 600M a contract is two, so twice the volume.
        EveFreightRoute.objects.update(max_collateral=600 * MILLION)
        self.order({GUARDIAN: 6}, status=400)
        self.order({GUARDIAN: 10})

    def test_cancel_until_a_supplier_has_it(self):
        self.order()
        pk = ShipOrder.objects.get().pk
        self.call("delete", self.other, f"/{pk}", status=400)
        self.assertEqual(
            [], self.call("delete", self.buyer, f"/{pk}")["orders"]
        )
        self.assertEqual(Status.CANCELLED, ShipOrder.objects.get().status)
        order = self.taken()
        self.call("delete", self.buyer, f"/{order.pk}", status=400)

    def test_cancel_when_the_supplier_is_days_late(self):
        order = self.taken()
        ShipOrder.objects.filter(pk=order.pk).update(
            ready_on=pricing.today() - timedelta(days=3)
        )
        row = self.call("get", self.buyer, "/mine")["orders"][0]
        self.assertEqual((True, False), (row["late"], row["can_cancel"]))
        ShipOrder.objects.filter(pk=order.pk).update(
            ready_on=pricing.today() - timedelta(days=4)
        )
        self.call("delete", self.buyer, f"/{order.pk}")
        self.assertIn(
            "A ship order was cancelled", self.told(self.supplier, "supplier")
        )

    def test_an_order_nobody_takes_ends(self):
        self.order()
        ShipOrder.objects.update(
            opened_at=timezone.now() - timedelta(days=6, hours=23)
        )
        follow_orders()
        self.assertEqual(Status.OPEN, ShipOrder.objects.get().status)
        ShipOrder.objects.update(
            opened_at=timezone.now() - timedelta(days=7, hours=1)
        )
        follow_orders()
        self.assertEqual(Status.LAPSED, ShipOrder.objects.get().status)
        self.assertEqual(
            ["Nobody took your ship order"], self.told(self.buyer)
        )


class SupplyTestCase(ShipOrderBase):
    def test_taking_an_order_makes_its_fitting_order(self):
        order = self.taken()
        self.assertEqual(self.supplier, order.supplier)
        shopping = order.fitting_order
        self.assertEqual(self.supplier, shopping.owner)
        self.assertTrue(shopping.include_hull)
        self.assertEqual(
            {TYPHOON: 2, GUARDIAN: 1, GUN: 5, AMMO: 200},
            dict(shopping.items.values_list("eve_type_id", "needed_qty")),
        )
        self.assertEqual(
            ["A supplier has your ship order"], self.told(self.buyer)
        )
        supply = self.call("get", self.supplier, "/supply")
        self.assertEqual([], supply["open"])
        self.assertEqual(
            shopping.pk, supply["supplying"][0]["fitting_order_id"]
        )

    def test_a_fit_edited_since_is_bought_as_it_is_now(self):
        self.order()
        fitting = self.fits[TYPHOON]
        fitting.eft_format = "[Typhoon, [FL33T] Typhoon]\nLauncher\n"
        fitting.save()
        order = ShipOrder.objects.get()
        price = order.price
        self.move("take")
        order.refresh_from_db()
        parts = order.lines.get(ship_id=TYPHOON).parts
        self.assertEqual({str(TYPHOON): 1, str(GUN): 1}, parts)
        self.assertEqual(price, order.price)

    def test_one_supplier_and_never_the_buyer(self):
        self.order()
        self.move("take", self.buyer, status=400)
        self.move("take")
        self.move("take", self.other, status=400)
        self.move("bought", self.other, status=400)

    def test_steps(self):
        order = self.taken()
        self.move("bought")
        order.refresh_from_db()
        self.assertEqual(Status.BOUGHT, order.status)
        self.move("sent")
        self.move("bought")  # a late second click changes nothing
        order.refresh_from_db()
        self.assertEqual(Status.SENT, order.status)
        mine = self.call("get", self.buyer, "/mine")["orders"][0]
        self.assertEqual(str(pricing.today()), mine["sent_on"])

    def test_giving_back_opens_it_for_the_others(self):
        order = self.taken()
        shopping = order.fitting_order
        self.move("sent")
        supply = self.move("give_back")
        self.assertEqual([], supply["supplying"])
        order.refresh_from_db()
        self.assertEqual((Status.OPEN, None), (order.status, order.supplier))
        shopping.refresh_from_db()
        self.assertEqual(FittingBuyOrderStatus.ARCHIVED, shopping.status)
        self.assertIn(
            "Your ship order needs a new supplier", self.told(self.buyer)
        )
        self.assertEqual(2, len(self.told(self.other, "supplier")))
        self.assertEqual(1, len(self.told(self.supplier, "supplier")))
        self.move("take", self.other)


class ContractTestCase(ShipOrderBase):
    def follow(self, order) -> ShipOrder:
        with self.captureOnCommitCallbacks(execute=True):
            follow_orders()
        order.refresh_from_db()
        return order

    def test_the_contract_makes_it_ready_then_done(self):
        order = self.taken()
        contract = self.contract(price=order.price)
        self.follow(order)
        self.assertEqual((Status.READY, 1), (order.status, order.contract_id))
        self.assertEqual("", order.missing)
        self.assertAlmostEqual(
            timezone.now() + timedelta(days=7),
            order.accept_by,
            delta=timedelta(minutes=1),
        )
        self.assertIn("Your ships are ready", self.told(self.buyer))
        self.move("give_back", status=400)
        contract.status = "finished"
        contract.save()
        self.follow(order)
        self.assertEqual(Status.DONE, order.status)
        self.assertIn(
            "Your ships were accepted", self.told(self.supplier, "supplier")
        )
        self.assertEqual([], self.call("get", self.buyer, "/mine")["orders"])

    def test_problems_go_to_the_supplier_not_the_buyer(self):
        order = self.taken()
        for pk, problem, fields in (
            (1, "price", {"price": order.price + 1}),
            (2, "wants", {"wants": {AMMO: 3}}),
            (3, "place", {"start_location_id": HUOLA}),
            (4, "ships", {"contents": {TYPHOON: 1}}),
        ):
            with self.subTest(problem):
                contract = self.contract(pk, **fields)
                self.follow(order)
                self.assertEqual(problem, order.problem)
                self.assertEqual(Status.BUYING, order.status)
                contract.delete()
        self.assertEqual(
            ["A supplier has your ship order"], self.told(self.buyer)
        )
        # Gone again once the contract is.
        self.follow(order)
        self.assertEqual("", order.problem)

    def test_missing_parts_are_named(self):
        order = self.taken()
        self.contract(contents={**self.CONTENTS, GUN: 3})
        self.follow(order)
        self.assertEqual(Status.READY, order.status)
        self.assertEqual("2 × Launcher", order.missing)

    def test_other_contracts_are_not_the_order(self):
        order = self.taken()
        self.contract(1, date_issued=timezone.now() - timedelta(days=1))
        self.contract(2, issuer_id=301)
        self.contract(3, assignee_id=301)
        self.contract(4, items_fetched_at=None)
        self.contract(5, status="deleted")
        self.contract(6, contents={AMMO: 5})
        self.follow(order)
        self.assertEqual((Status.BUYING, ""), (order.status, order.problem))

    def test_two_orders_get_a_contract_each(self):
        first, second = self.taken(), self.taken()
        self.contract(1)
        follow_orders()
        self.contract(2)
        follow_orders()
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual({1, 2}, {first.contract_id, second.contract_id})

    def test_the_closest_contract_wins_between_orders_of_the_same_ships(self):
        dear = self.taken()
        ShipOrder.objects.filter(pk=dear.pk).update(price=dear.price * 2)
        cheap = self.taken()
        self.contract(1, price=cheap.price)
        follow_orders()
        dear.refresh_from_db()
        cheap.refresh_from_db()
        self.assertEqual((None, 1), (dear.contract_id, cheap.contract_id))
        self.contract(2, price=dear.price)
        self.assertEqual(2, self.follow(dear).contract_id)

    def test_another_fit_of_the_same_hull_waits_for_its_own_contract(self):
        first, second = self.taken(), self.taken()
        line = second.lines.get(ship_id=TYPHOON)
        line.parts = {TYPHOON: 1}
        line.save()
        self.contract(1, contents={TYPHOON: 2, GUARDIAN: 1, GUN: 1})
        follow_orders()
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(Status.BUYING, first.status)
        self.assertEqual((1, ""), (second.contract_id, second.missing))

    def test_a_sale_somewhere_else_is_not_the_order(self):
        order = self.taken()
        self.contract(1, status="finished", start_location_id=HUOLA)
        self.contract(2, status="finished", wants={AMMO: 1})
        self.assertEqual(Status.BUYING, self.follow(order).status)
        self.contract(3, status="finished", price=order.price + 1)
        self.assertEqual(Status.DONE, self.follow(order).status)

    def test_a_supplier_who_leaves_opens_the_order_again(self):
        order = self.taken()
        self.supplier.delete()
        self.follow(order)
        self.assertEqual(Status.OPEN, order.status)
        self.assertIn(
            "Your ship order needs a new supplier", self.told(self.buyer)
        )
        self.assertEqual(2, len(self.told(self.other, "supplier")))

    def test_a_contract_that_is_up_outlives_its_supplier(self):
        order = self.taken()
        contract = self.contract()
        self.follow(order)
        self.supplier.delete()
        self.assertEqual(Status.READY, self.follow(order).status)
        contract.status = "finished"
        contract.save()
        self.assertEqual(Status.DONE, self.follow(order).status)

    def test_a_buyer_who_leaves_ends_the_order(self):
        order = self.taken()
        self.buyer.delete()
        self.assertEqual(Status.CANCELLED, self.follow(order).status)
        self.assertIn(
            "A ship order was cancelled", self.told(self.supplier, "supplier")
        )

    def test_the_deadline_waits_for_a_fresh_look(self):
        order = self.taken()
        self.contract()
        self.follow(order)
        ShipOrder.objects.update(accept_by=timezone.now())
        self.assertEqual(Status.READY, self.follow(order).status)
        # Never longer than a day.
        ShipOrder.objects.update(
            accept_by=timezone.now() - timedelta(days=1, minutes=1)
        )
        self.assertEqual(Status.RELEASED, self.follow(order).status)

    def test_not_accepted_in_time_releases_the_ships(self):
        order = self.taken()
        contract = self.contract()
        self.follow(order)
        ShipOrder.objects.update(accept_by=timezone.now())
        EveCharacterSyncState.objects.create(
            character=order.character,
            section=CONTRACTS,
            next_due_at=timezone.now(),
            synced_at=timezone.now(),
        )
        self.follow(order)
        self.assertEqual(Status.RELEASED, order.status)
        self.assertIn("Your ship order ended", self.told(self.buyer))
        self.assertIn(
            "The ships are yours again", self.told(self.supplier, "supplier")
        )
        # The contract still stands in EVE and is accepted after all.
        contract.status = "finished"
        contract.save()
        self.follow(order)
        self.assertEqual(Status.DONE, order.status)

    def test_rejecting_releases_and_withdrawing_goes_back(self):
        order = self.taken()
        contract = self.contract()
        self.follow(order)
        contract.status = "deleted"
        contract.save()
        self.follow(order)
        self.assertEqual(
            (Status.SENT, None), (order.status, order.contract_id)
        )
        again = self.contract(2)
        self.follow(order)
        self.assertEqual(2, order.contract_id)
        again.status = "rejected"
        again.save()
        self.follow(order)
        self.assertEqual(Status.RELEASED, order.status)

    def test_both_characters_are_read_often_while_it_runs(self):
        order = self.taken()
        audiences = load_audiences()
        pks = {order.character_id, order.supplier_character_id}
        self.assertEqual(pks, audiences.ship_orders)
        for pk in pks:
            for section in (CONTRACTS, CONTRACT_ITEMS):
                self.assertTrue(audiences.in_scope(section, pk))
                self.assertEqual(
                    SHIP_HAUL_INTERVAL,
                    audiences.interval(SECTIONS_BY_NAME[section], pk),
                )
        ShipOrder.objects.update(status=Status.DONE)
        self.assertEqual(set(), load_audiences().ship_orders)


class OpenInEveTestCase(ShipOrderBase):
    OPEN = "market.endpoints.ship_orders.post_ship_order_open.EsiClient"

    def test_opens_the_contract_of_the_buyers_order(self):
        order = self.taken()
        path = f"/{order.pk}/open"
        self.call("post", self.buyer, path, status=404)
        self.contract()
        follow_orders()
        with patch(self.OPEN) as client:
            opened = client.return_value.open_contract_window
            opened.return_value = EsiResponse(0)
            self.call("post", self.buyer, path, status=204)
            opened.assert_called_once_with(1)
            self.call("post", self.other, path, status=404)
            opened.return_value = EsiResponse(NO_VALID_ACCESS_TOKEN)
            self.call("post", self.buyer, path, status=409)
            opened.return_value = EsiResponse(503)
            self.call("post", self.buyer, path, status=502)

    def test_client_asks_esi_for_the_window(self):
        character = self.buyer.eveplayer.primary_character
        client = EsiClient(character)
        with (
            patch.object(client, "_valid_token") as token,
            patch("eveonline.client.esi_request") as request,
        ):
            token.return_value[0].valid_access_token.return_value = "x"
            token.return_value = (token.return_value[0], 0)
            for status, success in ((204, True), (520, False), (None, False)):
                request.return_value.status = status
                self.assertEqual(
                    success, client.open_contract_window(7).success()
                )
        token.assert_called_with(["esi-ui.open_window.v1"])
        self.assertEqual(
            {"contract_id": 7}, request.call_args.kwargs["params"]
        )
