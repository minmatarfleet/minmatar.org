"""The Fittings tab of an order (#3891): who has ships there, and the lists."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import EveType

from app.test import TestCase as AppTestCase
from app.testing import make_token
from eveonline.models import EveCharacter, EveLocation
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting
from industry.models import (
    IndustryOrder,
    IndustryOrderItem,
    IndustryOrderItemAssignment,
)
from industry.tests.test_order_fits import (
    AMMO_ID,
    DRONE_ID,
    FIT_EFT,
    GUN_ID,
    HULL_ID,
    NAMED_ID,
    OTHER_HULL_ID,
    _make_types,
)
from market.models import FittingBuyOrder
from market.models.fitting_buy_order import FittingBuyOrderStatus
from market.tests.fitting_buy_access import grant_fitting_buy_orders

PRICES = {
    HULL_ID: Decimal(1_000_000),
    OTHER_HULL_ID: Decimal(1_000_000),
    GUN_ID: Decimal(1000),
    NAMED_ID: Decimal(500),
    AMMO_ID: Decimal(1),
    DRONE_ID: Decimal(10),
}
# 2 guns, a plate, 102 rounds and 3 drones. The hull is not counted.
FIT_ISK = 2 * 1000 + 500 + 102 + 30
OTHER_EFT = "[Other Test Hull, B Gun Boat]\nFit Test Gun\n"


class OrderFittingsTests(AppTestCase):
    def setUp(self):
        super().setUp()
        _make_types()
        self.client = Client()
        self.prices = dict(PRICES)
        for target in (
            patch(
                "industry.helpers.order_fittings.jita_prices",
                side_effect=lambda ids: {
                    pk: self.prices[pk] for pk in ids if pk in self.prices
                },
            ),
            patch("market.helpers.fitting_buy_create.ensure_jita_check"),
        ):
            target.start()
            self.addCleanup(target.stop)

        self.owner, self.owner_character = self.pilot("owner", 7001)
        self.builder, self.builder_character = self.pilot("builder", 7002)
        grant_fitting_buy_orders(self.owner, self.builder)

        self.order = IndustryOrder.objects.create(
            needed_by=timezone.now().date() + timedelta(days=7),
            public_short_code="F1T",
            character=self.owner_character,
        )
        self.fitted = IndustryOrderItem.objects.create(
            order=self.order, eve_type_id=HULL_ID, quantity=20, fit_eft=FIT_EFT
        )
        self.bare = IndustryOrderItem.objects.create(
            order=self.order, eve_type_id=OTHER_HULL_ID, quantity=8
        )
        self.site_fit = EveFitting.objects.create(
            name="B Gun Boat",
            ship_id=OTHER_HULL_ID,
            description="",
            eft_format=OTHER_EFT,
        )

    def pilot(self, name, character_id):
        user = User.objects.create_user(username=name)
        character = EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=user
        )
        return user, character

    def claim(self, quantity, character=None, delivered=0):
        return IndustryOrderItemAssignment.objects.create(
            order_item=self.fitted,
            character=character or self.builder_character,
            quantity=quantity,
            delivered_quantity=delivered,
        )

    def call(self, user, path="", payload=None):
        url = f"/api/industry/orders/{self.order.pk}/fittings{path}"
        headers = {"HTTP_AUTHORIZATION": f"Bearer {make_token(user)}"}
        if payload is None:
            return self.client.get(url, **headers)
        return self.client.post(
            url, payload, content_type="application/json", **headers
        )

    def ships(self, user):
        response = self.call(user)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["ships"]

    def available(self, user):
        response = self.call(user, "/access")
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["available"]

    # Who has ships on the tab

    def test_a_builder_gets_the_ships_they_claimed_with_the_orders_fit(self):
        self.claim(12)
        (ship,) = self.ships(self.builder)
        self.assertEqual(ship["item_id"], self.fitted.pk)
        self.assertEqual(ship["quantity"], 12)
        self.assertTrue(ship["fitting_included"])
        self.assertEqual(
            ship["fits"],
            [{"fitting_id": None, "name": "Brawler Prime", "isk": FIT_ISK}],
        )
        self.assertTrue(self.available(self.builder))

    def test_claims_of_all_their_characters_count_and_delivered_dont(self):
        second = EveCharacter.objects.create(
            character_id=7003, character_name="alt", user=self.builder
        )
        self.claim(5, delivered=2)
        self.claim(4, character=second)
        (ship,) = self.ships(self.builder)
        self.assertEqual(ship["quantity"], 7)

    def test_a_builder_who_delivered_everything_has_no_tab(self):
        self.claim(5, delivered=5)
        self.assertEqual(self.ships(self.builder), [])
        self.assertFalse(self.available(self.builder))

    def test_the_owner_gets_the_lines_without_a_fitting(self):
        (ship,) = self.ships(self.owner)
        self.assertEqual(ship["item_id"], self.bare.pk)
        self.assertEqual(ship["quantity"], 8)
        self.assertFalse(ship["fitting_included"])
        self.assertEqual(
            ship["fits"],
            [
                {
                    "fitting_id": self.site_fit.pk,
                    "name": "B Gun Boat",
                    "isk": 1000,
                }
            ],
        )
        self.assertTrue(self.available(self.owner))

    def test_whoever_submitted_the_order_is_its_owner_too(self):
        clerk, _ = self.pilot("clerk", 7004)
        grant_fitting_buy_orders(clerk)
        self.assertFalse(self.available(clerk))
        self.order.created_by = clerk
        self.order.save()
        self.assertTrue(self.available(clerk))

    def test_an_order_with_both_kinds_follows_each_line(self):
        self.claim(3, character=self.owner_character)
        self.assertEqual(
            [
                (ship["item_id"], ship["quantity"])
                for ship in self.ships(self.owner)
            ],
            [(self.fitted.pk, 3), (self.bare.pk, 8)],
        )

    def test_items_that_are_not_ships_stay_off_the_tab(self):
        self.bare.eve_type_id = GUN_ID
        self.bare.save()
        self.assertFalse(self.available(self.owner))

    def test_other_pilots_have_no_tab(self):
        self.assertFalse(self.available(self.builder))

    def test_a_guest_who_claimed_ships_has_no_tab(self):
        guest, character = self.pilot("guest", 7005)
        self.claim(2, character=character)
        self.assertFalse(self.available(guest))
        self.assertEqual(self.call(guest).status_code, 403)
        self.assertEqual(
            self.call(guest, payload={"lines": []}).status_code, 403
        )

    def test_a_fulfilled_order_has_nothing_left_to_fit(self):
        self.order.fulfilled_at = timezone.now()
        self.order.save()
        self.assertFalse(self.available(self.owner))

    def test_an_order_that_does_not_exist_is_a_404(self):
        self.order.pk = 987654
        for path in ("", "/access"):
            self.assertEqual(self.call(self.owner, path).status_code, 404)

    # Fits and prices

    def test_doctrine_fits_come_first(self):
        doctrine_fit = EveFitting.objects.create(
            name="Z Doctrine Boat",
            ship_id=OTHER_HULL_ID,
            description="",
            eft_format=OTHER_EFT.replace("B Gun", "Z Doctrine"),
        )
        doctrine = EveDoctrine.objects.create(name="D", type="armor")
        EveDoctrineFitting.objects.create(
            doctrine=doctrine, fitting=doctrine_fit, role="primary"
        )
        (ship,) = self.ships(self.owner)
        self.assertEqual(
            [fit["name"] for fit in ship["fits"]],
            ["Z Doctrine Boat", "B Gun Boat"],
        )

    def test_a_part_without_a_price_leaves_the_fit_unpriced(self):
        del self.prices[GUN_ID]
        (ship,) = self.ships(self.owner)
        self.assertIsNone(ship["fits"][0]["isk"])

    def test_a_ship_with_no_site_fit_is_listed_without_one(self):
        self.site_fit.delete()
        (ship,) = self.ships(self.owner)
        self.assertEqual(ship["fits"], [])

    def test_more_ships_and_lists_ask_no_more_queries(self):
        self.claim(5, character=self.owner_character)
        FittingBuyOrder.objects.create(
            owner=self.owner, industry_order=self.order
        )
        self.call(self.owner)
        with CaptureQueriesContext(connection) as before:
            self.call(self.owner)
        for index in range(3):
            hull, _ = EveType.objects.get_or_create(
                id=998050 + index,
                defaults={
                    "name": f"Extra Hull {index}",
                    "published": True,
                    "eve_group_id": 998101,
                },
            )
            item = IndustryOrderItem.objects.create(
                order=self.order,
                eve_type=hull,
                quantity=5,
                fit_eft=f"[Extra Hull {index}, Fit]\nFit Test Gun\n",
            )
            IndustryOrderItemAssignment.objects.create(
                order_item=item, character=self.owner_character, quantity=5
            )
            FittingBuyOrder.objects.create(
                owner=self.owner, industry_order=self.order
            )
        with self.assertNumQueries(len(before)):
            body = self.call(self.owner).json()
        self.assertEqual(len(body["ships"]), 5)
        self.assertEqual(len(body["purchase_lists"]), 4)

    # Making a list

    def post(self, user, *lines):
        return self.call(user, payload={"lines": list(lines)})

    def test_a_builders_list_has_the_orders_fit_and_links_to_the_order(self):
        self.claim(12)
        response = self.post(
            self.builder, {"item_id": self.fitted.pk, "quantity": 10}
        )
        self.assertEqual(response.status_code, 201, response.content)
        made = FittingBuyOrder.objects.get(pk=response.json()["id"])
        self.assertEqual(made.owner, self.builder)
        self.assertEqual(made.industry_order, self.order)
        self.assertFalse(made.include_hull)
        line = made.lines.get()
        self.assertEqual(
            (line.fit_name, line.fit_ship_id, line.quantity),
            ("Brawler Prime", HULL_ID, 10),
        )

    def test_the_owners_list_has_the_fit_they_picked(self):
        response = self.post(
            self.owner,
            {
                "item_id": self.bare.pk,
                "quantity": 8,
                "fitting_id": self.site_fit.pk,
            },
        )
        self.assertEqual(response.status_code, 201, response.content)
        made = FittingBuyOrder.objects.get(pk=response.json()["id"])
        self.assertEqual(made.lines.get().fitting, self.site_fit)

    def test_lines_the_pilot_may_not_fit_are_refused(self):
        self.claim(12)
        other = EveFitting.objects.create(
            name="Wrong hull",
            ship_id=HULL_ID,
            description="",
            eft_format=FIT_EFT,
        )
        fitted = {"item_id": self.fitted.pk, "quantity": 1}
        bare = {"item_id": self.bare.pk, "quantity": 1}
        for user, lines in (
            (self.builder, []),
            (self.builder, [{**fitted, "quantity": 13}]),
            (self.builder, [{**fitted, "quantity": 0}]),
            (self.builder, [fitted, fitted]),
            (self.builder, [{**bare, "fitting_id": self.site_fit.pk}]),
            (self.owner, [fitted]),
            (self.owner, [bare]),
            (self.owner, [{**bare, "fitting_id": other.pk}]),
        ):
            with self.subTest(user=user.username, lines=lines):
                self.assertEqual(self.post(user, *lines).status_code, 400)
        self.assertFalse(FittingBuyOrder.objects.exists())

    # Coming back

    def test_a_pilot_sees_their_own_lists_on_this_order(self):
        self.claim(12)
        pk = self.post(
            self.builder, {"item_id": self.fitted.pk, "quantity": 12}
        ).json()["id"]
        FittingBuyOrder.objects.create(owner=self.builder)
        FittingBuyOrder.objects.create(
            owner=self.owner, industry_order=self.order
        )
        (row,) = self.call(self.builder).json()["purchase_lists"]
        self.assertEqual(row["id"], pk)
        self.assertEqual(row["guide_step"], "stock")
        self.assertEqual(
            row["ships"],
            [
                {
                    "eve_type_id": HULL_ID,
                    "eve_type_name": "Fit Test Hull",
                    "quantity": 12,
                }
            ],
        )

    def test_the_tab_stays_while_there_is_a_list(self):
        made = FittingBuyOrder.objects.create(
            owner=self.builder, industry_order=self.order
        )
        self.assertTrue(self.available(self.builder))
        made.status = FittingBuyOrderStatus.ARCHIVED
        made.save()
        self.assertFalse(self.available(self.builder))

    # The tool

    def detail(self, user, pk):
        return self.client.get(
            f"/api/market/fitting-buy-orders/{pk}",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        ).json()

    def test_the_tool_knows_the_order_and_where_it_delivers(self):
        self.order.location = EveLocation.objects.create(
            location_id=60015001,
            location_name="Huola VII - Test Station",
            short_name="Huola",
            solar_system_id=30003067,
            solar_system_name="Huola",
        )
        self.order.save()
        made = FittingBuyOrder.objects.create(
            owner=self.owner, industry_order=self.order
        )
        plain = FittingBuyOrder.objects.create(owner=self.owner)
        self.assertIsNone(self.detail(self.owner, plain.pk)["industry_order"])
        shown = "market.helpers.fitting_buy_serialize.shown_location"
        with patch(shown, side_effect=lambda _user, place: place):
            self.assertEqual(
                self.detail(self.owner, made.pk)["industry_order"],
                {
                    "id": self.order.pk,
                    "location_id": 60015001,
                    "location_name": "Huola",
                },
            )
        with patch(shown, return_value=None):
            self.assertEqual(
                self.detail(self.owner, made.pk)["industry_order"],
                {
                    "id": self.order.pk,
                    "location_id": None,
                    "location_name": "",
                },
            )
