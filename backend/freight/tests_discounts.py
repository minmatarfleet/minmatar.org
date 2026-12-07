"""Freight discount codes (#3478): the quote, the editor, the usage log and
the contracts that carry a code."""

from datetime import timedelta
from importlib import import_module
from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.core.cache import cache
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.testing import auth_headers
from audit.models import AuditEntry
from freight.helpers.contract_kind import contract_kind, kind_context
from freight.helpers.discount_rate_limit import CODE_BURST, LOG_BURST
from freight.helpers.freeform import ALL_ROUTES, QuoteOptions, quote
from freight.helpers.pricing import millions_to_isk
from freight.helpers.reward_check import (
    CORRECT,
    UNDERPAID,
    check_new_contracts,
    verdict,
)
from freight.models import (
    EveFreightRoute,
    FreightContract,
    FreightDiscountCode,
    FreightDiscountCodeEvent,
    FreightDiscountQuote,
    FreightServiceCorporation,
)
from freight.tests_freeform import B
from freight.tests_reward_check import RATTINI, RewardCheckBase

CODES = "/api/freight/manage/discount-codes"
QUOTE = "/api/freight/quote"
USE = "/api/freight/discount-quotes"


class DiscountBase(RewardCheckBase):
    def setUp(self):
        super().setUp()
        # The rate limits live in the cache, which outlasts a test.
        cache.clear()
        self.client = Client()
        self.today = timezone.now().date()
        self.manager = User.objects.create(username="freight_manager")
        self.manager.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="freight",
                codename="change_evefreightroute",
            )
        )
        self.member = User.objects.create(username="someone")
        self.route = EveFreightRoute.objects.create(
            origin_location=self.huola,
            destination_location=self.assah,
            isk_per_m3=500,
            collateral_modifier=0.01,
        )

    def code(self, code="WINTER20", *, percent=20, routes=(), **kw):
        row = FreightDiscountCode.objects.create(
            code=code,
            percent=percent,
            last_day=kw.pop("last_day", self.today + timedelta(days=30)),
            all_routes=not routes,
            created_by=self.manager,
            **kw,
        )
        row.routes.set(routes)
        # Made well before any contract in these tests was issued.
        FreightDiscountCode.objects.filter(pk=row.pk).update(
            created_at=self.now - timedelta(days=10)
        )
        row.refresh_from_db()
        return row

    def quoted(self, code, *, start=None, end=None, user=None, **params):
        response = self.client.get(
            QUOTE,
            {
                "origin_location_id": (start or self.huola).location_id,
                "destination_location_id": (end or self.assah).location_id,
                "m3": 100_000,
                "collateral": B,
                "discount_code": code,
                **params,
            },
            **(auth_headers(user) if user else {}),
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def call(self, method, path="", user=None, data=None):
        kwargs = auth_headers(user or self.manager)
        if data is not None:
            kwargs["data"] = data
            kwargs["content_type"] = "application/json"
        return getattr(self.client, method)(f"{CODES}{path}", **kwargs)


class QuoteDiscountTests(DiscountBase):
    def test_comes_off_the_whole_reward(self):
        self.code()
        full = self.quoted("", express=True)
        less = self.quoted("winter20", express=True)
        off = full["reward"] * 20 // 100
        self.assertEqual(less["reward"], full["reward"] - off)
        self.assertGreater(full["breakdown"]["express"], 0)
        self.assertGreater(full["breakdown"]["collateral"], 0)
        self.assertEqual(
            less["discount"],
            {
                "code": "WINTER20",
                "error": "",
                "percent": 20,
                "amount": off,
                "last_day": str(self.today + timedelta(days=30)),
            },
        )
        self.assertEqual(less["contract_title"], "EXPRESS WINTER20")
        self.assertIsNone(full["discount"])

    def refused(self, text, error, **kw):
        full = self.quoted("", **kw)
        result = self.quoted(text, **kw)
        self.assertEqual(result["discount"]["error"], error)
        self.assertEqual(result["discount"]["percent"], 0)
        self.assertEqual(result["discount"]["amount"], 0)
        self.assertEqual(result["reward"], full["reward"])
        self.assertEqual(result["contract_title"], full["contract_title"])
        return result

    def test_unknown_code(self):
        self.refused("NOPE", "unknown")

    def test_switched_off(self):
        self.code(active=False)
        self.refused("WINTER20", "disabled")

    def test_last_day_is_inclusive(self):
        self.code("TODAY", last_day=self.today)
        self.code("PAST", last_day=self.today - timedelta(days=1))
        self.assertEqual(self.quoted("TODAY")["discount"]["error"], "")
        result = self.refused("PAST", "expired")
        self.assertEqual(
            result["discount"]["last_day"],
            str(self.today - timedelta(days=1)),
        )

    def test_scoped_code_is_one_way(self):
        self.code("HUOLA25", routes=[self.route])
        self.assertEqual(self.quoted("HUOLA25")["discount"]["error"], "")
        result = self.quoted("HUOLA25", start=self.assah, end=self.huola)
        self.assertEqual(result["discount"]["error"], "wrong_route")
        self.assertIsNone(result["discount"]["last_day"])

    def test_all_routes_code_covers_freeform(self):
        self.code()
        result = self.quoted("WINTER20", start=self.assah, end=self.amamake)
        self.assertEqual(result["kind"], "freeform")
        self.assertEqual(result["discount"]["error"], "")

    def test_not_for_alliance_logistics(self):
        self.code()
        corp = FreightServiceCorporation.objects.create(
            corporation_id=RATTINI, name="Rattini", ticker="RAT"
        )
        result = quote(
            self.huola.location_id,
            self.assah.location_id,
            100_000,
            0,
            ALL_ROUTES,
            QuoteOptions(corporation=corp, discount_code="WINTER20"),
        )
        self.assertEqual(result.discount.error, "alliance")
        self.assertEqual(result.discount.amount, 0)


class ManageDiscountCodeTests(DiscountBase):
    def payload(self, **kw):
        data = {
            "code": "spring15",
            "percent": 15,
            "last_day": str(self.today + timedelta(days=7)),
            "all_routes": True,
            "route_ids": [],
        }
        data.update(kw)
        return data

    def test_create_records_who(self):
        response = self.call("post", data=self.payload())
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["code"], "SPRING15")
        self.assertEqual(body["status"], "active")
        self.assertEqual(body["created_by"], "freight_manager")
        event = FreightDiscountCodeEvent.objects.get()
        self.assertEqual((event.action, event.user), ("created", self.manager))
        self.assertTrue(
            AuditEntry.objects.filter(summary__contains="SPRING15").exists()
        )

    def test_only_freight_managers(self):
        row = self.code()
        for method, path, data in (
            ("get", "", None),
            ("post", "", self.payload()),
            ("get", f"/{row.pk}", None),
            ("patch", f"/{row.pk}", {"active": False}),
        ):
            with self.subTest(method=method, path=path):
                response = self.call(method, path, self.member, data)
                self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get(CODES).status_code, 401)
        row.refresh_from_db()
        self.assertTrue(row.active)

    def test_refuses_bad_codes(self):
        self.code("SPRING15")
        for label, data in {
            "taken in another case": self.payload(),
            "reserved": self.payload(code="Express"),
            "spaces": self.payload(code="SPRING 15"),
            "too short": self.payload(code="AB"),
            "zero": self.payload(code="NEW1", percent=0),
            "over 100": self.payload(code="NEW2", percent=101),
            "past": self.payload(
                code="NEW3", last_day=str(self.today - timedelta(days=1))
            ),
            "no routes": self.payload(code="NEW4", all_routes=False),
            "unknown route": self.payload(
                code="NEW5", all_routes=False, route_ids=[999_999]
            ),
        }.items():
            with self.subTest(label):
                response = self.call("post", data=data)
                self.assertIn(response.status_code, (400, 422))
        self.assertEqual(FreightDiscountCode.objects.count(), 1)

    def test_switch_and_move_the_last_day(self):
        row = self.code()
        later = str(self.today + timedelta(days=60))
        for data in (
            {"active": False},
            {"active": False},
            {"active": True},
            {"last_day": later},
        ):
            response = self.call("patch", f"/{row.pk}", data=data)
            self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            list(
                FreightDiscountCodeEvent.objects.order_by("pk").values_list(
                    "action", flat=True
                )
            ),
            ["disabled", "enabled", "last_day"],
        )
        history = self.call("get", f"/{row.pk}").json()["history"]
        self.assertEqual(history[0]["action"], "last_day")
        self.assertEqual(history[0]["new_last_day"], later)
        self.assertEqual(history[0]["user"], "freight_manager")

    def test_expired_code_comes_back_with_a_new_last_day(self):
        row = self.code(last_day=self.today - timedelta(days=1))
        self.assertEqual(self.call("get").json()[0]["status"], "expired")
        past = str(self.today - timedelta(days=3))
        response = self.call("patch", f"/{row.pk}", data={"last_day": past})
        self.assertEqual(response.status_code, 400)
        response = self.call(
            "patch", f"/{row.pk}", data={"last_day": str(self.today)}
        )
        self.assertEqual(response.json()["status"], "active")
        self.assertEqual(self.quoted("WINTER20")["discount"]["error"], "")

    def test_percent_and_code_are_fixed(self):
        row = self.code()
        self.call(
            "patch", f"/{row.pk}", data={"percent": 90, "code": "OTHER99"}
        )
        row.refresh_from_db()
        self.assertEqual((row.code, row.percent), ("WINTER20", 20))

    def test_unknown_code_id(self):
        self.assertEqual(self.call("get", "/999999").status_code, 404)
        response = self.call("patch", "/999999", data={"active": False})
        self.assertEqual(response.status_code, 404)

    def test_list_queries_do_not_grow_with_codes(self):
        self.code("ONE1", routes=[self.route])
        self.call("get")
        with CaptureQueriesContext(connection) as one:
            self.call("get")
        self.code("TWO2", routes=[self.route])
        self.code("THREE3", routes=[self.route])
        with CaptureQueriesContext(connection) as three:
            self.call("get")
        self.assertEqual(len(one), len(three))


class DiscountQuoteLogTests(DiscountBase):
    def use(self, code="WINTER20", user=None, **kw):
        data = {
            "origin_location_id": self.huola.location_id,
            "destination_location_id": self.assah.location_id,
            "m3": 100_000,
            "collateral": B,
            "discount_code": code,
        }
        data.update(kw)
        return self.client.post(
            USE,
            data=data,
            content_type="application/json",
            **(auth_headers(user) if user else {}),
        )

    def test_records_the_quote_once(self):
        self.code()
        self.assertEqual(self.use(user=self.member).status_code, 204)
        self.assertEqual(self.use(user=self.member).status_code, 204)
        row = FreightDiscountQuote.objects.get()
        self.assertEqual(row.user, self.member)
        quoted = self.quoted("WINTER20")["discount"]["amount"]
        self.assertEqual(row.discount, quoted)
        self.use(user=self.member, m3=50_000)
        self.assertEqual(FreightDiscountQuote.objects.count(), 2)

    def test_signed_out_has_no_pilot(self):
        self.code()
        self.assertEqual(self.use().status_code, 204)
        self.assertIsNone(FreightDiscountQuote.objects.get().user)

    def test_one_code_logs_a_bounded_number_an_hour(self):
        self.code()
        with patch(
            "freight.endpoints.post_freight_discount_quote"
            ".MAX_PER_CODE_PER_HOUR",
            2,
        ):
            for m3 in (1_000, 2_000, 3_000):
                self.assertEqual(self.use(m3=m3).status_code, 204)
        self.assertEqual(FreightDiscountQuote.objects.count(), 2)

    def test_a_refused_code_is_not_recorded(self):
        self.code(active=False)
        self.assertEqual(self.use().status_code, 204)
        self.assertEqual(self.use("NOPE").status_code, 204)
        self.assertEqual(FreightDiscountQuote.objects.count(), 0)


class DiscountRateLimitTests(DiscountBase):
    def ask(self, code, ip="203.0.113.1", user=None):
        response = self.client.get(
            QUOTE,
            {
                "origin_location_id": self.huola.location_id,
                "destination_location_id": self.assah.location_id,
                "m3": 100_000,
                "collateral": B,
                "discount_code": code,
            },
            HTTP_X_FORWARDED_FOR=ip,
            **(auth_headers(user) if user else {}),
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def post(self, ip="203.0.113.1", user=None):
        return self.client.post(
            USE,
            data={
                "origin_location_id": self.huola.location_id,
                "destination_location_id": self.assah.location_id,
                "m3": 100_000,
                "discount_code": "WINTER20",
            },
            content_type="application/json",
            HTTP_X_FORWARDED_FOR=ip,
            **(auth_headers(user) if user else {}),
        ).status_code

    def guess(self, **kw):
        """Use up the allowance of new codes."""
        for number in range(CODE_BURST):
            self.assertEqual(
                self.ask(f"GUESS{number}", **kw)["discount"]["error"],
                "unknown",
            )

    def test_too_many_codes_from_one_address(self):
        self.code()
        full = self.ask("")
        self.guess()
        limited = self.ask("WINTER20")
        self.assertEqual(
            limited["discount"],
            {
                "code": "WINTER20",
                "error": "rate_limited",
                "percent": 0,
                "amount": 0,
                "last_day": None,
            },
        )
        self.assertEqual(limited["reward"], full["reward"])
        self.assertNotIn("WINTER20", limited["contract_title"])
        # Another address has its own allowance.
        other = self.ask("WINTER20", ip="203.0.113.2")
        self.assertEqual(other["discount"]["percent"], 20)

    def test_too_many_codes_by_one_pilot_across_addresses(self):
        self.guess(user=self.member)
        moved = self.ask("ANOTHER", ip="203.0.113.2", user=self.member)
        self.assertEqual(moved["discount"]["error"], "rate_limited")

    def test_a_code_already_tried_costs_nothing_again(self):
        self.code()
        for _ in range(CODE_BURST * 2):
            self.assertEqual(self.ask("winter20")["discount"]["percent"], 20)

    def test_too_many_quote_logs_from_one_address(self):
        self.code()
        for _ in range(LOG_BURST):
            self.assertEqual(self.post(), 204)
        self.assertEqual(self.post(), 429)
        self.assertEqual(self.post(ip="203.0.113.2"), 204)

    def test_too_many_quote_logs_by_one_pilot_across_addresses(self):
        self.code()
        for _ in range(LOG_BURST):
            self.assertEqual(self.post(user=self.member), 204)
        self.assertEqual(self.post(ip="203.0.113.2", user=self.member), 429)


class DiscountContractTests(DiscountBase):
    def haul(self, contract_id, title="WINTER20", *, express=False, **kw):
        """A contract paying what the calculator quotes with the code."""
        start = kw.pop("start", self.huola.location_id)
        end = kw.pop("end", self.assah.location_id)
        full = quote(
            start,
            end,
            100_000,
            0,
            ALL_ROUTES,
            QuoteOptions(express=express),
        ).reward
        kw.setdefault("reward", full - full * 20 // 100)
        self.contract(
            contract_id, start, end, volume=100_000, title=title, **kw
        )
        return full

    def judged(self, contract_id):
        contract = FreightContract.objects.get(contract_id=contract_id)
        return verdict(contract.reward, self.stored(contract_id))

    def test_a_discounted_contract_is_correct(self):
        row = self.code()
        full = self.haul(1, title="please haul winter20")
        check_new_contracts()
        self.assertEqual(self.judged(1), CORRECT)
        check = self.stored(1)
        self.assertEqual(check.discount_code, row)
        self.assertEqual(check.discount, full * 20 // 100)
        self.assertEqual(check.discount_percent, 20)

    def test_not_honoured_means_full_price(self):
        self.code("OFFNOW", active=False)
        self.code("GONE", last_day=self.today - timedelta(days=2))
        self.code(
            "ELSEWHERE",
            routes=[
                EveFreightRoute.objects.create(
                    origin_location=self.assah,
                    destination_location=self.huola,
                )
            ],
        )
        for contract_id, title in enumerate(
            ("OFFNOW", "GONE", "ELSEWHERE"), start=1
        ):
            self.haul(contract_id, title=title)
        check_new_contracts()
        for contract_id in (1, 2, 3):
            with self.subTest(contract_id=contract_id):
                self.assertEqual(self.judged(contract_id), UNDERPAID)
                check = self.stored(contract_id)
                # Still listed under the code, with nothing taken off.
                self.assertIsNotNone(check.discount_code)
                self.assertEqual(check.discount, 0)

    def test_judged_as_the_code_stood_when_issued(self):
        row = self.code()
        self.haul(1)
        # Switched off and expired after the contract went up.
        row.active = False
        row.last_day = self.today - timedelta(days=1)
        row.save()
        FreightDiscountCodeEvent.objects.create(code=row, action="disabled")
        FreightDiscountCodeEvent.objects.create(
            code=row,
            action="last_day",
            old_last_day=self.today + timedelta(days=30),
            new_last_day=row.last_day,
        )
        check_new_contracts()
        self.assertEqual(self.judged(1), CORRECT)

    def test_a_code_made_after_the_contract_gives_nothing(self):
        row = self.code()
        FreightDiscountCode.objects.filter(pk=row.pk).update(
            created_at=self.now
        )
        self.haul(1)
        check_new_contracts()
        self.assertEqual(self.judged(1), UNDERPAID)

    def test_alliance_logistics_contract_ignores_the_code(self):
        self.code()
        FreightServiceCorporation.objects.create(
            corporation_id=RATTINI, name="Rattini", ticker="RAT"
        )
        self.contract(
            1,
            self.huola.location_id,
            self.assah.location_id,
            title="WINTER20",
            for_corporation=True,
            issuer_corporation_id=RATTINI,
        )
        check_new_contracts()
        self.assertEqual(self.stored(1).discount, 0)
        self.assertIsNone(self.stored(1).discount_code)

    def test_a_discounted_express_contract_stays_express(self):
        self.code("HALF", percent=50)
        self.settings.express_fee_millions = 150
        self.settings.save()
        fee = millions_to_isk(150)
        self.contract(
            1,
            self.huola.location_id,
            self.assah.location_id,
            title="EXPRESS HALF",
            reward=fee - 1,
        )
        self.contract(
            2,
            self.huola.location_id,
            self.assah.location_id,
            title="EXPRESS",
            reward=fee - 1,
        )
        check_new_contracts()
        contracts = list(FreightContract.objects.order_by("contract_id"))
        context = kind_context(contracts)
        self.assertEqual(
            [contract_kind(c, context) for c in contracts],
            ["express", "standard"],
        )

    def test_usage_totals_count_delivered_hauls(self):
        row = self.code()
        full = self.haul(1, status="finished")
        self.haul(2)
        check_new_contracts()
        FreightDiscountQuote.objects.create(
            code=row,
            origin_location_id=self.huola.location_id,
            destination_location_id=self.assah.location_id,
        )
        detail = self.call("get", f"/{row.pk}").json()
        self.assertEqual(detail["code"]["quotes"], 1)
        self.assertEqual(detail["code"]["contracts"], 2)
        self.assertEqual(detail["delivered_discount"], full * 20 // 100)
        self.assertEqual(
            {c["contract_id"] for c in detail["contracts"]}, {1, 2}
        )
        self.assertEqual(detail["contracts"][0]["reward_check"], CORRECT)
        # The list is capped, the totals are not.
        # By module name: the package exports a function of the same name.
        endpoint = import_module(
            "freight.endpoints.manage.get_manage_discount_code"
        )
        with patch.object(endpoint, "CONTRACTS_SHOWN", 1):
            capped = self.call("get", f"/{row.pk}").json()
        self.assertEqual(len(capped["contracts"]), 1)
        self.assertEqual(capped["delivered_discount"], full * 20 // 100)
        listed = self.call("get").json()
        self.assertEqual((listed[0]["quotes"], listed[0]["contracts"]), (1, 2))
