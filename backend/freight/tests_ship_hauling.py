"""The Ships tab: booking, limits, haulers, contracts and settings (#3883)."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.db import connection
from django.db.models import signals
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from eveuniverse.models import (
    EveCategory,
    EveConstellation,
    EveDogmaAttribute,
    EveGroup,
    EveRegion,
    EveSolarSystem,
    EveType,
    EveTypeDogmaAttribute,
)

from app.test import TestCase
from app.testing import auth_headers
from discord.forwarding.matching import Event
from discord.models import DiscordChannel, DiscordGuild, DiscordUser
from discord.testing import alliance_rule
from eveonline.character_sync import (
    CONTRACT_ITEMS,
    CONTRACTS,
    SECTIONS_BY_NAME,
    SHIP_HAUL_INTERVAL,
    load_audiences,
)
from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCharacterContract,
    EveCharacterContractItem,
    EveCharacterSyncState,
    EveLocation,
)
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting
from freight.models import (
    FreightChangeLog,
    FreightSettings,
    ShipBooking,
    ShipHauler,
    ShipHaulWait,
    ShipRun,
)
from freight.ships import follow, rules, tickets
from freight.tasks import open_ship_haul_ticket
from freight.tests_contract_queue import make_hauler
from groups.helpers.feature_access import clear_feature_cache
from groups.helpers.feature_characters import list_character
from groups.models import (
    AffiliationType,
    FeatureCharacter,
    PilotFeature,
    UserAffiliation,
)
from help_tickets.models import HelpRequestCategory, HelpTicketPanel
from notifications.models import NotificationDelivery
from tribes.models import TribeGroup, TribeGroupChief

BASE = "/api/freight/ships"
MANAGE = "/api/freight/manage/ships"
MILLION = 1_000_000
STAGING, HUOLA, JITA = 9001, 9002, 9003
TYPHOON, HUGINN, CHIMERA, LIF, ORE = 644, 11961, 23915, 37606, 34

Status = ShipBooking.Status
Run = ShipRun.Status


class ShipHaulingBase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.addCleanup(clear_feature_cache)
        cache.clear()
        self._universe()
        self._places()
        scopes = patch("freight.ships.service.has_scopes", return_value=True)
        self.has_scopes = scopes.start()
        self.addCleanup(scopes.stop)
        prices = {TYPHOON: 300 * MILLION, HUGINN: 400 * MILLION, ORE: 5}
        self.prices = prices

        def fake(ids):
            return {i: prices[i] for i in ids if i in prices}

        for where in ("rules", "follow"):
            patcher = patch(
                f"freight.ships.{where}.get_prices_by_type_id",
                side_effect=fake,
            )
            patcher.start()
            self.addCleanup(patcher.stop)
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
        # Also makes the Freighters group and links every feature.
        make_hauler(User.objects.create(username="member"))
        self.pilot = self.make_pilot("Rinnulf Fehrnah", 101)
        self.hauler = self.make_pilot("Sigrun Dahl", 201)
        self.chief = User.objects.create(username="chief")
        TribeGroupChief.objects.create(
            tribe_group=TribeGroup.objects.get(code="supply.freighters"),
            region="EU",
            user=self.chief,
        )
        clear_feature_cache()
        self.typhoon = self.own(self.pilot, TYPHOON, "Typhoon", 1)
        self.huginn = self.own(self.pilot, HUGINN, "Huginn", 2)
        self.own(self.hauler, CHIMERA, "Chimera", 3)
        self.tomorrow = rules.today() + timedelta(days=3)

    def _universe(self):
        ships = EveCategory.objects.create(id=6, name="Ship", published=True)
        material = EveCategory.objects.create(
            id=4, name="Material", published=True
        )
        groups = {
            27: ("Battleship", ships),
            906: ("Combat Recon", ships),
            547: ("Carrier", ships),
            1538: ("Force Auxiliary", ships),
            18: ("Mineral", material),
        }
        for pk, (name, category) in groups.items():
            EveGroup.objects.create(
                id=pk, name=name, eve_category=category, published=True
            )
        for pk, name, group, volume in (
            (TYPHOON, "Typhoon", 27, 414_000),
            (HUGINN, "Huginn", 906, 96_000),
            (CHIMERA, "Chimera", 547, 11_925_000),
            (LIF, "Lif", 1538, 13_000_000),
            (ORE, "Tritanium", 18, 0.01),
        ):
            EveType.objects.create(
                id=pk,
                name=name,
                eve_group_id=group,
                volume=volume,
                published=True,
            )
        EveDogmaAttribute.objects.create(id=908, name="shipBay")
        for pk in (CHIMERA, LIF):
            EveTypeDogmaAttribute.objects.create(
                eve_type_id=pk, eve_dogma_attribute_id=908, value=1_000_000
            )
        doctrine = EveDoctrine.objects.create(name="Phoons")
        for pk, name in ((TYPHOON, "Typhoon"), (HUGINN, "Huginn")):
            fitting = EveFitting.objects.create(
                name=f"[FL33T] {name}",
                ship_id=pk,
                eft_format=f"[{name}, [FL33T] {name}]\n",
            )
            EveDoctrineFitting.objects.create(
                doctrine=doctrine, fitting=fitting, role="primary"
            )

    def _places(self):
        region = EveRegion.objects.create(id=1, name="Heimatar")
        constellation = EveConstellation.objects.create(
            id=1, name="Hed", eve_region=region
        )
        for pk, name, security, extra in (
            (STAGING, "Amamake", 0.4, {"staging_active": True}),
            (HUOLA, "Huola", 0.4, {"deployment_active": True}),
            (JITA, "Jita", 0.9, {}),
        ):
            EveSolarSystem.objects.create(
                id=pk,
                name=name,
                security_status=security,
                eve_constellation=constellation,
            )
            EveLocation.objects.create(
                location_id=pk,
                location_name=f"{name} - Keepstar",
                short_name=name[:3].upper(),
                solar_system_id=pk,
                solar_system_name=name,
                freight_active=True,
                **extra,
            )

    def make_pilot(self, name, character_id, listed=True):
        user = User.objects.create(username=name)
        UserAffiliation.objects.create(user=user, affiliation=self.alliance)
        character = EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=user
        )
        EveCharacterSyncState.objects.create(
            character=character,
            section="assets",
            next_due_at=timezone.now(),
            synced_at=timezone.now(),
        )
        if listed:
            list_character("freight.ships", character)
        return user

    def take_off_the_list(self, user):
        FeatureCharacter.objects.filter(
            code="freight.ships",
            character_id__in=user.evecharacter_set.values("character_id"),
        ).delete()

    def own(self, user, type_id, name, item_id, location=STAGING):
        return EveCharacterAsset.objects.create(
            character=user.evecharacter_set.first(),
            type_id=type_id,
            type_name=name,
            location_id=location,
            location_name="x",
            item_id=item_id,
        )

    def call(self, method, path, user, data=None, base=BASE):
        return getattr(self.client, method)(
            f"{base}{path}",
            data=data,
            content_type="application/json",
            **auth_headers(user),
        )

    def make_run(self, user=None, approved=True, **extra):
        user = user or self.hauler
        hauler, _ = ShipHauler.objects.get_or_create(
            user=user,
            defaults={
                "status": (
                    ShipHauler.Status.APPROVED
                    if approved
                    else ShipHauler.Status.CHECKING
                )
            },
        )
        fields = {
            "ship_type_id": CHIMERA,
            "ship_name": "Chimera",
            "bay_m3": 1_000_000,
            "origin_id": STAGING,
            "destination_id": HUOLA,
            "leaves_on": self.tomorrow,
            "status": Run.OPEN if approved else Run.CHECKING,
            **extra,
        }
        return ShipRun.objects.create(
            hauler=hauler, character=user.evecharacter_set.first(), **fields
        )

    def book(self, run, items=(1,), user=None):
        return self.call(
            "post",
            "/bookings",
            user or self.pilot,
            {"run_id": run.pk, "item_ids": list(items)},
        )

    def contract(self, contract_id, sender, to, ships, **extra):
        """A contract the sync stored, items read unless ships is None."""
        fields = {
            "type": "item_exchange",
            "status": "outstanding",
            "issuer_id": sender,
            "assignee_id": to,
            "title": "Rinnulf Fehrnah - Huola",
            "price": 0,
            "date_issued": timezone.now(),
            "date_expired": timezone.now() + timedelta(days=3),
            "items_fetched_at": None if ships is None else timezone.now(),
            **extra,
        }
        row = EveCharacterContract.objects.create(
            contract_id=contract_id,
            character=self.hauler.evecharacter_set.first(),
            **fields,
        )
        for index, type_id in enumerate(ships or ()):
            EveCharacterContractItem.objects.create(
                contract=row,
                record_id=index,
                type_id=type_id,
                quantity=1,
                is_included=True,
                is_singleton=True,
            )
        return row

    def contracts_read(self):
        """The site has read the hauler's contracts, after anything so far."""
        EveCharacterSyncState.objects.update_or_create(
            character=self.hauler.evecharacter_set.first(),
            section=CONTRACTS,
            defaults={
                "synced_at": timezone.now() + timedelta(minutes=10),
                "next_due_at": timezone.now() + timedelta(hours=4),
            },
        )

    def told(self, user):
        return list(
            NotificationDelivery.objects.filter(user=user, channel="discord")
            .order_by("pk")
            .values_list("payload__title", flat=True)
        )


class PilotTestCase(ShipHaulingBase):
    def test_state_lists_doctrine_ships_with_value_and_fee(self):
        self.own(self.pilot, ORE, "Tritanium", 9)
        state = self.call("get", "", self.pilot).json()
        self.assertTrue(state["can_book"])
        self.assertTrue(state["assets_seen"])
        self.assertEqual(
            [(s["name"], s["value"], s["fee"]) for s in state["ships"]],
            [
                ("Huginn", 400 * MILLION, 4_800_000),
                ("Typhoon", 300 * MILLION, 20_700_000),
            ],
        )

    def test_routes_leave_out_high_security(self):
        state = self.call("get", "", self.pilot).json()
        self.assertEqual(
            [
                (r["origin"]["name"], r["destination"]["name"])
                for r in state["routes"]
            ],
            [("Amamake", "Huola")],
        )

    def test_a_ship_elsewhere_adds_its_route(self):
        self.own(self.pilot, HUGINN, "Huginn", 5, location=HUOLA)
        state = self.call("get", "", self.pilot).json()
        self.assertEqual(len(state["routes"]), 2)

    def test_off_the_list_sees_and_books_nothing(self):
        run = self.make_run()
        other = self.make_pilot("Outsider", 301, listed=False)
        self.own(other, TYPHOON, "Typhoon", 50)
        state = self.call("get", "", other).json()
        self.assertFalse(state["can_book"])
        self.assertEqual((state["ships"], state["runs"]), ([], []))
        self.assertEqual(self.book(run, (50,), other).status_code, 403)
        self.assertEqual(
            self.call("post", "/waits", other, {}).status_code, 403
        )
        self.assertEqual(self.call("get", "/offer", other).status_code, 403)

    def test_a_removed_pilot_keeps_their_booking(self):
        self.book(self.make_run())
        self.take_off_the_list(self.pilot)
        state = self.call("get", "", self.pilot).json()
        self.assertFalse(state["can_book"])
        self.assertEqual(len(state["bookings"]), 1)

    def test_booking_shows_every_contract_field_and_tells_the_hauler(self):
        run = self.make_run()
        with self.captureOnCommitCallbacks(execute=False):
            response = self.book(run, (1, 2))
        self.assertEqual(response.status_code, 200, response.content)
        state = response.json()
        booking = state["bookings"][0]
        self.assertEqual(booking["title"], "Rinnulf Fehrnah - Huola")
        self.assertEqual(booking["hauler_name"], "Sigrun Dahl")
        self.assertEqual(booking["fee"], 25_500_000)
        self.assertEqual(
            booking["send_by"],
            (self.tomorrow - timedelta(days=1)).isoformat(),
        )
        self.assertEqual(state["ships"], [])
        self.assertEqual(
            self.told(self.hauler),
            ["Rinnulf Fehrnah booked your run to Huola"],
        )

    def test_ships_of_two_characters_are_two_bookings(self):
        alt = EveCharacter.objects.create(
            character_id=102, character_name="Alt", user=self.pilot
        )
        EveCharacterAsset.objects.filter(item_id=2).update(character=alt)
        state = self.book(self.make_run(), (1, 2)).json()
        self.assertEqual(
            sorted(b["title"] for b in state["bookings"]),
            ["Alt - Huola", "Rinnulf Fehrnah - Huola"],
        )

    def test_the_day_is_all_a_pilot_learns(self):
        run = self.make_run()
        state = self.call("get", "", self.pilot).json()
        self.assertEqual(
            state["runs"][0]["leaves_on"], run.leaves_on.isoformat()
        )
        self.assertNotIn("time", " ".join(state["runs"][0]))

    def test_refuses_what_it_cannot_carry(self):
        run = self.make_run()
        cases = {
            "someone else's ship": (3,),
            "a ship that is gone": (999,),
            "nothing it knows": (1, 999),
        }
        for name, items in cases.items():
            with self.subTest(name):
                self.assertEqual(self.book(run, items).status_code, 400)
        EveCharacterAsset.objects.filter(item_id=1).update(location_id=HUOLA)
        self.assertEqual(self.book(run).status_code, 400)
        self.assertEqual(self.book(run, ()).status_code, 422)
        self.assertFalse(ShipBooking.objects.exists())

    def test_refuses_runs_that_are_not_open(self):
        run = self.make_run()
        for change in (
            {"status": Run.CLOSED},
            {"status": Run.OPEN, "leaves_on": rules.today()},
        ):
            ShipRun.objects.filter(pk=run.pk).update(**change)
            with self.subTest(change):
                self.assertEqual(self.book(run).status_code, 400)

    def test_a_hauler_cannot_book_their_own_run(self):
        run = self.make_run()
        self.own(self.hauler, TYPHOON, "Typhoon", 60)
        self.assertEqual(self.book(run, (60,), self.hauler).status_code, 400)

    def test_hauler_limit(self):
        run = self.make_run()
        ShipHauler.objects.update(max_value=300 * MILLION)
        self.assertEqual(self.book(run, (2,)).status_code, 400)
        self.assertEqual(self.book(run, (1,)).status_code, 200)
        ShipHauler.objects.update(max_value=700 * MILLION - 1)
        self.assertEqual(self.book(run, (2,)).status_code, 400)
        ShipHauler.objects.update(max_value=700 * MILLION)
        self.assertEqual(self.book(run, (2,)).status_code, 200)

    def test_program_limit_counts_every_hauler(self):
        first = self.make_run()
        self.book(first, (1,))
        other = self.make_run(self.make_pilot("Maeve", 202))
        FreightSettings.objects.update(ships_program_limit=699 * MILLION)
        self.assertEqual(self.book(other, (2,)).status_code, 400)
        FreightSettings.objects.update(ships_program_limit=700 * MILLION)
        self.assertEqual(self.book(other, (2,)).status_code, 200)
        self.assertEqual(
            self.call("get", "", self.pilot).json()["program_room"], 0
        )

    def test_ship_bay_limit(self):
        run = self.make_run(bay_m3=500_000)
        self.assertEqual(self.book(run, (1,)).status_code, 200)
        self.assertEqual(self.book(run, (2,)).status_code, 400)

    def test_a_ship_is_booked_once(self):
        self.book(self.make_run())
        other = self.make_run(self.make_pilot("Maeve", 202))
        self.assertEqual(self.book(other).status_code, 400)

    def test_cancel_frees_the_ship_until_it_is_on_board(self):
        run = self.make_run()
        pk = self.book(run).json()["bookings"][0]["booking_id"]
        stranger = self.call("delete", f"/bookings/{pk}", self.hauler)
        self.assertEqual(stranger.status_code, 400)
        state = self.call("delete", f"/bookings/{pk}", self.pilot).json()
        self.assertEqual(state["bookings"], [])
        self.assertEqual(len(state["ships"]), 2)
        pk = self.book(run).json()["bookings"][0]["booking_id"]
        ShipBooking.objects.filter(pk=pk).update(status=Status.ON_BOARD)
        self.assertEqual(
            self.call("delete", f"/bookings/{pk}", self.pilot).status_code,
            400,
        )

    def test_signed_out(self):
        self.assertEqual(self.client.get(BASE).status_code, 401)

    def test_queries_do_not_grow_with_ships_and_runs(self):
        self.book(self.make_run())
        with CaptureQueriesContext(connection) as few:
            self.call("get", "", self.pilot)
        for index in range(4):
            self.own(self.pilot, HUGINN, "Huginn", 70 + index)
            self.make_run(self.make_pilot(f"Hauler {index}", 210 + index))
            ShipBooking.objects.create(
                run=ShipRun.objects.last(),
                pilot=self.pilot,
                character=self.pilot.evecharacter_set.first(),
                fee=1,
                value=1,
                m3=1,
            )
        with self.assertNumQueries(len(few)):
            self.call("get", "", self.pilot)


class HaulerTestCase(ShipHaulingBase):
    def offer(self, user=None, **changes):
        return self.call(
            "post",
            "/run",
            user or self.hauler,
            {
                "character_id": 201,
                "type_id": CHIMERA,
                "origin_id": STAGING,
                "destination_id": HUOLA,
                "leaves_on": self.tomorrow.isoformat(),
                **changes,
            },
        )

    def act(self, action, user=None, **data):
        return self.call(
            "patch", "/run", user or self.hauler, {"action": action, **data}
        )

    def test_offer_options(self):
        self.own(self.hauler, LIF, "Lif", 4)
        self.has_scopes.return_value = False
        options = self.call("get", "/offer", self.hauler).json()
        self.assertEqual(
            [(c["name"], c["bay_m3"]) for c in options["capitals"]],
            [("Chimera", 1_000_000), ("Lif", 1_000_000)],
        )
        self.assertTrue(options["capitals"][0]["needs_access"])
        self.assertTrue(options["needs_check"])
        self.assertEqual(options["limit"], 2_000_000_000)

    def test_first_offer_waits_for_a_manager(self):
        run = self.offer().json()["run"]
        self.assertEqual(run["status"], "checking")
        self.assertEqual(self.call("get", "", self.pilot).json()["runs"], [])
        self.assertEqual(self.told(self.chief), ["New ship hauler to check"])

    def test_an_approved_hauler_opens_at_once_and_waiting_pilots_hear(self):
        ShipHauler.objects.create(user=self.hauler, status="approved")
        self.call(
            "post",
            "/waits",
            self.pilot,
            {"origin_id": STAGING, "destination_id": HUOLA},
        )
        self.assertEqual(self.offer().json()["run"]["status"], "open")
        self.assertEqual(
            self.told(self.pilot), ["A hauler is heading to Huola"]
        )
        self.assertFalse(ShipHaulWait.objects.exists())

    def test_offers_it_refuses(self):
        far = rules.today() + timedelta(days=61)
        for name, changes in {
            "not their capital": {"type_id": LIF},
            "not their character": {"character_id": 101},
            "high security": {"destination_id": JITA},
            "nowhere": {"destination_id": STAGING},
            "today": {"leaves_on": rules.today().isoformat()},
            "next year": {"leaves_on": far.isoformat()},
        }.items():
            with self.subTest(name):
                self.assertEqual(self.offer(**changes).status_code, 400)
        self.has_scopes.return_value = False
        self.assertEqual(self.offer().status_code, 400)
        self.has_scopes.return_value = True
        self.assertEqual(self.offer().status_code, 200)
        self.assertEqual(self.offer().status_code, 400, "one run at a time")

    def test_stop_open_and_change_day(self):
        run = self.make_run()
        self.book(run)
        self.assertEqual(self.act("stop").json()["run"]["status"], "closed")
        self.assertEqual(self.act("open").json()["run"]["status"], "open")
        self.assertEqual(self.act("day").status_code, 400)
        later = self.tomorrow + timedelta(days=1)
        state = self.act("day", leaves_on=later.isoformat()).json()
        self.assertEqual(state["run"]["leaves_on"], later.isoformat())
        self.assertIn(
            f"Your run to Huola leaves {later:%a, %b} {later.day}",
            self.told(self.pilot),
        )

    def test_cancel_tells_pilots_but_not_with_ships_on_board(self):
        self.book(self.make_run())
        ShipBooking.objects.update(status=Status.ON_BOARD)
        self.assertEqual(self.act("cancel").status_code, 400)
        ShipBooking.objects.update(status=Status.SENT)
        self.assertIsNone(self.act("cancel").json()["run"])
        self.assertEqual(
            self.told(self.pilot), ["Your run to Huola is cancelled"]
        )
        self.assertEqual(ShipBooking.objects.get().status, "cancelled")

    def test_arrive_keeps_only_what_is_on_board(self):
        run = self.make_run()
        self.assertEqual(self.act("arrive").status_code, 400)
        self.book(run, (1,))
        self.book(run, (2,))
        aboard, left = ShipBooking.objects.order_by("pk")
        ShipBooking.objects.filter(pk=aboard.pk).update(status=Status.ON_BOARD)
        self.assertEqual(self.act("arrive").json()["run"]["status"], "arrived")
        # The site may not know yet that this one was accepted too.
        follow.follow_ships()
        left.refresh_from_db()
        self.assertEqual(left.status, "booked")
        self.contracts_read()
        follow.follow_ships()
        left.refresh_from_db()
        self.assertEqual(left.status, "cancelled")
        self.assertEqual(
            self.act("day", leaves_on=self.tomorrow.isoformat()).status_code,
            400,
        )

    def test_nobody_else_can_change_a_run(self):
        self.make_run()
        self.assertEqual(self.act("cancel", self.pilot).status_code, 400)


class ContractTestCase(ShipHaulingBase):
    def setUp(self):
        super().setUp()
        self.run_row = self.make_run()
        self.book(self.run_row)
        self.booking = ShipBooking.objects.get()
        NotificationDelivery.objects.all().delete()

    def after(self):
        follow.follow_ships()
        self.booking.refresh_from_db()
        return self.booking

    def test_all_the_way(self):
        out = self.contract(1, 101, 201, None)
        self.assertEqual(self.after().status, "sent")
        self.assertFalse(self.booking.contract_checked)
        EveCharacterContractItem.objects.create(
            contract=out,
            record_id=1,
            type_id=TYPHOON,
            quantity=1,
            is_included=True,
        )
        out.items_fetched_at = timezone.now()
        out.save()
        self.assertTrue(self.after().contract_checked)
        self.assertEqual(self.booking.problem, "")
        out.status, out.date_completed = "finished", timezone.now()
        out.save()
        self.assertEqual(self.after().status, "on_board")
        back = self.contract(2, 201, 101, [TYPHOON], price=20_700_000)
        self.assertEqual(self.after().status, "returned")
        self.assertEqual(self.told(self.pilot), ["Your ships are in Huola"])
        back.status = "finished"
        back.save()
        self.assertEqual(self.after().status, "delivered")
        self.run_row.refresh_from_db()
        self.assertEqual(rules.value_on_the_way(), 0)
        self.assertEqual(
            rules.delivered_counts([self.run_row.hauler_id]),
            {self.run_row.hauler_id: 1},
        )

    def test_contracts_that_are_not_this_booking(self):
        self.contract(1, 101, 999, [TYPHOON])
        self.contract(2, 201, 101, [TYPHOON])
        self.contract(3, 101, 201, [TYPHOON], type="courier")
        self.contract(
            4,
            101,
            201,
            [TYPHOON],
            date_issued=timezone.now() - timedelta(days=2),
        )
        self.contract(5, 101, 201, [TYPHOON], status="rejected")
        self.contract(
            6,
            101,
            201,
            [TYPHOON],
            date_expired=timezone.now() - timedelta(minutes=1),
        )
        self.assertEqual(self.after().status, "booked")

    def test_problems(self):
        cases = (
            ("ships", [TYPHOON, HUGINN], {}, "Typhoon, Huginn"),
            ("ships", [], {}, "no ships"),
            ("price", [TYPHOON], {"price": 5000}, "5,000"),
            ("cargo", [TYPHOON, ORE], {}, "Tritanium"),
        )
        for index, (problem, ships, extra, detail) in enumerate(cases):
            with self.subTest(problem=problem, ships=ships):
                EveCharacterContract.objects.all().delete()
                self.contract(10 + index, 101, 201, ships, **extra)
                self.after()
                self.assertEqual(
                    (self.booking.problem, self.booking.problem_detail),
                    (problem, detail),
                )

    def test_value_over_the_haulers_limit(self):
        ShipHauler.objects.update(max_value=350 * MILLION)
        self.prices[TYPHOON] = 360 * MILLION
        self.contract(1, 101, 201, [TYPHOON])
        self.assertEqual(self.after().problem, "value")

    def test_the_right_ships_win_over_the_newest_contract(self):
        self.contract(1, 101, 201, [TYPHOON], title="hi")
        self.contract(
            2,
            101,
            201,
            [HUGINN],
            date_issued=timezone.now() + timedelta(seconds=5),
        )
        self.assertEqual(self.after().contract_id, 1)

    def test_two_bookings_never_share_a_contract(self):
        self.book(self.run_row, (2,))
        # The second booking's contract comes first.
        self.contract(1, 101, 201, [HUGINN])
        follow.follow_ships()
        follow.follow_ships()
        second = ShipBooking.objects.exclude(contract_id=None).get()
        self.assertNotEqual(second.pk, self.booking.pk)
        self.assertEqual((second.status, second.problem), ("sent", ""))

    def test_a_used_contract_never_delivers_another_booking(self):
        self.own(self.pilot, TYPHOON, "Typhoon", 8)
        self.book(self.run_row, (8,))
        first, second = ShipBooking.objects.order_by("pk")
        ShipBooking.objects.update(
            status=Status.ON_BOARD, accepted_at=timezone.now()
        )
        self.contract(5, 201, 101, [TYPHOON], status="finished")
        for _ in range(3):
            follow.follow_ships()
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(
            sorted([first.status, second.status]), ["delivered", "on_board"]
        )

    def test_other_trades_move_nothing(self):
        self.contract(1, 101, 201, [ORE], title="thanks", status="finished")
        self.assertEqual(self.after().status, "booked")
        ShipBooking.objects.update(
            status=Status.ON_BOARD, accepted_at=timezone.now()
        )
        self.contract(2, 201, 101, [ORE], title="ore", status="finished")
        self.contract(3, 201, 101, None, title="ore", status="finished")
        self.assertEqual(self.after().status, "on_board")

    def test_accepted_before_its_items_are_read(self):
        row = self.contract(1, 101, 201, None)
        self.after()
        row.status = "finished"
        row.save()
        self.assertEqual(self.after().status, "sent")
        self.assertEqual(self.told(self.pilot), [])

    def test_an_accepted_contract_wins_over_a_second_one(self):
        self.contract(1, 101, 201, [TYPHOON], status="finished")
        self.contract(
            2,
            101,
            201,
            [TYPHOON],
            date_issued=timezone.now() + timedelta(seconds=5),
        )
        self.assertEqual(self.after().status, "on_board")

    def test_ending_a_booking_the_hauler_already_loaded_brings_it_back(self):
        row = self.contract(1, 101, 201, [TYPHOON])
        self.after()
        self.call("delete", f"/bookings/{self.booking.pk}", self.pilot)
        self.assertEqual(
            self.told(self.hauler),
            ["Rinnulf Fehrnah cancelled their booking"],
        )
        self.assertEqual(self.after().status, "cancelled")
        self.call("patch", "/run", self.hauler, {"action": "cancel"})
        row.status, row.date_completed = "finished", timezone.now()
        row.save()
        self.assertEqual(self.after().status, "on_board")
        self.run_row.refresh_from_db()
        self.assertEqual(self.run_row.status, "closed")
        self.assertIsNone(self.booking.finished_at)

    def test_arriving_right_after_accepting_keeps_the_ships(self):
        self.book(self.run_row, (2,))
        self.contract(1, 101, 201, [TYPHOON], status="finished")
        late = self.contract(2, 101, 201, [HUGINN])
        self.after()
        response = self.call(
            "patch", "/run", self.hauler, {"action": "arrive"}
        )
        self.assertEqual(response.status_code, 200)
        late.status = "finished"
        late.save()
        self.contracts_read()
        self.after()
        self.assertEqual(
            set(ShipBooking.objects.values_list("status", flat=True)),
            {"on_board"},
        )

    def test_a_contract_that_asks_for_items(self):
        row = self.contract(1, 101, 201, [TYPHOON])
        EveCharacterContractItem.objects.create(
            contract=row,
            record_id=9,
            type_id=ORE,
            quantity=3,
            is_included=False,
        )
        self.after()
        self.assertEqual(
            (self.booking.problem, self.booking.problem_detail),
            ("wants", "3 x Tritanium"),
        )

    def test_a_contract_somewhere_else(self):
        self.contract(1, 101, 201, [TYPHOON], start_location_id=HUOLA)
        self.after()
        self.assertEqual(
            (self.booking.problem, self.booking.problem_detail),
            ("place", "Amamake"),
        )

    def test_an_unknown_item_is_never_called_fine(self):
        self.contract(1, 101, 201, [TYPHOON, 123456])
        self.assertEqual(self.after().status, "sent")
        self.assertFalse(self.booking.contract_checked)

    def test_what_is_inside_counts_against_the_hauler(self):
        ShipHauler.objects.update(max_value=800 * MILLION)
        self.book(self.run_row, (2,))
        self.prices[TYPHOON] = 440 * MILLION
        self.prices[HUGINN] = 440 * MILLION
        self.contract(1, 101, 201, [TYPHOON])
        self.contract(2, 101, 201, [HUGINN])
        follow.follow_ships()
        self.assertEqual(
            list(
                ShipBooking.objects.order_by("pk").values_list(
                    "problem", flat=True
                )
            ),
            ["value", ""],
        )
        self.assertEqual(rules.value_on_the_way(), 740 * MILLION)

    def _aboard(self):
        ShipBooking.objects.update(
            status=Status.ON_BOARD, accepted_at=timezone.now()
        )

    def test_a_contract_back_that_asks_too_much(self):
        self._aboard()
        self.contract(1, 201, 101, [TYPHOON], price=1_000 * MILLION)
        self.assertEqual(self.after().status, "on_board")
        self.after()
        self.assertEqual(self.told(self.pilot), [])
        self.assertEqual(
            self.told(self.hauler), ["Send Rinnulf Fehrnah's contract again"]
        )

    def test_ships_handed_back_before_leaving_are_not_delivered(self):
        self._aboard()
        row = self.contract(1, 201, 101, [TYPHOON], start_location_id=STAGING)
        self.assertEqual(self.after().status, "on_board")
        self.assertEqual(self.told(self.pilot), [])
        row.status = "finished"
        row.save()
        self.assertEqual(self.after().status, "cancelled")
        self.assertEqual(self.after().status, "cancelled")

    def test_booking_brings_the_contracts_read_forward(self):
        self.contracts_read()
        state = EveCharacterSyncState.objects.get(section=CONTRACTS)
        self.assertGreater(state.next_due_at, timezone.now())
        self.book(self.run_row, (2,))
        state.refresh_from_db()
        self.assertLessEqual(state.next_due_at, timezone.now())

    def test_the_day_cannot_move_far_with_ships_on_board(self):
        self._aboard()
        for days, status in ((14, 200), (15, 400)):
            day = rules.today() + timedelta(days=days)
            response = self.call(
                "patch",
                "/run",
                self.hauler,
                {"action": "day", "leaves_on": day.isoformat()},
            )
            self.assertEqual(response.status_code, status)

    def test_a_contract_taken_back_goes_back_to_booked(self):
        row = self.contract(1, 101, 201, [TYPHOON])
        self.after()
        row.status = "cancelled"
        row.save()
        self.assertEqual(self.after().status, "booked")
        self.assertIsNone(self.booking.contract_id)
        self.assertEqual(
            self.told(self.pilot), ["Send your ship contract again"]
        )

    def test_the_hauler_asks_for_a_new_contract(self):
        url = f"/bookings/{self.booking.pk}/ask-again"
        self.contract(1, 101, 201, [HUGINN])
        self.after()
        self.assertEqual(self.call("post", url, self.pilot).status_code, 400)
        self.assertEqual(self.call("post", url, self.hauler).status_code, 200)
        self.assertEqual(
            self.told(self.pilot), ["Send your ship contract again"]
        )

    def test_ask_again_needs_a_problem(self):
        self.contract(1, 101, 201, [TYPHOON])
        self.after()
        url = f"/bookings/{self.booking.pk}/ask-again"
        self.assertEqual(self.call("post", url, self.hauler).status_code, 400)

    def test_no_contract_by_the_day_gives_the_room_back(self):
        ShipRun.objects.update(leaves_on=rules.today() + timedelta(days=1))
        self.assertEqual(self.after().status, "booked")
        ShipRun.objects.update(leaves_on=rules.today())
        # Sent on the last evening, a contract shows up after midnight.
        with patch.object(follow, "STOP_WAITING_AFTER", timedelta(days=1)):
            self.assertEqual(self.after().status, "booked")
        self.contracts_read()
        self.assertEqual(self.after().status, "cancelled")
        self.assertEqual(
            self.told(self.pilot), ["Your ships aren't on the run"]
        )

    def test_a_sent_contract_keeps_its_place_on_the_day(self):
        ShipRun.objects.update(leaves_on=rules.today())
        self.contract(1, 101, 201, [TYPHOON])
        self.assertEqual(self.after().status, "sent")

    def test_late(self):
        ShipBooking.objects.update(status=Status.ON_BOARD)
        for days, late in ((3, 0), (4, 1), (5, 2)):
            ShipRun.objects.update(
                leaves_on=rules.today() - timedelta(days=days)
            )
            state = self.call("get", "", self.pilot).json()
            self.assertEqual(state["bookings"][0]["days_late"], late)

    def test_an_empty_run_ends_after_its_day(self):
        ShipBooking.objects.all().delete()
        ShipRun.objects.update(leaves_on=rules.today())
        follow.follow_ships()
        self.assertEqual(ShipRun.objects.get().status, "open")
        ShipRun.objects.update(leaves_on=rules.today() - timedelta(days=1))
        follow.follow_ships()
        self.assertEqual(ShipRun.objects.get().status, "cancelled")

    def test_an_arrived_run_is_done_when_all_is_delivered(self):
        ShipBooking.objects.update(status=Status.DELIVERED)
        ShipRun.objects.update(status=Run.ARRIVED)
        follow.follow_ships()
        self.assertEqual(ShipRun.objects.get().status, "done")

    def test_the_hauler_contracts_are_read_often(self):
        character = self.hauler.evecharacter_set.first()
        audiences = load_audiences()
        for name in (CONTRACTS, CONTRACT_ITEMS):
            self.assertTrue(audiences.in_scope(name, character.pk))
            self.assertEqual(
                audiences.interval(SECTIONS_BY_NAME[name], character.pk),
                SHIP_HAUL_INTERVAL,
            )


class WaitingTestCase(ShipHaulingBase):
    def wait(self, **route):
        return self.call("post", "/waits", self.pilot, route)

    def test_wait_for_room(self):
        FreightSettings.objects.create(ships_program_limit=0)
        state = self.wait().json()
        self.assertTrue(state["waiting_for_room"])
        self.wait()
        self.assertEqual(ShipHaulWait.objects.count(), 1)
        follow.follow_ships()
        self.assertEqual(self.told(self.pilot), [])
        FreightSettings.objects.update(ships_program_limit=1)
        follow.follow_ships()
        follow.follow_ships()
        self.assertEqual(
            self.told(self.pilot), ["There's room to move your ships"]
        )

    def test_wait_needs_a_real_route(self):
        self.assertEqual(self.wait(origin_id=STAGING).status_code, 400)
        self.assertEqual(
            self.wait(origin_id=STAGING, destination_id=JITA).status_code,
            400,
        )

    def test_listed_capital_pilots_are_asked_once_a_day(self):
        outsider = self.make_pilot("Off list", 401, listed=False)
        self.own(outsider, CHIMERA, "Chimera", 80)
        self.wait(origin_id=STAGING, destination_id=HUOLA)
        with patch("freight.ships.messages.queue_channel_message") as post:
            follow.follow_ships()
            # Asked again by hand: still the same day.
            ShipHaulWait.objects.all().delete()
            self.wait(origin_id=STAGING, destination_id=HUOLA)
            follow.follow_ships()
        post.assert_not_called()
        title = "Ships to move: Amamake to Huola"
        self.assertEqual(self.told(self.hauler), [title])
        self.assertEqual(self.told(outsider), [])

    def test_everyone_asks_in_the_channel(self):
        feature = PilotFeature.objects.get(code="freight.ships")
        feature.scope = "affiliation"
        feature.save()
        feature.affiliations.set([self.alliance])
        clear_feature_cache()
        guild = DiscordGuild.objects.create(guild_id=987, name="g")
        channel = DiscordChannel.objects.create(
            guild=guild,
            channel_id=77,
            name="capitals",
            channel_type="text",
        )
        alliance_rule(channel, Event.SHIP_HAUL_REQUEST)
        self.wait(origin_id=STAGING, destination_id=HUOLA)
        with patch("freight.ships.messages.queue_channel_message") as post:
            follow.follow_ships()
        self.assertEqual(post.call_args.args[0], 77)
        content = post.call_args.kwargs["payload"]["content"]
        self.assertIn("Ships to move: Amamake to Huola", content)
        self.assertIn("1 pilot is waiting", content)
        self.assertEqual(self.told(self.hauler), [])

    def test_old_waits_and_removed_pilots_ask_nobody(self):
        self.wait(origin_id=STAGING, destination_id=HUOLA)
        ShipHaulWait.objects.update(
            created_at=timezone.now() - timedelta(days=15)
        )
        follow.follow_ships()
        self.assertFalse(ShipHaulWait.objects.exists())
        self.wait(origin_id=STAGING, destination_id=HUOLA)
        self.take_off_the_list(self.pilot)
        follow.follow_ships()
        self.assertEqual(self.told(self.hauler), [])

    def test_not_asked_while_someone_goes_there(self):
        self.wait(origin_id=STAGING, destination_id=HUOLA)
        self.make_run(self.make_pilot("Maeve", 202))
        follow.follow_ships()
        self.assertEqual(self.told(self.hauler), [])


class HelpTestCase(ShipHaulingBase):
    def setUp(self):
        super().setUp()
        self.book(self.make_run())
        self.booking = ShipBooking.objects.get()
        group = TribeGroup.objects.get(code="supply.freighters")
        HelpRequestCategory.objects.update_or_create(
            tribe_group=group,
            defaults={"title": "Freight", "code": "supply.freighters"},
        )
        panel = HelpTicketPanel.get_solo()
        panel.channel_id = 55
        panel.save()
        DiscordUser.objects.create(id=500, user=self.pilot)
        DiscordUser.objects.create(id=600, user=self.hauler)

    def test_help_opens_one_ticket_with_everything(self):
        client = MagicMock(guild_id=1)
        client.create_private_thread.return_value = {"id": "99"}
        client.create_message.return_value.json.return_value = {"id": "7"}
        with patch.object(tickets, "discord", client):
            with self.captureOnCommitCallbacks(execute=False) as queued:
                state = self.call(
                    "post", f"/bookings/{self.booking.pk}/help", self.pilot
                ).json()
            self.assertTrue(state["bookings"][0]["help_asked"])
            self.assertTrue(queued)
            open_ship_haul_ticket(self.booking.pk)
            open_ship_haul_ticket(self.booking.pk)
            url = self.call("get", "", self.pilot).json()["bookings"][0][
                "ticket_url"
            ]
        client.create_private_thread.assert_called_once()
        self.assertEqual(url, "https://discord.com/channels/1/99")
        payload = client.create_message.call_args.kwargs["payload"]
        text = payload["embeds"][0]["description"]
        for part in (
            "Typhoon",
            "Amamake to Huola",
            "Sigrun Dahl",
            "20,700,000",
        ):
            self.assertIn(part, text)
        self.assertEqual(
            payload["allowed_mentions"]["users"][:2], ["500", "600"]
        )

    def test_only_for_the_pilots_own_booking(self):
        response = self.call(
            "post", f"/bookings/{self.booking.pk}/help", self.hauler
        )
        self.assertEqual(response.status_code, 400)


class ManageTestCase(ShipHaulingBase):
    def manage(self, method="get", path="", data=None, user=None):
        return self.call(method, path, user or self.chief, data, MANAGE)

    def decide(self, action, **data):
        return self.manage(
            "patch",
            f"/haulers/{self.hauler.pk}",
            {"action": action, **data},
        )

    def test_only_freight_managers(self):
        for method, path, data in (
            ("get", "", None),
            ("patch", "", {"fee_per_m3": 1}),
            ("patch", f"/haulers/{self.hauler.pk}", {"action": "remove"}),
        ):
            with self.subTest(method=method, path=path):
                self.assertEqual(
                    self.manage(method, path, data, self.pilot).status_code,
                    403,
                )

    def test_the_check_shows_who_they_are(self):
        self.make_run(approved=False)
        view = self.manage().json()
        self.assertEqual(view["haulers"], [])
        check = view["checks"][0]
        self.assertEqual(check["character_name"], "Sigrun Dahl")
        self.assertEqual(check["capitals"], ["Chimera"])
        self.assertEqual((check["fleets"], check["delivered"]), (0, 0))

    def test_approve_opens_the_run_with_the_limit(self):
        self.make_run(approved=False)
        self.assertEqual(self.decide("approve").status_code, 400)
        view = self.decide("approve", limit=MILLION).json()
        self.assertEqual(view["checks"], [])
        self.assertEqual(view["haulers"][0]["limit"], MILLION)
        self.assertEqual(ShipRun.objects.get().status, "open")
        self.assertEqual(
            self.told(self.hauler), ["Your offer to haul is approved"]
        )
        self.assertEqual(
            self.decide("approve", limit=MILLION).status_code, 400
        )
        fields = set(FreightChangeLog.objects.values_list("field", flat=True))
        self.assertEqual(fields, {"hauler_status", "hauler_limit"})

    def test_decline_ends_the_offer(self):
        self.make_run(approved=False)
        self.assertEqual(self.decide("decline").status_code, 200)
        self.assertEqual(ShipRun.objects.get().status, "cancelled")
        self.assertEqual(ShipHauler.objects.get().status, "declined")

    def test_the_default_limit_follows_the_setting(self):
        self.make_run()
        self.decide("limit", limit=2_000_000_000)
        self.manage("patch", "", {"hauler_limit": 3_000_000_000})
        self.assertEqual(
            self.manage().json()["haulers"][0]["limit"], 3_000_000_000
        )

    def test_remove_with_ships_on_board_follows_them_home(self):
        run = self.make_run()
        self.book(run, (1,))
        ShipBooking.objects.update(status=Status.ON_BOARD)
        self.book(run, (2,))
        [row] = self.decide("remove").json()["haulers"]
        self.assertTrue(row["removed"])
        self.assertEqual(row["on_board"][0]["ships"], ["Typhoon"])
        run.refresh_from_db()
        self.assertEqual(run.status, "closed")
        self.assertEqual(
            sorted(ShipBooking.objects.values_list("status", flat=True)),
            ["cancelled", "on_board"],
        )
        self.assertEqual(self.call("get", "", self.pilot).json()["runs"], [])

    def test_a_manager_ends_a_stuck_haul(self):
        run = self.make_run()
        self.book(run)
        booking = ShipBooking.objects.get()
        path = f"/bookings/{booking.pk}/end"
        self.assertEqual(self.manage("post", path).status_code, 400)
        ShipBooking.objects.update(
            status=Status.ON_BOARD, accepted_at=timezone.now()
        )
        for user in (self.pilot, self.hauler):
            response = self.manage("post", path, user=user)
            self.assertEqual(response.status_code, 403)
        view = self.manage("post", path).json()
        self.assertEqual(view["on_the_way"], 0)
        self.assertEqual(view["haulers"][0]["on_board"], [])
        self.assertEqual(FreightChangeLog.objects.count(), 1)
        self.assertIn("Your haul was ended", self.told(self.pilot))

    def test_a_hauler_off_the_list_takes_no_bookings(self):
        run = self.make_run()
        self.take_off_the_list(self.hauler)
        self.assertEqual(self.call("get", "", self.pilot).json()["runs"], [])
        self.assertEqual(self.book(run).status_code, 400)

    def test_queries_do_not_grow_with_haulers(self):
        self.make_run()
        self.manage()
        with CaptureQueriesContext(connection) as one:
            self.manage()
        for index in range(3):
            pilot = self.make_pilot(f"Hauler {index}", 700 + index)
            run = self.make_run(pilot)
            ShipBooking.objects.create(
                run=run,
                pilot=self.pilot,
                character=self.pilot.evecharacter_set.first(),
                status=Status.ON_BOARD,
                fee=1,
                value=1,
                m3=1,
            )
        with self.assertNumQueries(len(one) + 1):  # the ships on board
            self.manage()

    def test_remove_without_ships_cancels_the_run(self):
        self.make_run()
        self.decide("remove")
        self.assertEqual(ShipRun.objects.get().status, "cancelled")

    def test_settings_are_logged(self):
        view = self.manage(
            "patch", "", {"fee_per_m3": 60, "deliver_days": 3}
        ).json()
        self.assertEqual(view["settings"]["fee_per_m3"], 60)
        row = FreightChangeLog.objects.get()
        self.assertEqual(
            (row.field, row.old_value, row.new_value),
            ("ships_fee_per_m3", "50", "60"),
        )
        self.assertEqual(
            self.manage("patch", "", {"deliver_days": 0}).status_code, 422
        )

    def test_a_late_hauler_comes_first(self):
        self.make_run(leaves_on=rules.today() - timedelta(days=5))
        run = ShipRun.objects.get()
        ShipBooking.objects.create(
            run=run,
            pilot=self.pilot,
            character=self.pilot.evecharacter_set.first(),
            status=Status.ON_BOARD,
            fee=1,
            value=5,
            m3=1,
        )
        self.make_run(self.make_pilot("Aaron", 203))
        view = self.manage().json()
        self.assertEqual(view["on_the_way"], 5)
        self.assertEqual(
            [(h["character_name"], h["days_late"]) for h in view["haulers"]][
                0
            ][1],
            2,
        )
