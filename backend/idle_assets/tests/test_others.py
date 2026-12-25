"""Other pilots' idle assets: who sees what, and asking them."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth.models import Permission
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from eveonline.models import EveCharacter, EveLocation, EvePlayer
from groups.models import UserCommunityStatus
from idle_assets.endpoints import get_overview
from idle_assets.helpers import asks
from idle_assets.models import (
    AssetAsk,
    AssetOrganizer,
    AssetsRecord,
    HullUse,
    PrivateAssets,
)
from idle_assets.tasks import refresh_hull_uses_task
from idle_assets.tests.base import (
    AEON,
    DAL_STATION,
    DRAKE,
    HEK_STATION,
    KEEPSTAR,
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
from notifications.channels import (
    _discord_components,  # pylint: disable=protected-access
)
from notifications.models import NotificationDelivery
from notifications.registry import get_type

LISTS = (
    "/overview?by=pilot",
    f"/ships?by=ship&key={REVELATION}",
    f"/ships/ask?by=ship&key={REVELATION}",
    "/items",
    f"/items/{LASER}/pilots",
)


class OthersBase(IdleAssetsBase):
    """Mira (the pilot), Jorn and Sten own things; Halla looks."""

    def setUp(self):
        super().setUp()
        self.halla = self.make_pilot("Halla Brenn", 110)
        self.jorn = self.make_pilot("Jorn Vask", 111)
        self.other_corporation = self.make_corporation(502)
        self.sten = self.make_pilot("Sten Orlo", 112, self.other_corporation)
        self.root = self.make_pilot("Root", 113, is_superuser=True)
        self.doctrine(TYPHOON)
        for user in (self.pilot, self.jorn, self.sten):
            self.own(user, REVELATION, HEK_STATION)
            self.own(user, TYPHOON, HEK_STATION, count=2)
            self.own(user, AEON, HEK_STATION)
            self.stock(user, LASER, 40)
        order = FittingBuyOrder.objects.create(
            owner=self.halla, stock_paste=""
        )
        FittingBuyOrderItem.objects.create(
            order=order, eve_type_id=LASER, needed_qty=600, buy_qty=600
        )
        self.refresh()

    def stock(self, user, type_id, quantity, location_id=KEEPSTAR):
        CharacterStock.objects.create(
            character=user.evecharacter_set.first(),
            location_id=location_id,
            type_id=type_id,
            quantity=quantity,
        )

    def organizer(self, user=None):
        user = user or self.halla
        AssetOrganizer.objects.create(user=user)
        return user

    def director(self):
        self.corporation.directors.add(self.halla.evecharacter_set.first())
        return self.halla

    def names(self, path, user):
        page = self.read(path, user)
        if isinstance(page, dict):
            page = page.get("groups") or page.get("pilots") or page["ships"]
        return sorted({row.get("pilot_name") or row["name"] for row in page})

    def total(self, tab, user):
        return self.read(f"/{tab}/overview", user)["ships"]

    def status(self, path, user):
        return self.call("get", path, user).status_code


class WhoSeesWhatTests(OthersBase):
    def test_a_pilot_sees_neither_corporation_nor_alliance(self):
        for scope in ("corporation", "alliance"):
            for path in LISTS:
                with self.subTest(scope=scope, path=path):
                    self.assertEqual(
                        404, self.status(f"/{scope}{path}", self.halla)
                    )
        self.assertEqual(
            {
                "corporation": False,
                "alliance": False,
                "settings": False,
                "exports": False,
            },
            self.read("/access", self.halla),
        )

    def test_the_hidden_feature_comes_first(self):
        organizer = self.organizer()
        organizer.groups.clear()
        for path in LISTS:
            with self.subTest(path=path):
                self.assertEqual(
                    403, self.status(f"/alliance{path}", organizer)
                )
        for method, path, data in (
            ("get", "/access", None),
            ("get", "/organizers", None),
            ("post", "/organizers", {"pilot_name": "Mira Tash"}),
            ("delete", f"/organizers/{organizer.id}", None),
            ("post", "/asks/1/answer", {"answer": "moving"}),
            (
                "post",
                "/alliance/asks",
                {
                    "kind": "ship",
                    "pilots": [
                        {
                            "user_id": self.pilot.id,
                            "type_id": REVELATION,
                            "location_id": HEK_STATION,
                        }
                    ],
                },
            ),
        ):
            with self.subTest(path=path):
                self.assertEqual(
                    403,
                    self.call(method, path, organizer, data).status_code,
                )

    def test_a_director_sees_their_own_corporation_only(self):
        director = self.director()
        for path in LISTS:
            if path == "/items":
                continue
            with self.subTest(path=path):
                self.assertEqual(
                    ["Jorn Vask", "Mira Tash"],
                    self.names(f"/corporation{path}", director),
                )
                self.assertEqual(
                    404, self.status(f"/alliance{path}", director)
                )
        self.assertEqual(
            {
                "corporation": True,
                "alliance": False,
                "settings": False,
                "exports": False,
            },
            self.read("/access", director),
        )

    def test_losing_the_role_ends_it_on_the_next_request(self):
        director = self.director()
        self.assertEqual(200, self.status("/corporation/overview", director))
        self.corporation.directors.clear()
        self.assertEqual(404, self.status("/corporation/overview", director))

    def test_a_director_who_left_is_out_before_the_roles_are_read_again(self):
        director = self.director()
        EveCharacter.objects.filter(user=director).update(
            corporation_id=self.other_corporation.corporation_id
        )
        self.assertEqual(404, self.status("/corporation/overview", director))
        self.assertFalse(self.read("/access", director)["corporation"])

    def test_an_organizer_sees_the_alliance_without_supers(self):
        organizer = self.organizer()
        page = self.read("/alliance/overview?by=ship", organizer)
        self.assertEqual(
            [("Revelation", 3), ("Typhoon", 6)],
            [(row["name"], row["ships"]) for row in page["groups"]],
        )
        self.assertEqual(
            (9, 3, 2),
            tuple(page[key] for key in ("ships", "pilots", "corporations")),
        )
        self.assertEqual(
            404, self.status(f"/alliance/ships?by=ship&key={AEON}", organizer)
        )
        self.assertEqual(404, self.status("/corporation/overview", organizer))

    def test_a_superuser_is_not_an_organizer(self):
        for path in LISTS:
            with self.subTest(path=path):
                self.assertEqual(
                    404, self.status(f"/alliance{path}", self.root)
                )
        access = self.read("/access", self.root)
        self.assertEqual(
            (False, True), (access["alliance"], access["settings"])
        )
        # On the list they see what every organizer sees.
        self.organizer(self.root)
        PrivateAssets.objects.create(user=self.pilot)
        self.assertEqual(
            ["Jorn Vask", "Sten Orlo"],
            self.names("/alliance/overview?by=pilot", self.root),
        )
        self.assertEqual(6, self.total("alliance", self.root))

    def test_private_pilots_are_out_of_names_and_totals(self):
        PrivateAssets.objects.create(user=self.pilot)
        organizer = self.organizer()
        self.assertEqual(6, self.total("alliance", organizer))
        (item,) = self.read("/alliance/items", organizer)["items"]
        self.assertEqual(80, item["have"])
        for path in LISTS:
            if path == "/items":
                continue
            self.assertEqual(
                ["Jorn Vask", "Sten Orlo"],
                self.names(f"/alliance{path}", organizer),
            )
        for path in ("ships", "ships/ask"):
            self.assertEqual(
                404,
                self.status(
                    f"/alliance/{path}?by=pilot&key={self.pilot.id}", organizer
                ),
            )

    def test_leaving_or_going_on_leave_ends_an_organizers_view(self):
        organizer = self.organizer()
        character = organizer.evecharacter_set.first()
        character.alliance_id = OUTSIDE_ALLIANCE
        character.save()
        self.assertEqual(404, self.status("/alliance/overview", organizer))
        character.alliance_id = self.pilot.evecharacter_set.first().alliance_id
        character.save()
        self.assertEqual(200, self.status("/alliance/overview", organizer))
        UserCommunityStatus.objects.create(user=organizer, status="on_leave")
        self.assertEqual(403, self.status("/alliance/overview", organizer))

    def test_a_pilot_who_left_is_no_longer_listed(self):
        organizer = self.organizer()
        EveCharacter.objects.filter(user=self.sten).update(
            alliance_id=OUTSIDE_ALLIANCE
        )
        self.assertEqual(
            ["Jorn Vask", "Mira Tash"],
            self.names("/alliance/overview", organizer),
        )

    def test_ships_at_an_undisclosed_deployment_are_left_out(self):
        organizer = self.organizer()
        self.own(self.pilot, REVELATION, DAL_STATION)
        EveLocation.objects.create(
            location_id=DAL_STATION,
            location_name="Dal",
            solar_system_id=30002526,
            solar_system_name="Dal",
            deployment_active=True,
            audience=EveLocation.AUDIENCE_GROUPS,
        )
        # Next door in the same system gives it away as well.
        next_door = EveLocation.objects.create(
            location_id=DAL_STATION + 1,
            location_name="Dal - Fortizar",
            solar_system_id=30002526,
            solar_system_name="Dal",
        )
        self.own(self.pilot, REVELATION, next_door.location_id)
        self.assertEqual(9, self.total("alliance", organizer))
        self.assertEqual(
            404,
            self.status(
                f"/alliance/ships?by=place&key={DAL_STATION}", organizer
            ),
        )

    def test_opening_is_recorded_without_a_pilots_name(self):
        organizer = self.organizer()
        self.ships("alliance", organizer, by="pilot", key=self.pilot.id)
        self.ships("alliance", organizer, by="place", key=HEK_STATION)
        self.read("/alliance/overview?by=corporation", organizer)
        self.assertEqual(
            {
                (organizer.id, "opened", "One pilot's ships (alliance)"),
                (organizer.id, "opened", "Ships in Hek (alliance)"),
                (organizer.id, "opened", "Assets by corporation (alliance)"),
            },
            set(AssetsRecord.objects.values_list("by", "action", "what")),
        )
        self.read("/mine/overview", organizer)
        self.assertEqual(3, AssetsRecord.objects.count())
        self.read("/alliance/overview?by=pilot&offset=1", organizer)
        self.assertEqual(4, AssetsRecord.objects.count())

    def test_only_superusers_read_the_record(self):
        staff = self.make_pilot("Clerk", 120, is_staff=True)
        staff.user_permissions.set(
            Permission.objects.filter(content_type__app_label="idle_assets")
        )
        for model in (AssetsRecord, AssetAsk, AssetOrganizer, PrivateAssets):
            page = admin.site._registry[  # pylint: disable=protected-access
                model
            ]
            request = RequestFactory().get("/")
            request.user = staff
            self.assertFalse(page.has_view_permission(request), model)
            request.user = self.root
            self.assertTrue(page.has_view_permission(request), model)
            self.assertEqual(
                model is not AssetsRecord, page.has_delete_permission(request)
            )

    def test_an_unknown_place_or_hull_is_not_found(self):
        organizer = self.organizer()
        for path in (
            f"/ships?by=place&key={DAL_STATION}",
            f"/ships?by=ship&key={DRAKE}",
            f"/ships/ask?by=ship&key={DRAKE}",
            "/ships?by=pilot&key=999999",
            "/overview?corporation_id=999999",
            f"/items/{OGRE}/pilots",
        ):
            with self.subTest(path=path):
                self.assertEqual(
                    404, self.status(f"/alliance{path}", organizer)
                )


class ListTests(OthersBase):
    def test_why_each_ship_is_idle(self):
        organizer = self.organizer()
        self.own(self.pilot, DRAKE, HEK_STATION)
        self.own(self.jorn, DRAKE, HEK_STATION, in_asset_safety=True)
        self.flew(self.pilot, REVELATION, days_ago=10)
        self.flew(self.jorn, REVELATION, days_ago=170)
        self.refresh()
        page = self.read("/alliance/overview", organizer)
        self.assertEqual(
            {
                "wrong_place": (8, 2 * 3000 * MILLION + 6 * 200 * MILLION),
                "never_used": (1, 50 * MILLION),
                "not_used_lately": (0, 0),
                "cannot_fly": (0, 0),
                "in_safety": (1, 50 * MILLION),
            },
            {
                row["reason"]: (row["ships"], row["worth"])
                for row in page["reasons"]
            },
        )
        rows = {
            row["pilot_name"]: (row["reason"], row["last_used"])
            for row in self.ships("alliance", organizer, key=REVELATION)
        }

        def day(days_ago):
            at = timezone.now() - timedelta(days=days_ago)
            return at.date().isoformat()

        self.assertEqual(
            {
                "Mira Tash": (None, day(10)),
                "Jorn Vask": ("wrong_place", day(170)),
                "Sten Orlo": ("wrong_place", None),
            },
            rows,
        )
        self.assertEqual(
            ["Jorn Vask"],
            self.names("/alliance/overview?reason=in_safety", organizer),
        )

    def test_a_hull_we_have_not_looked_at_has_no_reason(self):
        organizer = self.organizer()
        HullUse.objects.all().delete()
        self.own(self.pilot, DRAKE, HEK_STATION, in_asset_safety=True)
        page = self.read("/alliance/overview", organizer)
        self.assertEqual(
            {"in_safety"},
            {row["reason"] for row in page["reasons"] if row["ships"]},
        )
        for row in self.ships("alliance", organizer):
            self.assertIsNone(row["reason"])

    def test_the_task_forgets_who_left(self):
        self.assertTrue(HullUse.objects.filter(user=self.sten).exists())
        EveCharacter.objects.filter(user=self.sten).update(
            alliance_id=OUTSIDE_ALLIANCE
        )
        refresh_hull_uses_task()
        self.assertFalse(HullUse.objects.filter(user=self.sten).exists())
        self.assertTrue(HullUse.objects.filter(user=self.jorn).exists())

    def test_a_corporation_leads_to_its_pilots(self):
        organizer = self.organizer()
        page = self.read("/alliance/overview?by=corporation", organizer)
        self.assertEqual(
            {(501, "Corporation 501", 2), (502, "Corporation 502", 1)},
            {
                (row["key"], row["name"], row["pilots"])
                for row in page["groups"]
            },
        )
        page = self.read("/alliance/overview?corporation_id=502", organizer)
        self.assertEqual(
            (502, "Corporation 502", 3),
            (page["corporation_id"], page["corporation_name"], page["ships"]),
        )
        self.assertEqual(["Sten Orlo"], [r["name"] for r in page["groups"]])

    def test_fifty_pilots_at_a_time(self):
        organizer = self.organizer()
        with patch.object(get_overview, "GROUPS_A_PAGE", 2):
            first = self.read("/alliance/overview", organizer)
            rest = self.read("/alliance/overview?offset=2", organizer)
        self.assertEqual((2, 1), (len(first["groups"]), first["more"]))
        self.assertEqual((1, 0), (len(rest["groups"]), rest["more"]))
        self.assertEqual(
            {"Mira Tash", "Jorn Vask", "Sten Orlo"},
            {row["name"] for row in first["groups"] + rest["groups"]},
        )

    def test_who_can_be_asked(self):
        """Not what is in asset safety, where we fly, or not idle."""
        organizer = self.organizer()
        for place, extra in (
            (KEEPSTAR, {}),
            (DAL_STATION, {"in_asset_safety": True}),
        ):
            self.own(self.pilot, DRAKE, place, **extra)
        self.flew(self.pilot, TYPHOON, days_ago=1)
        self.refresh()
        path = f"?by=pilot&key={self.pilot.id}"
        self.assertEqual(
            1, self.read(f"/alliance/ships{path}", organizer)["askable"]
        )
        page = self.read(f"/alliance/ships/ask{path}", organizer)
        self.assertEqual(
            [("Revelation", 1, "Hek")],
            [
                (row["type_name"], row["count"], row["system_name"])
                for row in page["pilots"]
            ],
        )
        self.assertEqual(
            ["Amamake"], [row["name"] for row in page["stagings"]]
        )

    def test_who_was_asked_makes_room_for_the_next(self):
        organizer = self.organizer()
        path = f"/alliance/ships/ask?by=ship&key={TYPHOON}"
        other = self.make_pilot("Second", 881)
        for user, count in ((self.pilot, 5), (other, 1)):
            self.own(user, TYPHOON, DAL_STATION, count)
        self.refresh()
        with patch("idle_assets.endpoints.get_ships_to_ask.ASKS_A_DAY", 1):
            page = self.read(path, organizer)
            (first,) = page["pilots"]
            AssetAsk.objects.create(
                pilot_id=first["user_id"],
                asked_by=organizer,
                kind=AssetAsk.Kind.SHIP,
                type_id=TYPHOON,
                count=1,
                from_location_id=first["location_id"],
            )
            (second,) = self.read(path, organizer)["pilots"]
        self.assertNotEqual(
            (first["user_id"], first["location_id"]),
            (second["user_id"], second["location_id"]),
        )

    def test_an_order_for_a_hull_shows_nobodys(self):
        organizer = self.organizer()
        for hull in (AEON, TYPHOON):
            FittingBuyOrderItem.objects.create(
                order=FittingBuyOrder.objects.get(),
                eve_type_id=hull,
                needed_qty=1,
                buy_qty=1,
            )
            self.stock(self.pilot, hull, 1)
            with self.subTest(hull):
                items = self.read("/alliance/items", organizer)["items"]
                self.assertEqual([LASER], [row["type_id"] for row in items])
                self.assertEqual(
                    404,
                    self.status(f"/alliance/items/{hull}/pilots", organizer),
                )

    def test_a_pilot_without_a_main_still_has_a_row(self):
        EvePlayer.objects.filter(user=self.sten).delete()
        self.assertIn(
            self.sten.username,
            self.names("/alliance/overview", self.organizer()),
        )

    def test_nobody_is_asked_to_sell_to_their_own_order(self):
        self.stock(self.halla, LASER, 500)
        (item,) = self.read("/alliance/items", self.organizer())["items"]
        self.assertEqual(120, item["have"])

    def test_items_our_orders_need(self):
        organizer = self.organizer()
        (item,) = self.read("/alliance/items", organizer)["items"]
        self.assertEqual(
            (600, 120, 480 * MILLION),
            (item["need"], item["have"], item["worth"]),
        )

    def test_more_pilots_take_no_more_queries(self):
        organizer = self.organizer()

        def queries():
            with CaptureQueriesContext(connection) as seen:
                for path in LISTS:
                    self.read(f"/alliance{path}", organizer)
            return len(seen)

        queries()
        few = queries()
        for number in range(5):
            user = self.make_pilot(f"Pilot {number}", 300 + number)
            self.own(user, REVELATION, DAL_STATION)
            self.own(user, TYPHOON, DAL_STATION)
            self.stock(user, LASER, 1)
        self.refresh()
        self.assertLessEqual(queries(), few)


class AskTests(OthersBase):
    def setUp(self):
        super().setUp()
        self.organizer()

    def ask(self, *users, type_id=REVELATION, sender=None, **extra):
        return self.call(
            "post",
            "/alliance/asks",
            sender or self.halla,
            {
                "kind": "ship",
                "to_location_id": KEEPSTAR,
                "pilots": [
                    {
                        "user_id": user.id,
                        "type_id": type_id,
                        "location_id": HEK_STATION,
                    }
                    for user in users
                ],
                **extra,
            },
        )

    def test_the_pilot_is_asked_and_answers(self):
        done = self.ask(self.pilot, note="Dread fleet on Saturday.")
        self.assertEqual({"asked": 1, "skipped": 0}, done.json())
        (ask,) = self.read("/mine", self.pilot)["asks"]
        self.assertEqual(
            ("Revelation", "Hek", "Amamake", "Halla Brenn"),
            (
                ask["type_name"],
                ask["from_system"],
                ask["to_system"],
                ask["asked_by"],
            ),
        )
        answer = self.call(
            "post",
            f"/asks/{ask['id']}/answer",
            self.pilot,
            {"answer": "moving"},
        )
        self.assertEqual(204, answer.status_code)
        self.assertEqual([], self.read("/mine", self.pilot)["asks"])
        rows = {
            row["pilot_name"]: row["answer"]
            for row in self.read(
                f"/alliance/ships/ask?by=ship&key={REVELATION}", self.halla
            )["pilots"]
        }
        self.assertEqual("moving", rows["Mira Tash"])
        self.assertIsNone(rows["Jorn Vask"])
        record = AssetsRecord.objects.get(action="asked")
        self.assertEqual("1 pilots (alliance) about: Revelation", record.what)

    def test_the_message_names_no_place(self):
        self.ask(self.pilot, note="Saturday.")
        delivery = NotificationDelivery.objects.get()
        self.assertEqual(self.pilot, delivery.user)
        text = str(delivery.payload)
        self.assertIn("Can you bring your Revelation to staging?", text)
        for place in ("Hek", "Amamake"):
            self.assertNotIn(place, text)
        (row,) = _discord_components(delivery.payload, delivery.pk)
        self.assertEqual(
            ["I'll sell it", "I'll move it", "Keep it there"],
            [button["label"] for button in row["components"]],
        )

    def test_a_note_that_names_a_place_is_refused(self):
        for note in ("Your dread in HEK, please", "To Amamake by Friday"):
            response = self.ask(self.pilot, note=note)
            self.assertEqual(400, response.status_code, note)
        self.assertEqual(0, AssetAsk.objects.count())
        self.assertEqual(
            200, self.ask(self.pilot, note="Heks and hexes").status_code
        )

    def test_someone_else_cannot_answer(self):
        self.ask(self.pilot)
        ask = AssetAsk.objects.get()
        path = f"/asks/{ask.pk}/answer"
        for user, value in (
            (self.jorn, "moving"),
            (self.halla, "moving"),
        ):
            response = self.call("post", path, user, {"answer": value})
            self.assertEqual(404, response.status_code)
        missing = self.call(
            "post", "/asks/999999/answer", self.jorn, {"answer": "moving"}
        )
        self.assertEqual(response.json(), missing.json())

    def test_what_the_sender_may_not_see_is_not_found(self):
        PrivateAssets.objects.create(user=self.jorn)
        for case, response in {
            "private": self.ask(self.pilot, self.jorn),
            "a super": self.ask(self.pilot, type_id=AEON),
            "not theirs": self.ask(self.halla),
            "nowhere we fly": self.ask(self.pilot, to_location_id=DAL_STATION),
        }.items():
            with self.subTest(case=case):
                self.assertEqual(404, response.status_code)
        self.assertEqual(0, AssetAsk.objects.count())

    def test_a_director_cannot_ask_outside_the_corporation(self):
        AssetOrganizer.objects.all().delete()
        director = self.director()
        pilots = [
            {
                "user_id": self.sten.id,
                "type_id": REVELATION,
                "location_id": HEK_STATION,
            }
        ]
        payload = {
            "kind": "ship",
            "pilots": pilots,
            "to_location_id": KEEPSTAR,
        }
        response = self.call("post", "/corporation/asks", director, payload)
        self.assertEqual(404, response.status_code)
        pilots[0]["user_id"] = self.pilot.id
        response = self.call("post", "/corporation/asks", director, payload)
        self.assertEqual(1, response.json()["asked"])

    def test_asking_twice_asks_once(self):
        self.ask(self.pilot)
        again = self.ask(self.pilot, self.pilot, self.jorn)
        self.assertEqual({"asked": 1, "skipped": 1}, again.json())
        self.assertEqual(1, AssetAsk.objects.filter(pilot=self.pilot).count())

    def test_a_pilot_is_asked_three_times_a_week_at_most(self):
        for number in range(3):
            AssetAsk.objects.create(
                pilot=self.pilot,
                asked_by=self.root,
                kind="ship",
                type_id=DRAKE,
                type_name="Drake",
                count=1,
                from_location_id=number,
            )
        self.assertEqual(
            {"asked": 0, "skipped": 1}, self.ask(self.pilot).json()
        )

    def test_a_sender_has_a_limit_a_day(self):
        with patch.object(asks, "ASKS_A_DAY", 1):
            self.assertEqual(200, self.ask(self.pilot).status_code)
            self.assertEqual(429, self.ask(self.jorn).status_code)
        self.assertEqual(1, AssetAsk.objects.count())

    def test_who_cannot_open_the_page_gets_no_message(self):
        self.pilot.groups.clear()
        self.assertEqual(
            {"asked": 0, "skipped": 1}, self.ask(self.pilot).json()
        )
        self.assertEqual(0, NotificationDelivery.objects.count())

    def test_items_are_sold_where_they_lie(self):
        done = self.call(
            "post",
            "/alliance/asks",
            self.halla,
            {
                "kind": "item",
                "pilots": [
                    {
                        "user_id": self.pilot.id,
                        "type_id": LASER,
                        "location_id": KEEPSTAR,
                    }
                ],
            },
        )
        self.assertEqual(1, done.json()["asked"])
        ask = AssetAsk.objects.get()
        delivery = NotificationDelivery.objects.get()
        self.assertEqual(
            "Can you sell us 40 Mega Pulse Laser II?",
            delivery.payload["title"],
        )
        refused = self.call(
            "post", f"/asks/{ask.pk}/answer", self.pilot, {"answer": "moving"}
        )
        self.assertEqual(404, refused.status_code)

    def test_the_buttons_under_the_message(self):
        self.ask(self.pilot)
        delivery = NotificationDelivery.objects.get()
        kind = get_type(delivery.notification_type)
        self.assertIn("Thank you", kind.on_answer(delivery, True))
        self.assertEqual("moving", AssetAsk.objects.get().answer)
        kind.on_answer(delivery, False)
        self.assertEqual("keeping", AssetAsk.objects.get().answer)
        AssetAsk.objects.update(created_at=timezone.now() - timedelta(days=31))
        self.assertIn("over", kind.on_answer(delivery, True))
        delivery.user = self.jorn
        self.assertIn("over", kind.on_answer(delivery, True))

    def test_notification_settings_stay_quiet_while_hidden(self):
        def features(user):
            rows = self.client.get(
                "/api/notifications/preferences", **self.headers(user)
            ).json()
            return {row["feature"] for row in rows}

        self.assertIn("assets", features(self.pilot))
        self.pilot.groups.clear()
        self.assertNotIn("assets", features(self.pilot))


class OrganizersTests(OthersBase):
    def test_a_superuser_adds_and_removes_one(self):
        for _ in range(2):
            added = self.call(
                "post", "/organizers", self.root, {"pilot_name": "mira tash "}
            )
            self.assertEqual(204, added.status_code)
        (row,) = self.read("/organizers", self.root)
        self.assertEqual("Mira Tash", row["pilot_name"])
        self.assertTrue(self.read("/access", self.pilot)["alliance"])
        self.assertEqual(1, self.read("/mine", self.jorn)["organizers"])
        path = f"/organizers/{self.pilot.id}"
        self.assertEqual(204, self.call("delete", path, self.root).status_code)
        self.assertEqual(404, self.call("delete", path, self.root).status_code)
        self.assertFalse(self.read("/access", self.pilot)["alliance"])
        self.assertEqual(
            ["Removed Mira Tash", "Added Mira Tash"],
            [row.what for row in AssetsRecord.objects.all()],
        )

    def test_removed_in_the_admin_is_recorded_too(self):
        organizer = self.organizer()
        page = admin.site._registry[  # pylint: disable=protected-access
            AssetOrganizer
        ]
        request = RequestFactory().post("/")
        request.user = self.root
        page.delete_model(request, AssetOrganizer.objects.get())
        self.assertFalse(AssetOrganizer.objects.exists())
        row = AssetsRecord.objects.get()
        self.assertEqual(
            (self.root, f"Removed {organizer.username}"), (row.by, row.what)
        )

    def test_nobody_else_can(self):
        organizer = self.organizer()
        for method, path, data in (
            ("get", "/organizers", None),
            ("post", "/organizers", {"pilot_name": "Mira Tash"}),
            ("delete", f"/organizers/{organizer.id}", None),
        ):
            with self.subTest(path=path):
                self.assertEqual(
                    404,
                    self.call(method, path, organizer, data).status_code,
                )
        self.assertEqual(1, AssetOrganizer.objects.count())

    def test_an_outsider_or_a_typo_is_refused(self):
        EveCharacter.objects.filter(user=self.jorn).update(
            alliance_id=OUTSIDE_ALLIANCE
        )
        for name in ("Jorn Vask", "Nobody"):
            response = self.call(
                "post", "/organizers", self.root, {"pilot_name": name}
            )
            self.assertEqual(400, response.status_code)
