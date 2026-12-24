"""Sourcing: recommending, posting, claiming and following claims (#3889)."""

from datetime import datetime, timedelta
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
    ORDERS,
    SECTIONS_BY_NAME,
    SHIP_HAUL_INTERVAL,
    SOURCING_ORDERS_INTERVAL,
    SOURCING_WALLET_INTERVAL,
    WALLET,
    load_audiences,
)
from eveonline.models import (
    EveCharacter,
    EveCharacterContract,
    EveCharacterContractItem,
    EveCharacterMarketOrder,
    EveCharacterSyncState,
    EveCharacterWalletTransaction,
    EveLocation,
    EvePlayer,
)
from eveonline.tasks.character_sync import plan_tick
from market.models import (
    EveMarketItemHistory,
    EveMarketItemLocationPrice,
    FittingBuyOrder,
    FittingBuyOrderItem,
    SourcingClaim,
    SourcingDelivery,
    SourcingItem,
    SourcingPosting,
    SourcingSettings,
)
from market.sourcing import service
from market.sourcing.follow import follow_claims
from market.sourcing.recommend import RECOMMENDATIONS
from notifications.models import NotificationDelivery

BASE = "/api/market/sourcing"
FORGE, JITA, AMARR = 10000002, 60003760, 60008494
MEMBRANE, HARDENER, CHEAP, OTHER = 501, 502, 503, 504
MILLION = 1_000_000
Status = SourcingClaim.Status
Problem = SourcingClaim.Problem


class SourcingBase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        cache.clear()
        patcher = patch(
            "market.sourcing.service.has_scopes", return_value=True
        )
        self.has_scopes = patcher.start()
        self.addCleanup(patcher.stop)
        for signal, uid, sender in (
            (signals.post_save, "group_post_save", Group),
            (signals.m2m_changed, "user_group_changed", User.groups.through),
        ):
            signal.disconnect(sender=sender, dispatch_uid=uid)
        EveCategory.objects.create(id=7, name="Module", published=True)
        EveGroup.objects.create(
            id=55, name="Armor", eve_category_id=7, published=True
        )
        self.jita = EveLocation.objects.create(
            location_id=JITA,
            location_name="Jita IV - Moon 4",
            short_name="Jita",
            solar_system_id=30000142,
            solar_system_name="Jita",
            region_id=FORGE,
            price_baseline=True,
        )
        for type_id, name, buy, sell in (
            (MEMBRANE, "Centum Membrane", 36, 40),
            (HARDENER, "Fleet Hardener", 18, 22),
            (CHEAP, "Tight Spread", 100, 104),
            (OTHER, "Something Else", 1, 2),
        ):
            EveType.objects.create(
                id=type_id, name=name, eve_group_id=55, published=True
            )
            self.price(type_id, buy * MILLION, sell * MILLION)
            self.history(type_id, (buy + sell) * MILLION)
        self.manager = self.make_pilot("Mirre Tash", 101)
        self.manager.is_superuser = True
        self.manager.save()
        # Signed in, in no corporation of ours and with no affiliation.
        self.pilot = self.make_pilot("Kaelen Voss", 201)
        self.other = self.make_pilot("Dessa Vorn", 301)

    def price(self, type_id, buy, sell):
        EveMarketItemLocationPrice.objects.update_or_create(
            location=self.jita,
            item_id=type_id,
            defaults={
                "buy_price": buy,
                "sell_price": sell,
                "split_price": (buy + sell) / 2,
            },
        )

    def history(self, type_id, average, days=60):
        today = timezone.now().date()
        EveMarketItemHistory.objects.filter(item_id=type_id).delete()
        EveMarketItemHistory.objects.bulk_create(
            EveMarketItemHistory(
                region_id=FORGE,
                item_id=type_id,
                date=today - timedelta(days=ago),
                average=average,
                highest=average,
                lowest=average,
                order_count=1,
                volume=10,
            )
            for ago in range(days)
        )

    def make_pilot(self, name, character_id):
        user = User.objects.create(username=name)
        character = EveCharacter.objects.create(
            character_id=character_id, character_name=name, user=user
        )
        EvePlayer.objects.update_or_create(
            user=user,
            defaults={"primary_character": character, "nickname": name},
        )
        return user

    def call(self, method, user, path="", body=None, status=200):
        extra = {"data": body} if body is not None else {}
        with self.captureOnCommitCallbacks(execute=True):
            response = getattr(self.client, method)(
                f"{BASE}{path}",
                content_type="application/json",
                **(auth_headers(user) if user else {}),
                **extra,
            )
        self.assertEqual(status, response.status_code, response.content)
        return response.json()

    def past_order(self, days_ago, items, swapped=None):
        """``items``: {type_id: (quantity, what one cost)}."""
        order = FittingBuyOrder.objects.create(
            owner=self.manager,
            created_at=timezone.now() - timedelta(days=days_ago),
            shopping_allocations=swapped or {},
        )
        for type_id, (quantity, price) in items.items():
            FittingBuyOrderItem.objects.create(
                order=order,
                eve_type_id=type_id,
                buy_qty=quantity,
                unit_price=price,
            )
        return order

    def spiking(self):
        """Two orders that paid far over the 76M average for a membrane."""
        for days_ago in (5, 28):
            self.past_order(days_ago, {MEMBRANE: (15, 100 * MILLION)})
        cache.clear()

    def post(self, quantity=30, status=200):
        if not FittingBuyOrder.objects.exists():
            self.spiking()
        return self.call(
            "post",
            self.manager,
            "/postings",
            {"items": [{"type_id": MEMBRANE, "quantity": quantity}]},
            status,
        )

    def claim(self, quantity=10, user=None, price=1, status=200, item=None):
        item = item or SourcingItem.objects.latest("pk")
        return self.call(
            "post",
            user or self.pilot,
            f"/items/{item.pk}/claims",
            {"quantity": quantity, "price": price},
            status,
        )

    def claimed(self, quantity=10) -> SourcingClaim:
        self.post()
        self.claim(quantity)
        return SourcingClaim.objects.latest("pk")

    def move(self, claim, **days_ago):
        """Put a claim's dates that many days before now."""
        now = timezone.now()
        SourcingClaim.objects.filter(pk=claim.pk).update(
            **{name: now - timedelta(days=d) for name, d in days_ago.items()}
        )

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
                "price": 380 * MILLION,
                "date_issued": timezone.now(),
                "date_expired": timezone.now() + timedelta(days=14),
                "start_location_id": JITA,
                "items_fetched_at": timezone.now(),
                **fields,
            },
        )
        rows = [(k, v, True) for k, v in (contents or {MEMBRANE: 10}).items()]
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

    def buy_order(self, character_id=201, **fields):
        return EveCharacterMarketOrder.objects.create(
            character=EveCharacter.objects.get(character_id=character_id),
            **{
                "order_id": 1,
                "type_id": MEMBRANE,
                "region_id": FORGE,
                "location_id": JITA,
                "range": "station",
                "is_buy_order": True,
                "price": 36 * MILLION,
                "volume_total": 10,
                "volume_remain": 10,
                "issued": timezone.now(),
                "duration": 90,
                "state": "open",
                **fields,
            },
        )

    def synced(self, section, character_id=201, ago=timedelta()):
        character = EveCharacter.objects.get(character_id=character_id)
        EveCharacterSyncState.objects.update_or_create(
            character=character,
            section=section,
            defaults={
                "synced_at": timezone.now() - ago,
                "next_due_at": timezone.now() + timedelta(days=1),
            },
        )

    def all_synced(self):
        for section in (ORDERS, WALLET):
            self.synced(section)
        for section in (CONTRACTS, CONTRACT_ITEMS):
            self.synced(section, 101)

    def told(self, user) -> list[str]:
        return list(
            NotificationDelivery.objects.filter(
                user=user,
                notification_type="market.sourcing",
                channel="discord",
            )
            .order_by("pk")
            .values_list("payload__title", flat=True)
        )


class RecommendTestCase(SourcingBase):
    def recommended(self):
        cache.clear()
        rows = self.call("get", self.manager)["manage"]["recommended"]
        return {row["type_id"]: row for row in rows}

    def test_a_part_that_spiked_twice_with_two_weeks_worth(self):
        self.spiking()
        row = self.recommended()[MEMBRANE]
        self.assertEqual(
            (2, 2, 0), (row["used"], row["spiked"], row["substituted"])
        )
        # 30 bought in 28 days.
        self.assertEqual(15, row["quantity"])
        self.assertEqual(38 * MILLION, row["pay"])
        self.assertEqual((100 - 38) * MILLION * 15, row["save"])

    def test_one_spike_or_a_small_one_isnt_enough(self):
        self.past_order(5, {MEMBRANE: (15, 100 * MILLION)})
        self.past_order(20, {MEMBRANE: (15, 80 * MILLION)})
        # Over 20%, but 9M in total.
        self.history(OTHER, MILLION)
        for days_ago in (6, 7):
            self.past_order(days_ago, {OTHER: (1, 10 * MILLION)})
        self.assertEqual({}, self.recommended())

    def test_a_part_substituted_twice(self):
        for days_ago in (5, 10):
            self.past_order(
                days_ago,
                {HARDENER: (10, 20 * MILLION), MEMBRANE: (10, 38 * MILLION)},
                swapped={
                    str(HARDENER): [{"type_id": OTHER, "qty": 4}],
                    str(MEMBRANE): [{"type_id": MEMBRANE, "qty": 10}],
                },
            )
        rows = self.recommended()
        self.assertEqual({HARDENER}, set(rows))
        self.assertEqual(2, rows[HARDENER]["substituted"])

    def test_leaves_out_a_tight_spread(self):
        self.history(CHEAP, 105 * MILLION)
        for days_ago in (5, 10):
            self.past_order(days_ago, {CHEAP: (15, 300 * MILLION)})
        self.assertEqual({}, self.recommended())
        SourcingSettings.objects.create(minimum_spread_pct=2)
        self.assertEqual({CHEAP}, set(self.recommended()))

    def test_never_pays_above_the_usual_price(self):
        self.spiking()
        self.history(MEMBRANE, 37 * MILLION)
        self.assertEqual(37 * MILLION, self.recommended()[MEMBRANE]["pay"])

    def test_leaves_out_what_no_pilot_can_profit_from(self):
        self.spiking()
        self.history(MEMBRANE, 36 * MILLION)
        self.assertEqual({}, self.recommended())

    def test_no_past_orders_and_a_type_without_a_price(self):
        self.assertEqual({}, self.recommended())
        self.spiking()
        EveMarketItemLocationPrice.objects.update(buy_price=None)
        self.assertEqual({}, self.recommended())

    def test_a_posted_item_isnt_recommended_again(self):
        self.post()
        self.assertEqual({}, self.recommended())


class PostTestCase(SourcingBase):
    def test_only_the_market_team_posts_and_sees_who_claimed(self):
        self.spiking()
        body = {"items": [{"type_id": MEMBRANE, "quantity": 5}]}
        self.call("post", self.pilot, "/postings", body, status=403)
        self.assertFalse(SourcingPosting.objects.exists())
        self.assertIsNone(self.call("get", self.pilot)["manage"])

    def test_posting_shows_the_item_to_any_signed_in_pilot(self):
        self.post(30)
        self.call("get", None, status=401)
        row = self.call("get", self.pilot)["needed"][0]
        self.assertEqual((30, 38 * MILLION), (row["quantity"], row["pay"]))
        # 38M less 36M and its 1.5% fee.
        self.assertEqual(1_460_000, row["make"])
        # Whoever posted it doesn't source it.
        self.assertEqual([], self.call("get", self.manager)["needed"])

    def test_postings_cant_promise_more_than_the_limit(self):
        SourcingSettings.objects.create(pk=1, promised_limit=1000 * MILLION)
        self.post(27, status=400)
        self.post(26)
        self.assertEqual(
            12 * MILLION, self.call("get", self.manager)["manage"]["room_isk"]
        )
        # What is posted already counts.
        for days_ago in (5, 10):
            self.past_order(days_ago, {HARDENER: (15, 90 * MILLION)})
        RECOMMENDATIONS.store(
            [
                {
                    "type_id": HARDENER,
                    "used": 2,
                    "spiked": 2,
                    "substituted": 0,
                    "quantity": 1,
                    "paid": 90 * MILLION,
                }
            ]
        )
        body = {"items": [{"type_id": HARDENER, "quantity": 1}]}
        self.call("post", self.manager, "/postings", body, status=400)

    def test_posting_waits_for_the_recommendations(self):
        self.spiking()
        with patch(
            "market.sourcing.service.recommendations", return_value=None
        ):
            data = self.post(status=400)
        self.assertIn("Try again in a minute", data["detail"])

    def test_only_recommended_items_and_a_payer_with_contract_access(self):
        self.spiking()
        body = {"items": [{"type_id": OTHER, "quantity": 5}]}
        self.call("post", self.manager, "/postings", body, status=400)
        self.has_scopes.return_value = False
        self.post(status=400)
        self.assertFalse(SourcingPosting.objects.exists())


class QueryCountTestCase(SourcingBase):
    def queries(self) -> int:
        with CaptureQueriesContext(connection) as captured:
            self.call("get", self.manager)
        with CaptureQueriesContext(connection) as pilots:
            self.call("get", self.pilot)
        return len(captured) + len(pilots)

    def test_more_items_and_claims_take_no_more_queries(self):
        self.claimed(1)
        self.call("get", self.manager)
        before = self.queries()
        posting = SourcingPosting.objects.get()
        for type_id in (HARDENER, OTHER, CHEAP):
            item = SourcingItem.objects.create(
                posting=posting,
                eve_type_id=type_id,
                quantity=9,
                max_price=MILLION,
            )
            self.claim(2, item=item)
            self.claim(2, self.other, item=item)
        self.assertEqual(before, self.queries())


class ClaimTestCase(SourcingBase):
    def test_claiming_part_leaves_the_rest_for_others(self):
        claim = self.claimed(10)
        self.assertEqual(38 * MILLION, claim.unit_price)
        self.assertEqual(timedelta(days=3), claim.start_by - claim.claimed_at)
        mine = self.call("get", self.pilot)["mine"][0]
        self.assertEqual(
            ("waiting", "Mirre Tash"), (mine["stage"], mine["contract_to"])
        )
        self.assertEqual([], self.call("get", self.pilot)["needed"])
        self.assertEqual(
            20, self.call("get", self.other)["needed"][0]["quantity"]
        )
        self.claim(21, self.other, status=400)
        self.claim(20, self.other)
        self.assertEqual([], self.call("get", self.other)["needed"])
        posted = self.call("get", self.manager)["manage"]["posted"][0]
        self.assertEqual(30, posted["claimed"])
        self.assertEqual(2, len(posted["claims"]))

    def test_needs_access_to_orders_wallet_and_contracts(self):
        self.post()
        for missing in (ORDERS, WALLET, CONTRACTS):
            with self.subTest(missing=missing):
                self.has_scopes.side_effect = (
                    lambda _, section, gone=missing: section.name != gone
                )
                self.assertFalse(self.call("get", self.pilot)["has_access"])
                self.claim(status=400)
        self.assertFalse(SourcingClaim.objects.exists())

    def test_a_pilots_limit_counts_what_isnt_paid(self):
        SourcingSettings.objects.create(pk=1, pilot_limit=380 * MILLION)
        self.post()
        self.claim(11, status=400)
        self.claim(10)
        self.assertEqual(0, self.call("get", self.pilot)["room_isk"])

    def test_the_price_is_todays_and_never_above_the_posted_one(self):
        self.post()
        self.price(MEMBRANE, 50 * MILLION, 60 * MILLION)
        self.claim(1)
        self.assertEqual(38 * MILLION, SourcingClaim.objects.get().unit_price)
        self.price(MEMBRANE, 30 * MILLION, 34 * MILLION)
        self.claim(1, self.other, price=38 * MILLION, status=400)
        self.claim(1, self.other, price=32 * MILLION)
        self.assertEqual(
            32 * MILLION, SourcingClaim.objects.latest("pk").unit_price
        )

    def test_one_claim_an_item_and_not_your_own_posting(self):
        self.claimed(5)
        self.claim(5, status=400)
        self.claim(5, self.manager, status=400)

    def test_no_claims_when_too_late_to_start_or_closed(self):
        self.post()
        soon = timezone.now() + timedelta(days=2)
        SourcingPosting.objects.update(due_at=soon)
        self.assertEqual([], self.call("get", self.pilot)["needed"])
        self.claim(status=400)
        SourcingPosting.objects.update(
            due_at=timezone.now() + timedelta(days=9),
            closed_at=timezone.now(),
        )
        self.claim(status=400)

    def test_the_limits_count_agreed_prices_not_a_dear_contract(self):
        claim = self.claimed(10)
        self.contract(
            contents={MEMBRANE: 1}, price=3000 * MILLION, status="finished"
        )
        follow_claims()
        self.assertEqual(9 * 38 * MILLION, service.unpaid_isk(self.pilot))
        self.assertEqual(29 * 38 * MILLION, service.promised_isk())
        # Closed or past due, the claim still stands.
        SourcingPosting.objects.update(closed_at=timezone.now())
        self.assertEqual(9 * 38 * MILLION, service.promised_isk())
        SourcingPosting.objects.update(
            closed_at=None, due_at=timezone.now() - timedelta(days=1)
        )
        self.assertEqual(9 * 38 * MILLION, service.promised_isk())
        self.assertEqual(1, service.delivered(claim))

    def test_a_pilot_we_never_read_orders_of_is_queued(self):
        self.synced("assets")
        self.claimed()
        pilot = EveCharacter.objects.get(character_id=201)
        due = EveCharacterSyncState.objects.filter(
            character=pilot, next_due_at__lte=timezone.now()
        ).values_list("section", flat=True)
        self.assertEqual({ORDERS, WALLET}, set(due))
        self.assertIn(201, plan_tick(load_audiences()).character_ids)

    def test_giving_back_doesnt_start_the_days_over(self):
        claim = self.claimed()
        self.move(claim, claimed_at=2, start_by=-1)
        self.call("delete", self.other, f"/claims/{claim.pk}", status=400)
        data = self.call("delete", self.pilot, f"/claims/{claim.pk}")
        self.assertEqual([], data["mine"])
        self.assertEqual(30, data["needed"][0]["quantity"])
        # The dialog shows the date the claim would really get.
        self.assertLess(
            datetime.fromisoformat(data["needed"][0]["start_by"]),
            timezone.now() + timedelta(days=1, minutes=1),
        )
        self.claim()
        again = SourcingClaim.objects.latest("pk")
        self.assertLess(
            again.start_by, timezone.now() + timedelta(days=1, minutes=1)
        )


class FollowTestCase(SourcingBase):
    def status(self, claim):
        claim.refresh_from_db()
        return claim.status

    def test_ends_without_a_buy_order_and_others_can_claim(self):
        claim = self.claimed(26)
        self.move(claim, claimed_at=4, start_by=0.1)
        self.all_synced()
        follow_claims()
        self.assertEqual(Status.NOT_STARTED, self.status(claim))
        self.assertEqual(["Your claim ended"], self.told(self.pilot))
        self.assertEqual(
            30, self.call("get", self.other)["needed"][0]["quantity"]
        )
        self.assertEqual([], self.call("get", self.pilot)["needed"])
        self.claim(status=400)

    def test_waits_for_a_fresh_look_at_the_orders_a_day_at_most(self):
        claim = self.claimed()
        self.move(claim, claimed_at=4, start_by=0.5)
        self.synced(ORDERS, ago=timedelta(days=1))
        follow_claims()
        self.assertEqual(Status.ACTIVE, self.status(claim))
        self.move(claim, start_by=1.1)
        follow_claims()
        self.assertEqual(Status.NOT_STARTED, self.status(claim))

    def test_a_buy_order_on_an_alt_starts_the_claim(self):
        claim = self.claimed()
        EveCharacter.objects.create(
            character_id=202, character_name="Alt", user=self.pilot
        )
        self.buy_order(202)
        self.move(claim, claimed_at=4, start_by=2)
        follow_claims()
        self.assertEqual(Status.ACTIVE, self.status(claim))
        self.assertEqual(
            "buying", self.call("get", self.pilot)["mine"][0]["stage"]
        )

    def test_a_purchase_starts_the_claim(self):
        claim = self.claimed()
        EveCharacterWalletTransaction.objects.create(
            character=EveCharacter.objects.get(character_id=201),
            transaction_id=1,
            date=timezone.now(),
            type_id=MEMBRANE,
            quantity=1,
            unit_price=40 * MILLION,
            client_id=1,
            location_id=JITA,
            is_buy=True,
            is_personal=True,
            journal_ref_id=1,
        )
        follow_claims()
        claim.refresh_from_db()
        self.assertIsNotNone(claim.started_at)

    def test_what_doesnt_start_a_claim(self):
        claim = self.claimed()
        for pk, fields in enumerate(
            (
                {"is_buy_order": False},
                {"type_id": OTHER},
                {"region_id": 10000043},
                {"state": "cancelled"},
                {"character_id": 301},
            )
        ):
            self.buy_order(order_id=pk, **fields)
        follow_claims()
        claim.refresh_from_db()
        self.assertIsNone(claim.started_at)

    def test_a_contract_is_received_then_paid(self):
        claim = self.claimed()
        contract = self.contract()
        follow_claims()
        self.assertEqual(Status.ACTIVE, self.status(claim))
        mine = self.call("get", self.pilot)["mine"][0]
        self.assertEqual(
            ("contract_up", 10, False),
            (mine["stage"], mine["delivered"], mine["can_give_back"]),
        )
        self.call("delete", self.pilot, f"/claims/{claim.pk}", status=400)
        contract.status = "finished"
        contract.save()
        follow_claims()
        self.assertEqual(Status.DONE, self.status(claim))
        self.assertEqual(1, SourcingDelivery.objects.count())
        self.assertEqual(
            1000 * MILLION, self.call("get", self.pilot)["room_isk"]
        )

    def test_a_part_delivered_is_bought_and_the_rest_goes_back(self):
        claim = self.claimed()
        contract = self.contract(contents={MEMBRANE: 4}, price=100 * MILLION)
        follow_claims()
        self.move(claim, claimed_at=15, start_by=12, due_at=2)
        follow_claims()
        self.assertEqual(Status.ACTIVE, self.status(claim))
        self.assertEqual(4, claim.quantity)
        self.assertIn("Part of your claim ended", self.told(self.pilot))
        contract.status = "finished"
        contract.save()
        follow_claims()
        self.assertEqual(Status.DONE, self.status(claim))

    def test_not_delivered_in_time_ends_once_our_contracts_are_read(self):
        claim = self.claimed()
        self.buy_order()
        follow_claims()
        self.move(claim, claimed_at=14, start_by=11, due_at=0.1)
        follow_claims()
        self.assertEqual(Status.ACTIVE, self.status(claim))
        self.synced(CONTRACT_ITEMS, 101)
        follow_claims()
        self.assertEqual(Status.ACTIVE, self.status(claim))
        self.synced(CONTRACTS, 101)
        follow_claims()
        self.assertEqual(Status.LATE, self.status(claim))

    def test_a_wrong_contract_is_told_once_and_not_counted(self):
        claim = self.claimed()
        cases = {
            Problem.PRICE: {"price": 380 * MILLION + 1},
            Problem.PLACE: {"start_location_id": AMARR},
            Problem.AMOUNT: {"contents": {MEMBRANE: 11}},
            Problem.MIXED: {"contents": {MEMBRANE: 10, OTHER: 1}},
            Problem.WANTS: {"wants": {OTHER: 1}},
        }
        for pk, (problem, fields) in enumerate(cases.items(), start=1):
            with self.subTest(problem=problem):
                contract = self.contract(pk, **fields)
                follow_claims()
                follow_claims()
                claim.refresh_from_db()
                self.assertEqual(problem, claim.problem)
                self.assertEqual(pk, len(self.told(self.pilot)))
                contract.status = "deleted"
                contract.save()
        self.assertFalse(SourcingDelivery.objects.exists())
        follow_claims()
        claim.refresh_from_db()
        self.assertEqual("", claim.problem)

    def test_a_contract_that_falls_through_is_uncounted(self):
        claim = self.claimed()
        contract = self.contract()
        follow_claims()
        contract.status = "deleted"
        contract.save()
        follow_claims()
        self.assertEqual(Status.ACTIVE, self.status(claim))
        self.assertFalse(SourcingDelivery.objects.exists())

    def test_someone_elses_or_an_older_contract_doesnt_count(self):
        self.claimed()
        self.contract(1, issuer_id=301)
        self.contract(2, date_issued=timezone.now() - timedelta(days=1))
        self.contract(3, items_fetched_at=None)
        follow_claims()
        self.assertFalse(SourcingDelivery.objects.exists())

    def test_a_purchase_read_late_still_counts(self):
        claim = self.claimed()
        self.move(claim, claimed_at=4, start_by=0.2)
        self.all_synced()
        self.synced(WALLET, ago=timedelta(hours=5))
        follow_claims()
        self.assertEqual(Status.ACTIVE, self.status(claim))

    def test_a_contract_that_isnt_right_or_read_yet_starts_the_claim(self):
        claim = self.claimed()
        self.move(claim, claimed_at=4, start_by=0.2)
        self.all_synced()
        contract = self.contract(
            price=381 * MILLION, items_fetched_at=None, contents={OTHER: 1}
        )
        follow_claims()
        self.assertEqual(Status.ACTIVE, self.status(claim))
        contract.items.update(type_id=MEMBRANE)
        contract.items_fetched_at = timezone.now()
        contract.save()
        follow_claims()
        claim.refresh_from_db()
        self.assertEqual(Status.ACTIVE, claim.status)
        self.assertIsNotNone(claim.started_at)

    def test_an_order_left_behind_by_a_lost_character_doesnt_count(self):
        order = self.buy_order()
        claim = self.claimed()
        EveCharacterMarketOrder.objects.filter(pk=order.pk).update(
            updated_at=timezone.now() - timedelta(days=9)
        )
        follow_claims()
        claim.refresh_from_db()
        self.assertIsNone(claim.started_at)

    def test_a_contract_we_let_expire_can_be_sent_again(self):
        claim = self.claimed()
        contract = self.contract()
        follow_claims()
        self.move(claim, claimed_at=15, start_by=12, due_at=1.5)
        contract.date_expired = timezone.now() - timedelta(hours=2)
        contract.save()
        # Maybe accepted just before: wait for a fresh look.
        follow_claims()
        self.assertEqual(1, SourcingDelivery.objects.count())
        self.all_synced()
        follow_claims()
        self.assertEqual(Status.ACTIVE, self.status(claim))
        self.assertFalse(SourcingDelivery.objects.exists())
        self.assertGreater(claim.due_at, timezone.now() + timedelta(days=2))
        self.assertIn("Please send your contract again", self.told(self.pilot))

    def test_one_accepted_contract_can_fill_two_claims(self):
        self.claimed()
        item = SourcingItem.objects.create(
            posting=SourcingPosting.objects.get(),
            eve_type_id=HARDENER,
            quantity=5,
            max_price=20 * MILLION,
        )
        self.claim(5, item=item)
        self.contract(contents={MEMBRANE: 10, HARDENER: 5}, status="finished")
        follow_claims()
        self.assertEqual(
            [Status.DONE, Status.DONE],
            list(SourcingClaim.objects.values_list("status", flat=True)),
        )

    def test_a_claim_with_a_contract_up_ends_after_the_pilot_left(self):
        claim = self.claimed()
        contract = self.contract(contents={MEMBRANE: 4}, price=MILLION)
        follow_claims()
        self.pilot.delete()
        follow_claims()
        self.assertEqual(Status.ACTIVE, self.status(claim))
        self.assertEqual(4, claim.quantity)
        contract.status = "finished"
        contract.save()
        follow_claims()
        self.assertEqual(Status.DONE, self.status(claim))

    def test_one_failing_claim_doesnt_stop_the_others(self):
        self.claimed()
        self.claim(10, self.other)
        SourcingClaim.objects.update(
            start_by=timezone.now() - timedelta(days=2)
        )
        with patch(
            "market.sourcing.follow._settle",
            side_effect=[RuntimeError("broken"), False],
        ):
            with self.assertLogs("market.sourcing.follow", "ERROR"):
                follow_claims()
        self.assertEqual(
            Status.NOT_STARTED, SourcingClaim.objects.latest("pk").status
        )

    def test_reminds_once_before_each_date(self):
        claim = self.claimed()
        follow_claims()
        self.assertEqual([], self.told(self.pilot))
        self.move(claim, start_by=-0.9)
        follow_claims()
        follow_claims()
        self.assertEqual(1, len(self.told(self.pilot)))
        self.buy_order()
        self.move(claim, due_at=-1.9)
        follow_claims()
        follow_claims()
        titles = self.told(self.pilot)
        self.assertEqual(2, len(titles))
        self.assertIn("Put your buy order up", titles[0])
        self.assertIn("Contract your items", titles[1])

    def test_whoever_pays_left(self):
        claim = self.claimed()
        self.manager.delete()
        EveCharacter.objects.filter(character_id=101).delete()
        follow_claims()
        self.assertEqual(Status.STOPPED, self.status(claim))

    def test_reads_the_pilots_orders_only_until_they_start(self):
        self.claimed()
        pilot = EveCharacter.objects.get(character_id=201).pk
        payer = EveCharacter.objects.get(character_id=101).pk
        audiences = load_audiences()
        for name, interval in (
            (ORDERS, SOURCING_ORDERS_INTERVAL),
            (WALLET, SOURCING_WALLET_INTERVAL),
        ):
            self.assertTrue(audiences.in_scope(name, pilot))
            self.assertEqual(
                interval, audiences.interval(SECTIONS_BY_NAME[name], pilot)
            )
        self.assertIn(pilot, audiences.eligible())
        self.assertFalse(audiences.in_scope(CONTRACTS, pilot))
        self.assertEqual(
            SHIP_HAUL_INTERVAL,
            audiences.interval(SECTIONS_BY_NAME[CONTRACT_ITEMS], payer),
        )
        self.buy_order()
        follow_claims()
        self.assertNotIn(pilot, load_audiences().eligible())
