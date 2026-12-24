"""Freight Exports: station totals, offers and the contracts in game."""

from datetime import timedelta
from unittest.mock import patch

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from eveonline.character_sync import CONTRACT_ITEMS, load_audiences
from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCharacterContract,
    EveCharacterContractItem,
    EveCharacterSyncState,
    EveLocation,
    EvePlayer,
)
from groups.helpers.feature_access import (
    can_use_feature,
    clear_feature_cache,
)
from groups.models import UserCommunityStatus
from idle_assets.helpers import exports
from idle_assets.models import (
    AssetsRecord,
    ExportContract,
    ExportInvite,
    ExportOffer,
    PrivateAssets,
)
from idle_assets.tests.base import (
    AEON,
    DAL_STATION,
    DRAKE,
    FREIGHTER,
    HEK,
    HEK_STATION,
    KEEPSTAR,
    LASER,
    MILLION,
    OUTSIDE_ALLIANCE,
    REVELATION,
    TYPHOON,
    IdleAssetsBase,
)
from notifications.channels import (
    _discord_components,  # pylint: disable=protected-access
)
from notifications.models import NotificationDelivery


class ExportsBase(IdleAssetsBase):
    def setUp(self):
        super().setUp()
        self.hauler = self.make_pilot("Vyra Kell", 900)
        # A pilot feature with no group: the test's own gate stands in.
        self.haulers = {self.hauler.id}
        real = exports.can_use_feature
        patcher = patch.object(
            exports,
            "can_use_feature",
            side_effect=lambda user, code: (
                user.is_superuser or user.id in self.haulers
                if code == exports.EXPORT_FEATURE
                else real(user, code)
            ),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.pilots = [self.pilot] + [
            self.make_pilot(f"Pilot {number}", 200 + number)
            for number in range(1, 7)
        ]
        for pilot in self.pilots:
            self.own(pilot, DRAKE, HEK_STATION, 2)

    def call(self, method, path, user, data=None):
        self.refresh()
        return super().call(method, path, user, data)

    def offer(self, user=None, location_id=HEK_STATION, **extra):
        return self.call(
            "post",
            "/exports",
            user or self.hauler,
            {
                "location_id": location_id,
                "percent": 80,
                "budget": 1000 * MILLION,
                **extra,
            },
        )

    def made(self, **extra) -> int:
        response = self.offer(**extra)
        self.assertEqual(200, response.status_code, response.content)
        return response.json()["offer_id"]

    def accept(self, offer_id, user=None, type_ids=(DRAKE,)):
        return self.call(
            "post",
            f"/offers/{offer_id}/accept",
            user or self.pilot,
            {"type_ids": list(type_ids)},
        )

    def in_game(self, row: ExportContract, **extra):
        items = extra.pop("items", None) or [
            (ship.type_id, ship.count, True) for ship in row.ships.all()
        ]
        self.next_id += 1
        contract = EveCharacterContract.objects.create(
            **{
                "contract_id": self.next_id,
                "type": "item_exchange",
                "status": "outstanding",
                "issuer_id": row.character.character_id,
                "assignee_id": row.invite.offer.buyer.character_id,
                "start_location_id": row.invite.offer.location_id,
                "price": row.price,
                "date_issued": timezone.now(),
                "date_expired": timezone.now() + timedelta(days=14),
                "items_fetched_at": timezone.now(),
                "character": row.invite.offer.buyer,
                **extra,
            }
        )
        for number, (type_id, count, included) in enumerate(items):
            EveCharacterContractItem.objects.create(
                contract=contract,
                record_id=number,
                type_id=type_id,
                quantity=count,
                is_included=included,
            )
        return contract

    def hek(self, user=None) -> dict | None:
        """The pilot's idle hangar in Hek."""
        return next(
            (
                row
                for row in self.read(
                    "/mine?reason=never_used", user or self.pilot
                )["rest"]
                if row["place"]["location_id"] == HEK_STATION
            ),
            None,
        )


class WhoMayBuyTests(ExportsBase):
    def refused(self, user, status=404, offer_id=0):
        for method, path, data in (
            ("get", "/exports", None),
            (
                "post",
                "/exports",
                {
                    "location_id": HEK_STATION,
                    "percent": 80,
                    "budget": 1000 * MILLION,
                },
            ),
            ("get", f"/exports/{offer_id}", None),
            ("post", f"/exports/{offer_id}/stop", None),
        ):
            with self.subTest(path=path, method=method):
                self.assertEqual(
                    status, self.call(method, path, user, data).status_code
                )

    def test_a_pilot_or_a_director_sees_no_totals(self):
        offer_id = self.made()
        self.corporation.directors.add(self.pilot.evecharacter_set.first())
        self.refused(self.pilot, offer_id=offer_id)
        self.assertFalse(self.read("/access", self.pilot)["exports"])
        self.assertTrue(self.read("/access", self.hauler)["exports"])

    def test_the_hidden_feature_comes_first(self):
        offer_id = self.made()
        self.hauler.groups.clear()
        self.refused(self.hauler, 403, offer_id)
        self.pilot.groups.clear()
        self.assertEqual(403, self.accept(offer_id).status_code)

    def test_nobody_has_the_haulers_feature_at_first(self):
        self.assertFalse(can_use_feature(self.hauler, exports.EXPORT_FEATURE))

    def test_going_on_leave_ends_it(self):
        self.made()
        UserCommunityStatus.objects.create(
            user=self.hauler, status=UserCommunityStatus.STATUS_ON_LEAVE
        )
        clear_feature_cache()
        self.assertNotEqual(
            200, self.call("get", "/exports", self.hauler).status_code
        )
        self.assertIsNone(self.hek()["offer"])

    def test_leaving_or_losing_the_role_ends_it_and_the_offer(self):
        offer_id = self.made()
        # The page opens with it, and with nothing else at that station.
        self.assertIsNotNone(self.hek()["offer"])
        self.assertEqual(1, len(self.read("/mine", self.pilot)["rest"]))
        self.haulers.clear()
        self.refused(self.hauler, offer_id=offer_id)
        self.assertIsNone(self.hek()["offer"])
        self.assertEqual([], self.read("/mine", self.pilot)["rest"])
        self.assertEqual(404, self.accept(offer_id).status_code)
        self.haulers.add(self.hauler.id)
        EveCharacter.objects.filter(user=self.hauler).update(
            alliance_id=OUTSIDE_ALLIANCE
        )
        self.refused(self.hauler, offer_id=offer_id)

    def test_another_haulers_offer_is_not_found(self):
        offer_id = self.made()
        other = self.make_pilot("Other hauler", 901)
        self.haulers.add(other.id)
        for method, path in (("get", ""), ("post", "/stop")):
            self.assertEqual(
                404,
                self.call(
                    method, f"/exports/{offer_id}{path}", other
                ).status_code,
            )
        self.assertIsNone(ExportOffer.objects.get().stopped_at)


class TotalsTests(ExportsBase):
    def stations(self):
        return self.read("/exports", self.hauler)["stations"]

    def test_a_total_is_rounded_and_names_nobody(self):
        response = self.call("get", "/exports", self.hauler)
        [row] = response.json()["stations"]
        # 7 pilots with 14 Drakes: 700M and 700,000 m3.
        self.assertEqual(
            {
                "location_id": HEK_STATION,
                "system_name": "Hek",
                "security": 0.5,
                "station": "Boundless Creation",
                "pilots": 5,
                "m3": 700_000,
                "worth": 700 * MILLION,
            },
            row,
        )
        self.own(self.pilot, TYPHOON, HEK_STATION)
        self.own(self.pilot, DRAKE, HEK_STATION)
        self.assertEqual(950 * MILLION, self.stations()[0]["worth"])
        self.own(self.pilot, TYPHOON, HEK_STATION)
        self.assertEqual(1100 * MILLION, self.stations()[0]["worth"])
        self.assertNotIn(b"Mira", response.content)

    def test_four_pilots_are_too_few(self):
        for pilot in self.pilots[:2]:
            EveCharacterAsset.objects.filter(character__user=pilot).delete()
        self.assertEqual(1, len(self.stations()))
        PrivateAssets.objects.create(user=self.pilots[2])
        self.assertEqual([], self.stations())
        self.assertEqual(404, self.offer().status_code)

    def test_the_haulers_own_ships_do_not_make_up_the_five(self):
        for pilot in self.pilots[:3]:
            EveCharacterAsset.objects.filter(character__user=pilot).delete()
        self.own(self.hauler, DRAKE, HEK_STATION)
        self.assertEqual([], self.stations())

    def test_what_is_never_in_a_total(self):
        before = self.stations()
        self.doctrine(TYPHOON)
        for pilot in self.pilots:
            for type_id in (AEON, REVELATION, FREIGHTER, TYPHOON):
                self.own(pilot, type_id, HEK_STATION)
            self.own(pilot, DRAKE, KEEPSTAR)
            self.own(pilot, DRAKE, DAL_STATION, in_asset_safety=True)
        self.assertEqual(before, self.stations())
        for pilot in self.pilots[:3]:
            self.flew(pilot, DRAKE, 10)
        self.assertEqual([], self.stations())

    def test_nothing_where_we_fly_from(self):
        """Also at a deployment the hauler may not know about, whichever
        station of the system it is."""
        EveLocation.objects.create(
            location_id=1_099_000_000_001,
            location_name="Hek - Hidden",
            solar_system_id=HEK,
            solar_system_name="Hek",
            short_name="Hek",
            deployment_active=True,
        )
        self.assertEqual([], self.stations())
        self.assertEqual(404, self.offer().status_code)

    def test_more_pilots_take_no_more_queries(self):
        self.stations()
        with CaptureQueriesContext(connection) as few:
            self.stations()
        for number in range(5):
            pilot = self.make_pilot(f"More {number}", 300 + number)
            self.own(pilot, TYPHOON, DAL_STATION)
            self.own(pilot, DRAKE, HEK_STATION)
        with self.assertNumQueries(len(few)):
            self.assertEqual(2, len(self.stations()))


class OfferTests(ExportsBase):
    def test_every_pilot_there_gets_a_message_without_the_place(self):
        self.made()
        self.assertEqual(7, ExportInvite.objects.count())
        self.assertFalse(
            ExportInvite.objects.filter(pilot=self.hauler).exists()
        )
        delivery = NotificationDelivery.objects.get(user=self.pilot)
        self.assertEqual("80M for 2 ships", delivery.payload["title"])
        self.assertIn(
            "Vyra Kell buys at 80% of Jita, until", delivery.payload["body"]
        )
        self.assertNotIn("Hek", str(delivery.payload))
        self.assertIn(
            "See the offer", str(_discord_components(delivery.payload, 1))
        )
        self.assertEqual(
            ["asked"],
            list(AssetsRecord.objects.values_list("action", flat=True)),
        )
        self.assertNotIn("Hek", AssetsRecord.objects.get().what)

    def test_who_cannot_open_the_page_gets_no_message(self):
        self.pilot.groups.clear()
        self.made()
        self.assertEqual(6, NotificationDelivery.objects.count())
        self.assertFalse(
            ExportInvite.objects.filter(pilot=self.pilot).exists()
        )

    def test_the_message_promises_no_more_than_the_budget(self):
        self.own(self.pilot, TYPHOON, HEK_STATION)
        self.made(budget=100 * MILLION)
        delivery = NotificationDelivery.objects.get(user=self.pilot)
        self.assertEqual("Up to 100M for 3 ships", delivery.payload["title"])

    def test_an_offer_that_pays_for_nothing_reaches_nobody(self):
        response = self.offer(budget=50 * MILLION)
        self.assertEqual(400, response.status_code)
        self.assertEqual(0, NotificationDelivery.objects.count())

    def test_a_pilot_gets_two_offers_a_week(self):
        for number in range(3):
            other = self.make_pilot(f"Hauler {number}", 910 + number)
            self.haulers.add(other.id)
            response = self.offer(other)
        self.assertEqual(400, response.status_code)
        self.assertIn("this week", response.json()["detail"])
        self.assertEqual(
            2, ExportInvite.objects.filter(pilot=self.pilot).count()
        )

    def test_a_hauler_has_limits(self):
        self.made()
        self.assertIn("already", self.offer().json()["detail"])
        with patch.object(exports, "OPEN_OFFERS", 0):
            for pilot in self.pilots:
                self.own(pilot, DRAKE, DAL_STATION)
            self.assertIn(
                "Stop one",
                self.offer(location_id=DAL_STATION).json()["detail"],
            )
        with patch.object(exports, "OFFERS_A_DAY", 1):
            self.assertIn(
                "tomorrow",
                self.offer(location_id=DAL_STATION).json()["detail"],
            )

    def test_a_price_or_a_budget_out_of_range_is_refused(self):
        for extra in (
            {"percent": 1},
            {"percent": 101},
            {"budget": 0},
        ):
            self.assertEqual(422, self.offer(**extra).status_code)

    def test_a_hauler_without_a_main_is_told(self):
        self.hauler.is_superuser = True
        self.hauler.save()
        EvePlayer.objects.filter(user=self.hauler).delete()
        EveCharacter.objects.filter(user=self.hauler).update(user=None)
        self.assertIn("main", self.offer().json()["detail"])


class AcceptTests(ExportsBase):
    def test_the_pilot_sees_the_offer_and_sells_what_they_tick(self):
        self.own(self.pilot, TYPHOON, HEK_STATION)
        offer_id = self.made()
        offer = self.hek()["offer"]
        self.assertEqual(240 * MILLION, offer["isk"])
        self.assertEqual("Vyra Kell", offer["buyer_name"])
        self.assertEqual(
            [("Typhoon", 1, 160 * MILLION), ("Drake", 2, 80 * MILLION)],
            [
                (row["type_name"], row["count"], row["isk"])
                for row in offer["ships"]
            ],
        )
        before = self.read(f"/exports/{offer_id}", self.hauler)
        self.assertEqual([], before["sellers"])
        self.assertEqual(5, before["asked"])
        self.assertEqual(200, self.accept(offer_id).status_code)
        hangar = self.hek()
        self.assertIsNone(hangar["offer"])
        [sale] = hangar["sale"]
        self.assertEqual(80 * MILLION, sale["isk"])
        self.assertEqual(
            "Hek VIII - Moon 12 - Boundless Creation", sale["station"]
        )
        self.assertFalse(sale["ready"])
        # The hauler learns of the Drakes, and not of the Typhoon.
        after = self.read(f"/exports/{offer_id}", self.hauler)
        [seller] = after["sellers"]
        self.assertEqual("Mira Tash", seller["pilot_name"])
        self.assertEqual(2, seller["ships"])
        self.assertEqual("said_yes", seller["state"])
        self.assertEqual(80 * MILLION, after["pays"])
        self.assertEqual(100_000, after["m3"])
        self.assertEqual(16_630_000, after["makes"])
        self.assertNotIn("Typhoon", str(after))
        [listed] = self.read("/exports", self.hauler)["offers"]
        self.assertEqual(1, listed["selling"])

    def test_yes_works_once(self):
        offer_id = self.made()
        self.assertEqual(200, self.accept(offer_id).status_code)
        self.assertEqual(404, self.accept(offer_id).status_code)
        self.assertEqual(1, ExportContract.objects.count())

    def test_ships_are_not_sold_twice(self):
        first = self.made()
        other = self.make_pilot("Second hauler", 902)
        self.haulers.add(other.id)
        second = self.made(user=other, percent=90)
        # The better one shows.
        self.assertEqual(second, self.hek()["offer"]["offer_id"])
        self.assertEqual(200, self.accept(first).status_code)
        self.assertIsNone(self.hek()["offer"])
        self.assertEqual(404, self.accept(second).status_code)

    def test_what_is_not_theirs_or_not_on_offer_is_not_found(self):
        offer_id = self.made()
        stranger = self.make_pilot("Stranger", 903)
        self.own(stranger, DRAKE, HEK_STATION)
        for user, type_ids, offer in (
            (stranger, [DRAKE], offer_id),
            (self.pilot, [TYPHOON], offer_id),
            (self.pilot, [DRAKE, TYPHOON], offer_id),
            (self.pilot, [DRAKE], offer_id + 99),
        ):
            self.assertEqual(
                404, self.accept(offer, user, type_ids).status_code
            )
        EveCharacterAsset.objects.filter(character__user=self.pilot).delete()
        self.assertEqual(404, self.accept(offer_id).status_code)
        self.assertEqual(0, ExportContract.objects.count())

    def test_a_stopped_or_ended_offer_is_gone(self):
        offer_id = self.made()
        self.assertEqual(200, self.accept(offer_id).status_code)
        self.assertEqual(
            204,
            self.call(
                "post", f"/exports/{offer_id}/stop", self.hauler
            ).status_code,
        )
        other = self.pilots[1]
        self.assertIsNone(self.hek(other)["offer"])
        self.assertEqual(404, self.accept(offer_id, other).status_code)
        # Who said yes can still make their contract.
        self.assertEqual(1, len(self.hek()["sale"]))
        ExportOffer.objects.update(
            stopped_at=None, until=timezone.now() - timedelta(minutes=1)
        )
        self.assertEqual(404, self.accept(offer_id, other).status_code)

    def test_the_budget_holds(self):
        offer_id = self.made(budget=100 * MILLION)
        self.assertEqual(200, self.accept(offer_id).status_code)
        refused = self.accept(offer_id, self.pilots[1])
        self.assertEqual(400, refused.status_code)
        self.assertIn("20,000,000 ISK left", refused.json()["detail"])
        ExportOffer.objects.update(budget=80 * MILLION)
        refused = self.accept(offer_id, self.pilots[1])
        self.assertIn("spent", refused.json()["detail"])

    def test_a_spent_offer_makes_way_for_the_next_best(self):
        other = self.make_pilot("Second hauler", 902)
        self.haulers.add(other.id)
        better = self.made(percent=90, budget=100 * MILLION)
        second = self.made(user=other, percent=80)
        self.assertEqual(better, self.hek()["offer"]["offer_id"])
        self.accept(better, self.pilots[1])
        self.assertEqual(second, self.hek()["offer"]["offer_id"])
        self.assertEqual(200, self.accept(second).status_code)

    def test_who_left_holds_no_isk_and_cannot_say_yes(self):
        offer_id = self.made(budget=100 * MILLION)
        self.accept(offer_id, self.pilots[1])
        self.assertEqual(400, self.accept(offer_id).status_code)
        EveCharacter.objects.filter(user=self.pilots[1]).update(
            alliance_id=OUTSIDE_ALLIANCE
        )
        self.assertEqual(200, self.accept(offer_id).status_code)
        main = EveCharacter.objects.create(
            character_id=779,
            character_name="Other Main",
            corporation_id=1,
            alliance_id=OUTSIDE_ALLIANCE,
            user=self.pilots[2],
        )
        EvePlayer.objects.filter(user=self.pilots[2]).update(
            primary_character=main
        )
        ExportOffer.objects.update(budget=1000 * MILLION)
        refused = self.accept(offer_id, self.pilots[2])
        self.assertEqual(404, refused.status_code)

    def test_one_contract_for_each_character(self):
        alt = EveCharacter.objects.create(
            character_id=777,
            character_name="Mira Alt",
            corporation_id=501,
            alliance_id=self.pilot.evecharacter_set.first().alliance_id,
            user=self.pilot,
        )
        EveCharacterAsset.objects.filter(
            pk=EveCharacterAsset.objects.filter(character__user=self.pilot)
            .first()
            .pk
        ).update(character=alt)
        offer_id = self.made()
        self.accept(offer_id)
        self.assertEqual(
            [40 * MILLION] * 2, [row["isk"] for row in self.hek()["sale"]]
        )
        self.in_game(ExportContract.objects.get(character=alt))
        [seller] = self.read(f"/exports/{offer_id}", self.hauler)["sellers"]
        self.assertEqual((2, "said_yes"), (seller["ships"], seller["state"]))

    def test_a_pilot_whose_main_left_is_no_longer_listed(self):
        offer_id = self.made()
        self.accept(offer_id)
        main = EveCharacter.objects.create(
            character_id=778,
            character_name="Mira Main",
            corporation_id=1,
            alliance_id=OUTSIDE_ALLIANCE,
            user=self.pilot,
        )
        EvePlayer.objects.filter(user=self.pilot).update(
            primary_character=main
        )
        self.assertEqual(
            [], self.read(f"/exports/{offer_id}", self.hauler)["sellers"]
        )

    def test_more_offers_take_no_more_queries(self):
        for pilot in self.pilots:
            self.own(pilot, DRAKE, DAL_STATION)
        self.accept(self.made())
        self.read("/exports", self.hauler)
        with CaptureQueriesContext(connection) as few:
            self.read("/exports", self.hauler)
        # Counted now: the next request empties the log.
        expected = len(few)
        self.accept(self.made(location_id=DAL_STATION), self.pilots[1])
        with self.assertNumQueries(expected):
            self.read("/exports", self.hauler)

    def test_a_pilot_who_left_is_no_longer_listed(self):
        offer_id = self.made()
        self.accept(offer_id)
        EveCharacter.objects.filter(user=self.pilot).update(
            alliance_id=OUTSIDE_ALLIANCE
        )
        self.assertEqual(
            [], self.read(f"/exports/{offer_id}", self.hauler)["sellers"]
        )


class ContractTests(ExportsBase):
    def setUp(self):
        super().setUp()
        self.offer_id = self.made()
        self.accept(self.offer_id)
        self.row = ExportContract.objects.get()

    def state(self):
        return self.read(f"/exports/{self.offer_id}", self.hauler)["sellers"][
            0
        ]["state"]

    def test_the_right_contract_is_ready_then_bought(self):
        contract = self.in_game(
            self.row,
            items=[(DRAKE, 1, True), (DRAKE, 1, True), (LASER, 6, True)],
        )
        self.assertEqual("ready", self.state())
        self.assertTrue(self.hek()["sale"][0]["ready"])
        contract.status = "finished"
        contract.date_completed = timezone.now()
        contract.save()
        self.assertEqual("bought", self.state())
        self.assertEqual([], self.hek()["sale"])

    def test_bought_ships_are_not_offered_again_before_assets_are_read(self):
        self.in_game(
            self.row, status="finished", date_completed=timezone.now()
        )
        other = self.make_pilot("Second hauler", 902)
        self.haulers.add(other.id)
        second = self.made(user=other)
        self.assertIsNone(self.hek()["offer"])
        self.assertEqual(404, self.accept(second).status_code)
        EveCharacterSyncState.objects.filter(
            character__user=self.pilot, section="assets"
        ).update(synced_at=timezone.now() + timedelta(hours=2))
        self.assertEqual(second, self.hek()["offer"]["offer_id"])

    def test_a_hauler_who_lost_the_role_is_not_waited_for(self):
        self.haulers.clear()
        self.assertEqual([], self.hek()["sale"])
        # A contract they already sent is still theirs to see.
        self.in_game(self.row)
        self.assertEqual(1, len(self.hek()["sale"]))

    def test_the_contract_shows_after_the_ships_left_the_hangar(self):
        self.in_game(self.row)
        EveCharacterAsset.objects.filter(character__user=self.pilot).delete()
        mine = self.read("/mine", self.pilot)
        self.assertEqual([], mine["rest"])
        [sale] = mine["sales"]
        self.assertTrue(sale["ready"])
        self.assertIn("Boundless Creation", sale["station"])

    def test_a_lapsed_yes_does_not_take_the_next_ones_contract(self):
        ExportInvite.objects.filter(accepted_at__isnull=False).update(
            accepted_at=timezone.now() - timedelta(days=15)
        )
        ExportOffer.objects.update(stopped_at=timezone.now())
        self.offer_id = self.made()
        self.accept(self.offer_id)
        self.in_game(ExportContract.objects.latest("pk"))
        self.assertEqual("ready", self.state())

    def test_a_wrong_contract_is_not_ready(self):
        for wrong in (
            {"issuer_id": 1},
            {"assignee_id": 1},
            {"start_location_id": DAL_STATION},
            {"price": self.row.price + 1},
            {"items": [(DRAKE, 1, True)]},
            {"items": [(DRAKE, 2, True), (TYPHOON, 1, False)]},
            {"items": [(DRAKE, 2, True), (TYPHOON, 1, True)]},
            {"type": "courier"},
            {"for_corporation": True},
            {"date_issued": timezone.now() + timedelta(days=15)},
            {"items_fetched_at": None},
            {"status": "deleted"},
            {"date_expired": timezone.now() - timedelta(hours=1)},
            {"date_issued": timezone.now() - timedelta(days=1)},
        ):
            with self.subTest(wrong=wrong):
                contract = self.in_game(self.row, **wrong)
                self.assertEqual("said_yes", self.state())
                contract.delete()

    def test_a_yes_without_a_contract_ends_after_two_weeks(self):
        ExportInvite.objects.filter(accepted_at__isnull=False).update(
            accepted_at=timezone.now() - timedelta(days=15)
        )
        offer = self.read(f"/exports/{self.offer_id}", self.hauler)
        self.assertEqual((0, []), (offer["pays"], offer["sellers"]))
        self.assertEqual([], self.hek()["sale"])

    def test_the_buyers_contracts_are_read_more_often(self):
        audiences = load_audiences()
        buyer = self.hauler.evecharacter_set.first().pk
        self.assertEqual({buyer}, audiences.export_buyers)
        self.assertTrue(audiences.in_scope(CONTRACT_ITEMS, buyer))
