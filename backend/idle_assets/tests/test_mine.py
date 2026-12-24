"""A pilot's own idle ships, items and places."""

from datetime import timedelta

from django.contrib.admin import site
from django.contrib.admin.utils import get_deleted_objects
from django.contrib.auth.models import User
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from eveonline.models import EveCharacter, EveLocation
from groups.models import UserCommunityStatus
from idle_assets.models import PrivateAssets
from idle_assets.tests.base import (
    AEON,
    DAL_STATION,
    DRAKE,
    HEK,
    HEK_STATION,
    IBIS,
    KEEPSTAR,
    LANCER,
    LASER,
    MILLION,
    OGRE,
    OUTSIDE_ALLIANCE,
    REVELATION,
    TYPHOON,
    IdleAssetsBase,
)
from industry.models import CharacterStock
from market.models import FittingBuyOrder, FittingBuyOrderItem


class AccessTests(IdleAssetsBase):
    PATHS = (
        ("get", "/mine", None),
        ("get", "/mine/everything", None),
        ("put", "/privacy", {"private": True}),
    )

    def test_only_who_the_feature_lets_in(self):
        outsider = self.make_pilot("Jorn Vask", 102, listed=False)
        for method, path, data in self.PATHS:
            with self.subTest(path=path):
                refused = self.call(method, path, outsider, data)
                self.assertEqual(403, refused.status_code)
                self.assertEqual("feature_denied", refused.json()["detail"])
                self.assertEqual(
                    401, self.call(method, path, None, data).status_code
                )
        self.assertFalse(PrivateAssets.objects.exists())

    def test_it_starts_with_superusers_only(self):
        self.testers.pilotfeature_set.clear()
        self.assertEqual(
            403, self.call("get", "/mine", self.pilot).status_code
        )
        admin = User.objects.create(username="root", is_superuser=True)
        self.assertFalse(self.read("/mine", admin)["assets_seen"])

    def test_on_leave_ends_it_straight_away(self):
        self.read("/mine", self.pilot)
        UserCommunityStatus.objects.create(user=self.pilot, status="on_leave")
        self.assertEqual(
            403, self.call("get", "/mine", self.pilot).status_code
        )


class IdleShipsTests(IdleAssetsBase):
    def test_a_doctrine_ship_far_away_is_brought_to_staging(self):
        self.doctrine(TYPHOON, self.staging)
        self.own(self.pilot, TYPHOON, HEK_STATION, count=2)
        page = self.read("/mine", self.pilot)
        self.assertEqual([], page["rest"])
        (card,) = page["bring"]
        self.assertEqual(
            ("Typhoon", 2, "Hek", HEK, "Amamake", KEEPSTAR),
            (
                card["type_name"],
                card["count"],
                card["from_system"],
                card["from_system_id"],
                card["to_system"],
                card["to_location_id"],
            ),
        )
        self.assertFalse(card["is_capital"])
        self.assertEqual(100_000, card["m3"])
        self.assertEqual(400 * MILLION, card["worth"])

    def test_a_lancer_is_a_capital(self):
        self.doctrine(LANCER, self.staging)
        self.own(self.pilot, LANCER, HEK_STATION)
        (card,) = self.read("/mine", self.pilot)["bring"]
        self.assertTrue(card["is_capital"])

    def test_a_deployments_doctrine_goes_to_the_deployment(self):
        deployment = EveLocation.objects.create(
            location_id=DAL_STATION,
            location_name="Dal VI - Moon 1 - Brutor Tribe Bureau",
            solar_system_id=30002526,
            solar_system_name="Dal",
            short_name="Dal",
            deployment_active=True,
        )
        self.doctrine(TYPHOON, deployment)
        self.own(self.pilot, TYPHOON, HEK_STATION)
        self.own(self.pilot, REVELATION, HEK_STATION)
        self.own(self.pilot, TYPHOON, DAL_STATION)
        cards = self.read("/mine", self.pilot)["bring"]
        self.assertEqual(
            [("Revelation", "Amamake"), ("Typhoon", "Dal")],
            [(card["type_name"], card["to_system"]) for card in cards],
        )
        self.assertTrue(cards[0]["is_capital"])

    def test_other_ships_are_left_by_place(self):
        self.own(self.pilot, DRAKE, HEK_STATION, count=2)
        self.own(self.pilot, TYPHOON, HEK_STATION)
        self.own(self.pilot, DRAKE, DAL_STATION)
        page = self.read("/mine", self.pilot)
        self.assertEqual([], page["bring"])
        self.assertEqual(
            [("Hek", 3, 300 * MILLION), ("Dal", 1, 50 * MILLION)],
            [
                (row["place"]["system_name"], row["ships"], row["worth"])
                for row in page["rest"]
            ],
        )
        self.assertEqual(
            [("Typhoon", 1), ("Drake", 2)],
            [
                (kind["type_name"], kind["count"])
                for kind in page["rest"][0]["kinds"]
            ],
        )

    def test_a_hull_flown_in_the_last_90_days_is_not_idle(self):
        self.own(self.pilot, DRAKE, HEK_STATION)
        self.own(self.pilot, TYPHOON, HEK_STATION)
        self.flew(self.pilot, DRAKE, days_ago=89)
        self.flew(self.pilot, TYPHOON, days_ago=91)
        (row,) = self.read("/mine", self.pilot)["rest"]
        self.assertEqual(["Typhoon"], [k["type_name"] for k in row["kinds"]])

    def test_any_of_the_pilots_characters_flying_it_counts(self):
        alt = EveCharacter.objects.create(
            character_id=111, character_name="Alt", user=self.pilot
        )
        self.own(self.pilot, DRAKE, HEK_STATION)
        member = self.flew(self.pilot, DRAKE, days_ago=1)
        member.character_id = alt.character_id
        member.save()
        self.assertEqual([], self.read("/mine", self.pilot)["rest"])

    def test_a_ship_changed_into_during_a_fleet_counts(self):
        self.own(self.pilot, DRAKE, HEK_STATION)
        member = self.flew(self.pilot, TYPHOON, days_ago=1)
        member.ship_snapshots.create(
            ship_type_id=DRAKE,
            ship_name="x",
            solar_system_id=HEK,
            solar_system_name="Hek",
        )
        self.assertEqual([], self.read("/mine", self.pilot)["rest"])

    def test_where_we_fly_and_worthless_hulls_are_not_idle(self):
        self.own(self.pilot, DRAKE, KEEPSTAR)
        self.own(self.pilot, IBIS, HEK_STATION)
        page = self.read("/mine", self.pilot)
        self.assertEqual(([], []), (page["bring"], page["rest"]))

    def test_asset_safety_costs_isk_and_is_never_moved(self):
        self.doctrine(TYPHOON, self.staging)
        self.own(self.pilot, TYPHOON, KEEPSTAR, in_asset_safety=True)
        page = self.read("/mine", self.pilot)
        self.assertEqual([], page["bring"])
        (row,) = page["rest"]
        self.assertTrue(row["in_asset_safety"])
        self.assertEqual(30 * MILLION, row["to_free"])

    def test_a_super_is_only_under_everything(self):
        self.own(self.pilot, AEON, HEK_STATION)
        page = self.read("/mine", self.pilot)
        self.assertEqual(([], []), (page["bring"], page["rest"]))
        (row,) = self.read("/mine/everything", self.pilot)["hangars"]
        self.assertEqual("Aeon", row["kinds"][0]["type_name"])

    def test_a_structure_we_cannot_read_has_no_name(self):
        self.doctrine(TYPHOON, self.staging)
        self.own(self.pilot, TYPHOON, 1_099_999_999_999)
        page = self.read("/mine", self.pilot)
        self.assertEqual([], page["bring"])
        self.assertIsNone(page["rest"][0]["place"]["system_name"])

    def test_nobody_elses_ships_show(self):
        other = self.make_pilot("Sten Orlo", 103)
        self.own(other, DRAKE, HEK_STATION)
        self.assertEqual([], self.read("/mine", self.pilot)["rest"])
        self.assertEqual(
            [], self.read("/mine/everything", self.pilot)["hangars"]
        )

    def test_more_ships_take_no_more_queries(self):
        def queries():
            with CaptureQueriesContext(connection) as seen:
                self.read("/mine", self.pilot)
                self.read("/mine/everything", self.pilot)
            return len(seen)

        self.doctrine(DRAKE)
        self.own(self.pilot, DRAKE, HEK_STATION)
        self.own(self.pilot, TYPHOON, HEK_STATION)
        queries()
        few = queries()
        self.own(self.pilot, DRAKE, DAL_STATION, count=20)
        self.own(self.pilot, TYPHOON, DAL_STATION, count=20)
        self.assertLessEqual(queries(), few)

    def test_a_stack_of_packaged_ships_is_counted_whole(self):
        self.own(self.pilot, DRAKE, HEK_STATION, quantity=10)
        (row,) = self.read("/mine/everything", self.pilot)["hangars"]
        self.assertEqual((10, 500 * MILLION), (row["ships"], row["worth"]))
        self.assertEqual(10, row["kinds"][0]["count"])
        self.doctrine(DRAKE)
        (card,) = self.read("/mine", self.pilot)["bring"]
        self.assertEqual((10, 500 * MILLION), (card["count"], card["worth"]))

    def test_everything_lists_every_place_with_its_characters(self):
        self.own(self.pilot, DRAKE, KEEPSTAR)
        self.own(self.pilot, IBIS, HEK_STATION)
        self.flew(self.pilot, DRAKE, days_ago=1)
        rows = self.read("/mine/everything", self.pilot)["hangars"]
        self.assertEqual(
            [("Amamake", "Test Keepstar"), ("Hek", "Boundless Creation")],
            [
                (row["place"]["system_name"], row["place"]["station"])
                for row in rows
            ],
        )
        self.assertEqual(
            [{"character_id": 101, "character_name": "Mira Tash"}],
            rows[0]["characters"],
        )


class NeededItemsTests(IdleAssetsBase):
    def setUp(self):
        super().setUp()
        self.buyer = self.make_pilot("Vyra Kell", 104, listed=False)

    def order(self, owner, status="draft", days_ago=0, **needs):
        order = FittingBuyOrder.objects.create(
            owner=owner,
            status=status,
            stock_paste="",
            created_at=timezone.now() - timedelta(days=days_ago),
        )
        for name, quantity in needs.items():
            FittingBuyOrderItem.objects.create(
                order=order,
                eve_type_id={"laser": LASER, "ogre": OGRE}[name],
                needed_qty=quantity,
                buy_qty=quantity,
            )
        return order

    def stock(self, user, type_id, quantity, location_id=KEEPSTAR):
        CharacterStock.objects.create(
            character=user.evecharacter_set.first(),
            location_id=location_id,
            type_id=type_id,
            quantity=quantity,
        )

    def test_what_the_pilot_has_that_an_order_needs(self):
        self.order(self.buyer, laser=600)
        self.stock(self.pilot, LASER, 40)
        self.stock(self.pilot, OGRE, 40)
        page = self.read("/mine", self.pilot)
        self.assertEqual(
            [
                {
                    "type_id": LASER,
                    "type_name": "Mega Pulse Laser II",
                    "have": 40,
                    "need": 600,
                    "isk": 40 * 3_600_000,
                }
            ],
            page["items"],
        )
        (contract,) = page["item_contracts"]
        self.assertEqual("Vyra Kell", contract["buyer_name"])
        self.assertEqual("Mira Tash", contract["character_name"])
        self.assertEqual("Amamake - Test Keepstar", contract["station"])
        self.assertEqual(40 * 3_600_000, contract["isk"])

    def test_an_order_nobody_works_on_buys_nothing(self):
        self.stock(self.pilot, LASER, 40)
        order = self.order(self.buyer, laser=600)
        rows = FittingBuyOrder.objects.filter(pk=order.pk)
        for change in (
            # The buyer hasn't said yet what they have.
            {"stock_paste": None},
            {"updated_at": timezone.now() - timedelta(days=31)},
        ):
            with self.subTest(change):
                rows.update(stock_paste="", updated_at=timezone.now())
                self.assertEqual(
                    1, len(self.read("/mine", self.pilot)["items"])
                )
                rows.update(**change)
                self.assertEqual([], self.read("/mine", self.pilot)["items"])

    def test_never_more_than_the_orders_need(self):
        other = self.make_pilot("Halla Brenn", 105, listed=False)
        self.order(self.buyer, laser=10, days_ago=2)
        self.order(other, laser=5)
        self.stock(self.pilot, LASER, 40)
        page = self.read("/mine", self.pilot)
        self.assertEqual(15 * 3_600_000, page["items"][0]["isk"])
        self.assertEqual(
            [("Vyra Kell", 10), ("Halla Brenn", 5)],
            [
                (row["buyer_name"], row["items"][0]["count"])
                for row in page["item_contracts"]
            ],
        )

    def test_piles_in_two_places_are_two_contracts(self):
        self.order(self.buyer, laser=30)
        self.stock(self.pilot, LASER, 20)
        self.stock(self.pilot, LASER, 25, HEK_STATION)
        page = self.read("/mine", self.pilot)
        self.assertEqual(45, page["items"][0]["have"])
        self.assertEqual(
            [25, 5],
            [row["items"][0]["count"] for row in page["item_contracts"]],
        )

    def test_finished_own_and_outsiders_orders_buy_nothing(self):
        gone = self.make_pilot(
            "Doran Kett",
            106,
            corporation=self.make_corporation(777, OUTSIDE_ALLIANCE),
        )
        for status in ("pending_fitting", "completed", "archived"):
            self.order(self.buyer, status=status, laser=5)
        self.order(self.pilot, laser=5)
        self.order(gone, laser=5)
        self.stock(self.pilot, LASER, 40)
        page = self.read("/mine", self.pilot)
        self.assertEqual(([], []), (page["items"], page["item_contracts"]))

    def test_a_swapped_module_is_asked_for_instead(self):
        order = self.order(self.buyer, laser=10)
        order.shopping_allocations = {
            str(LASER): [{"type_id": OGRE, "qty": 7}]
        }
        order.save()
        self.stock(self.pilot, LASER, 40)
        self.stock(self.pilot, OGRE, 40)
        page = self.read("/mine", self.pilot)
        self.assertEqual(
            {LASER: 3, OGRE: 7},
            {row["type_id"]: row["need"] for row in page["items"]},
        )


class PrivacyTests(IdleAssetsBase):
    def test_a_superuser_can_delete_a_private_pilot(self):
        PrivateAssets.objects.create(user=self.pilot)
        request = RequestFactory().get("/")
        request.user = User.objects.create(username="Root", is_superuser=True)
        *_, forbidden, _ = get_deleted_objects([self.pilot], request, site)
        self.assertNotIn("private assets", forbidden)

    def test_a_pilot_turns_it_on_and_off(self):
        self.assertFalse(self.read("/mine", self.pilot)["private"])
        for private in (True, True, False, False):
            answer = self.call(
                "put", "/privacy", self.pilot, {"private": private}
            )
            self.assertEqual({"private": private}, answer.json())
            self.assertEqual(
                private, self.read("/mine", self.pilot)["private"]
            )
