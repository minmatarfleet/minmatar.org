"""A pilot's own idle ships, items and places."""

from datetime import timedelta

from django.contrib.admin import site
from django.contrib.admin.utils import get_deleted_objects
from django.contrib.auth.models import User
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from esi.models import Token
from eveuniverse.models import EveDogmaAttribute, EveTypeDogmaAttribute

from eveonline.models import (
    EveCharacter,
    EveCharacterKillmail,
    EveCharacterKillmailAttacker,
    EveCharacterSkill,
    EveLocation,
)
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
        ("get", "/mine/overview", None),
        ("get", f"/mine/ships?by=ship&key={DRAKE}", None),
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
    def reasons(self, user=None):
        """Reason -> how many ships, of those that have any."""
        page = self.read("/mine/overview", user or self.pilot)
        return {
            row["reason"]: row["ships"]
            for row in page["reasons"]
            if row["ships"]
        }

    def test_a_doctrine_ship_far_away_is_brought_to_staging(self):
        self.doctrine(TYPHOON, self.staging)
        self.own(self.pilot, TYPHOON, HEK_STATION, count=2)
        page = self.read("/mine", self.pilot)
        self.assertEqual({"wrong_place": 2}, self.reasons())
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

    def test_a_ship_we_have_no_use_for_is_not_in_the_wrong_place(self):
        self.own(self.pilot, DRAKE, HEK_STATION, count=2)
        self.assertEqual({"never_used": 2}, self.reasons())
        page = self.read("/mine", self.pilot)
        # Nobody buys there either.
        self.assertEqual(([], []), (page["bring"], page["hangars"]))

    def test_a_hull_flown_in_the_last_90_days_is_not_idle(self):
        self.own(self.pilot, DRAKE, HEK_STATION)
        self.own(self.pilot, TYPHOON, HEK_STATION)
        self.flew(self.pilot, DRAKE, days_ago=89)
        self.flew(self.pilot, TYPHOON, days_ago=91)
        self.assertEqual({"not_used_lately": 1}, self.reasons())
        (row,) = self.ships("mine", self.pilot, reason="not_used_lately")
        self.assertEqual("Typhoon", row["type_name"])
        (drake,) = self.ships("mine", self.pilot, key=DRAKE)
        used = (timezone.now() - timedelta(days=89)).date().isoformat()
        self.assertEqual((None, used), (drake["reason"], drake["last_used"]))

    def test_any_of_the_pilots_characters_flying_it_counts(self):
        alt = EveCharacter.objects.create(
            character_id=111, character_name="Alt", user=self.pilot
        )
        self.own(self.pilot, DRAKE, HEK_STATION)
        member = self.flew(self.pilot, DRAKE, days_ago=1)
        member.character_id = alt.character_id
        member.save()
        self.assertEqual({}, self.reasons())

    def test_a_ship_changed_into_during_a_fleet_counts(self):
        self.own(self.pilot, DRAKE, HEK_STATION)
        member = self.flew(self.pilot, TYPHOON, days_ago=1)
        member.ship_snapshots.create(
            ship_type_id=DRAKE,
            ship_name="x",
            solar_system_id=HEK,
            solar_system_name="Hek",
        )
        self.assertEqual({}, self.reasons())

    def killmail(self, killmail_id, victim_id, ship, days_ago, reader=None):
        return EveCharacterKillmail.objects.create(
            id=killmail_id,
            killmail_id=killmail_id,
            killmail_hash="x",
            solar_system_id=HEK,
            ship_type_id=ship,
            killmail_time=timezone.now() - timedelta(days=days_ago),
            victim_character_id=victim_id,
            character=(reader or self.pilot).evecharacter_set.first(),
        )

    def test_a_kill_or_a_loss_counts_as_used(self):
        for type_id in (DRAKE, TYPHOON, REVELATION):
            self.own(self.pilot, type_id, HEK_STATION)
        # A loss in a Drake, a kill in a Typhoon, and a Revelation they shot.
        self.killmail(1, 101, DRAKE, days_ago=5)
        kill = self.killmail(2, 999, REVELATION, days_ago=100)
        EveCharacterKillmailAttacker.objects.create(
            killmail=kill, character_id=101, ship_type_id=TYPHOON
        )
        self.assertEqual(
            {"not_used_lately": 1, "wrong_place": 1}, self.reasons()
        )
        (row,) = self.ships("mine", self.pilot, key=REVELATION)
        self.assertEqual(
            ("wrong_place", None), (row["reason"], row["last_used"])
        )

    def needs_skill(self, type_id, skill_id, level):
        for attribute_id, value in ((182, skill_id), (277, level)):
            EveTypeDogmaAttribute.objects.create(
                eve_type_id=type_id,
                eve_dogma_attribute=EveDogmaAttribute.objects.get_or_create(
                    id=attribute_id, defaults={"name": str(attribute_id)}
                )[0],
                value=value,
            )

    def train(self, character, skill_id, level):
        EveCharacterSkill.objects.create(
            character=character,
            skill_id=skill_id,
            skill_name="x",
            skill_points=0,
            skill_level=level,
        )

    def test_a_hull_no_character_can_fly(self):
        self.doctrine(TYPHOON, self.staging)
        self.own(self.pilot, TYPHOON, HEK_STATION)
        self.needs_skill(TYPHOON, 3336, 3)
        main = self.pilot.evecharacter_set.first()
        alt = EveCharacter.objects.create(
            character_id=111, character_name="Alt", user=self.pilot
        )
        self.train(main, 3336, 2)
        # The alt's skills aren't read: it may be able to.
        self.assertEqual({"wrong_place": 1}, self.reasons())
        self.train(alt, 1, 5)
        self.assertEqual({"cannot_fly": 1}, self.reasons())
        alt.evecharacterskill_set.update(skill_id=3336, skill_level=3)
        self.assertEqual({"wrong_place": 1}, self.reasons())

    def test_at_staging_it_is_not_in_the_wrong_place(self):
        self.doctrine(DRAKE, self.staging)
        self.own(self.pilot, DRAKE, KEEPSTAR)
        self.own(self.pilot, IBIS, HEK_STATION)
        self.assertEqual({"never_used": 1}, self.reasons())

    def test_what_is_in_asset_safety_is_idle_and_never_moved(self):
        self.doctrine(TYPHOON, self.staging)
        self.own(self.pilot, TYPHOON, KEEPSTAR, in_asset_safety=True)
        self.flew(self.pilot, TYPHOON, days_ago=1)
        self.assertEqual({"in_safety": 1}, self.reasons())
        self.assertEqual([], self.read("/mine", self.pilot)["bring"])
        (row,) = self.ships("mine", self.pilot)
        self.assertTrue(row["in_asset_safety"])

    def test_a_super_in_asset_safety_is_idle(self):
        self.own(self.pilot, AEON, DAL_STATION, in_asset_safety=True)
        self.assertEqual({"in_safety": 1}, self.reasons())

    def test_a_character_known_by_its_token_only_is_the_pilots(self):
        character = self.pilot.evecharacter_set.first()
        token = Token.objects.create(
            user=self.pilot,
            character_id=character.character_id,
            character_name=character.character_name,
            character_owner_hash="x",
            access_token="x",
        )
        self.own(self.pilot, DRAKE, HEK_STATION)
        self.flew(self.pilot, DRAKE, days_ago=100)
        EveCharacter.objects.filter(pk=character.pk).update(
            user=None, token=token
        )
        self.assertEqual({"not_used_lately": 1}, self.reasons())

    def test_a_super_is_listed_and_never_idle(self):
        self.own(self.pilot, AEON, HEK_STATION)
        self.assertEqual({}, self.reasons())
        (row,) = self.ships("mine", self.pilot, key=AEON)
        self.assertEqual("Aeon", row["type_name"])

    def test_a_structure_we_cannot_read_has_no_name(self):
        self.doctrine(TYPHOON, self.staging)
        self.own(self.pilot, TYPHOON, 1_099_999_999_999)
        self.assertEqual({"never_used": 1}, self.reasons())
        (row,) = self.ships("mine", self.pilot)
        self.assertIsNone(row["place"]["system_name"])

    def test_nobody_elses_ships_show(self):
        other = self.make_pilot("Sten Orlo", 103)
        self.own(other, DRAKE, HEK_STATION)
        self.assertEqual({}, self.reasons())
        self.assertEqual(0, self.read("/mine/overview", self.pilot)["ships"])
        for by, key in (("ship", DRAKE), ("pilot", other.id)):
            path = f"/mine/ships?by={by}&key={key}"
            self.assertEqual(
                404, self.call("get", path, self.pilot).status_code
            )

    def test_more_ships_take_no_more_queries(self):
        def queries():
            with CaptureQueriesContext(connection) as seen:
                self.read("/mine", self.pilot)
                self.read("/mine/overview", self.pilot)
                self.ships("mine", self.pilot, key=DRAKE)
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
        page = self.read("/mine/overview", self.pilot)
        self.assertEqual((10, 500 * MILLION), (page["ships"], page["worth"]))
        self.doctrine(DRAKE)
        page = self.read("/mine", self.pilot)
        (card,) = page["bring"]
        self.assertEqual((10, 500 * MILLION), (card["count"], card["worth"]))

    def test_every_ship_by_character_place_or_ship(self):
        alt = EveCharacter.objects.create(
            character_id=111, character_name="Alt", user=self.pilot
        )
        self.own(self.pilot, DRAKE, KEEPSTAR)
        self.own(self.pilot, IBIS, HEK_STATION)
        (ship,) = self.own(self.pilot, TYPHOON, HEK_STATION)
        ship.character = alt
        ship.save()

        def found(by, **extra):
            query = "".join(f"&{key}={value}" for key, value in extra.items())
            page = self.read(f"/mine/overview?by={by}{query}", self.pilot)
            return [
                (row["name"], row["detail"], row["main_name"], row["ships"])
                for row in page["groups"]
            ]

        self.assertEqual(
            [("Alt", "", "Mira Tash", 1), ("Mira Tash", "", None, 2)],
            found("character"),
        )
        self.assertEqual(
            [
                ("Hek", "Boundless Creation", None, 2),
                ("Amamake", "Test Keepstar", None, 1),
            ],
            found("place"),
        )
        self.assertEqual(
            [("Typhoon", "Typhoon", None, 1)], found("ship", find="hek alt")
        )
        self.assertEqual([], found("ship", reason="wrong_place"))
        (row,) = self.ships("mine", self.pilot, by="character", key=111)
        self.assertEqual(
            ("Typhoon", "Alt", "Mira Tash", "Hek"),
            (
                row["type_name"],
                row["character_name"],
                row["pilot_name"],
                row["place"]["system_name"],
            ),
        )

    def test_a_character_we_cannot_read_is_named(self):
        EveCharacter.objects.create(
            character_id=111, character_name="Alt", user=self.pilot
        )
        page = self.read("/mine/overview", self.pilot)
        self.assertEqual(
            [("Alt", False, False), ("Mira Tash", True, False)],
            [
                (row["character_name"], row["is_read"], row["has_ships"])
                for row in page["others"]
            ],
        )
        self.assertEqual(2, page["characters"])
        self.assertIsNotNone(page["read_at"])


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
