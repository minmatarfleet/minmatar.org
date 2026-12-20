"""Route removal, service settings and the change log (FRT-22, 24, 27)."""

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client

from app.test import TestCase
from app.testing import auth_headers
from audit.models import AuditEntry
from eveonline.models import EveCorporation, EveLocation
from freight.models import (
    FREIGHT_CONTRACT_TYPE,
    FREIGHT_CORPORATION_CACHE_KEY,
    FREIGHT_CORPORATION_ID,
    EveFreightRoute,
    FreightChangeLog,
    FreightContract,
    FreightDiscountCode,
    FreightSettings,
    freight_corporation_id,
)
from freight.tests_contract_queue import make_hauler
from groups.helpers.feature_access import clear_feature_cache
from tribes.models import TribeGroup, TribeGroupChief

MANAGE = "/api/freight/manage"


class ServiceSettingsBase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        cache.delete(FREIGHT_CORPORATION_CACHE_KEY)
        self.addCleanup(cache.delete, FREIGHT_CORPORATION_CACHE_KEY)
        self.addCleanup(clear_feature_cache)
        # A member of the Freighters group: not a chief.
        self.member = User.objects.create(username="hauler")
        make_hauler(self.member)
        # The chief of that group.
        self.chief = User.objects.create(username="chief")
        TribeGroupChief.objects.create(
            tribe_group=TribeGroup.objects.get(code="supply.freighters"),
            region="EU",
            user=self.chief,
        )
        clear_feature_cache()
        self.admin = User.objects.create(username="admin", is_superuser=True)
        self.jita = self._location(1, "Jita", "JITA")
        self.amo = self._location(2, "Amamake", "AMA")

    def _location(self, location_id, name, short):
        return EveLocation.objects.create(
            location_id=location_id,
            location_name=name,
            short_name=short,
            solar_system_id=location_id,
            solar_system_name=name,
            freight_active=True,
        )

    def _route(self, **kwargs):
        return EveFreightRoute.objects.create(
            origin_location=self.jita,
            destination_location=self.amo,
            **kwargs,
        )

    def call(self, method, path, user=None, data=None):
        headers = auth_headers(user) if user else {}
        return getattr(self.client, method)(
            f"{MANAGE}{path}",
            data=data,
            content_type="application/json",
            **headers,
        )


class AccessTests(ServiceSettingsBase):
    def test_only_chiefs_and_superusers_may_use_the_new_endpoints(self):
        route = self._route(active=False)
        calls = (
            ("delete", f"/routes/{route.pk}", None),
            ("get", "/settings", None),
            ("patch", "/settings", {"default_expiration_days": 5}),
            ("get", "/changelog", None),
        )
        for who in (None, self.user, self.member):
            for method, path, data in calls:
                with self.subTest(
                    who=who and who.username, call=method + path
                ):
                    response = self.call(method, path, who, data)
                    self.assertIn(response.status_code, (401, 403))
        self.assertTrue(EveFreightRoute.objects.filter(pk=route.pk).exists())
        self.assertEqual(FreightSettings.objects.count(), 0)
        self.assertEqual(FreightChangeLog.objects.count(), 0)
        for who in (self.chief, self.admin):
            self.assertEqual(
                self.call("get", "/settings", who).status_code, 200
            )

    def test_the_group_member_still_cannot_edit_a_route(self):
        route = self._route()
        response = self.call("patch", f"/routes/{route.pk}", self.member, {})
        self.assertEqual(response.status_code, 403)


class DeleteRouteTests(ServiceSettingsBase):
    def test_an_unused_inactive_route_is_removed_and_logged(self):
        route = self._route(active=False)
        response = self.call("delete", f"/routes/{route.pk}", self.chief)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(EveFreightRoute.objects.exists())
        row = FreightChangeLog.objects.get()
        self.assertEqual(row.action, "deleted")
        self.assertEqual(row.user, self.chief)
        self.assertEqual(row.target_id, route.pk)
        self.assertEqual(row.target_label, "JITA -> AMA")
        self.assertEqual(AuditEntry.objects.count(), 1)

    def test_an_active_route_is_refused(self):
        route = self._route(active=True)
        response = self.call("delete", f"/routes/{route.pk}", self.chief)
        self.assertEqual(response.status_code, 409)
        self.assertIn("Retire", response.json()["detail"])
        self.assertTrue(EveFreightRoute.objects.exists())
        self.assertEqual(FreightChangeLog.objects.count(), 0)

    def test_a_route_with_contracts_is_refused(self):
        route = self._route(active=False)
        corp = EveCorporation.objects.create(
            corporation_id=FREIGHT_CORPORATION_ID, name="Freight", ticker="F"
        )
        FreightContract.objects.create(
            contract_id=1,
            corporation=corp,
            type=FREIGHT_CONTRACT_TYPE,
            status="finished",
            assignee_id=FREIGHT_CORPORATION_ID,
            issuer_id=9,
            start_location_id=self.jita.location_id,
            end_location_id=self.amo.location_id,
        )
        response = self.call("delete", f"/routes/{route.pk}", self.chief)
        self.assertEqual(response.status_code, 409)
        self.assertIn("used", response.json()["detail"])
        self.assertTrue(EveFreightRoute.objects.exists())

    def test_a_contract_on_another_lane_does_not_block(self):
        route = self._route(active=False)
        corp = EveCorporation.objects.create(
            corporation_id=FREIGHT_CORPORATION_ID, name="Freight", ticker="F"
        )
        FreightContract.objects.create(
            contract_id=1,
            corporation=corp,
            type=FREIGHT_CONTRACT_TYPE,
            status="finished",
            assignee_id=FREIGHT_CORPORATION_ID,
            issuer_id=9,
            start_location_id=self.amo.location_id,
            end_location_id=self.jita.location_id,
        )
        response = self.call("delete", f"/routes/{route.pk}", self.admin)
        self.assertEqual(response.status_code, 204)

    def test_a_route_named_by_a_discount_code_is_refused(self):
        route = self._route(active=False)
        code = FreightDiscountCode.objects.create(
            code="X", percent=5, last_day="2030-01-01", all_routes=False
        )
        code.routes.add(route)
        response = self.call("delete", f"/routes/{route.pk}", self.chief)
        self.assertEqual(response.status_code, 409)

    def test_unknown_route_is_404(self):
        response = self.call("delete", "/routes/999", self.chief)
        self.assertEqual(response.status_code, 404)


class SettingsTests(ServiceSettingsBase):
    def test_defaults_match_the_old_constants(self):
        body = self.call("get", "/settings", self.chief).json()
        self.assertEqual(body["corporation_id"], FREIGHT_CORPORATION_ID)
        self.assertEqual(body["default_expiration_days"], 3)
        self.assertEqual(body["default_days_to_complete"], 3)
        self.assertEqual(body["quote_disclaimer"], "")
        self.assertIsNone(body["default_max_m3"])

    def test_patch_saves_logs_and_audits_without_the_text(self):
        response = self.call(
            "patch",
            "/settings",
            self.chief,
            {
                "default_max_m3": 300_000,
                "default_expiration_days": 7,
                "quote_disclaimer": "  Prices may change.  ",
            },
        )
        self.assertEqual(response.status_code, 200, response.content)
        settings = FreightSettings.load()
        self.assertEqual(settings.default_max_m3, 300_000)
        self.assertEqual(settings.quote_disclaimer, "Prices may change.")
        self.assertEqual(settings.updated_by, self.chief)
        rows = {r.field: r for r in FreightChangeLog.objects.all()}
        self.assertEqual(
            set(rows),
            {"default_max_m3", "default_expiration_days", "quote_disclaimer"},
        )
        self.assertEqual(rows["default_expiration_days"].old_value, "3")
        self.assertEqual(rows["default_expiration_days"].new_value, "7")
        self.assertEqual(rows["default_max_m3"].user, self.chief)
        entry = AuditEntry.objects.get()
        self.assertNotIn("Prices may change", entry.summary)

    def test_validation(self):
        for payload in (
            {"quote_disclaimer": "x" * 1001},
            {"default_expiration_days": 0},
            {"default_days_to_complete": 400},
            {"corporation_id": 0},
            {"default_max_m3": -1},
            {"default_max_m3": 2_147_483_648},
            {"default_max_collateral": 2**63},
            {"corporation_id": 2**63},
        ):
            with self.subTest(payload=payload):
                response = self.call("patch", "/settings", self.chief, payload)
                self.assertEqual(response.status_code, 422)
        self.assertEqual(FreightChangeLog.objects.count(), 0)

    def test_a_thousand_character_disclaimer_is_fine_and_a_cap_clears(self):
        self.call("patch", "/settings", self.chief, {"default_max_m3": 5})
        response = self.call(
            "patch",
            "/settings",
            self.chief,
            {"quote_disclaimer": "x" * 1000, "default_max_m3": None},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(FreightSettings.load().default_max_m3)

    def test_no_change_writes_no_log(self):
        self.call("patch", "/settings", self.chief, {"default_max_m3": None})
        self.assertEqual(FreightChangeLog.objects.count(), 0)

    def test_only_a_superuser_changes_the_contract_corporation(self):
        response = self.call(
            "patch",
            "/settings",
            self.chief,
            {"corporation_id": 555, "default_expiration_days": 9},
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("superusers", response.json()["detail"])
        self.assertEqual(freight_corporation_id(), FREIGHT_CORPORATION_ID)
        self.assertNotEqual(FreightSettings.load().default_expiration_days, 9)
        response = self.call(
            "patch", "/settings", self.admin, {"corporation_id": 555}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["can_edit_corporation"])
        self.assertEqual(freight_corporation_id(), 555)

    def test_a_chief_can_send_the_corporation_back_unchanged(self):
        response = self.call(
            "patch",
            "/settings",
            self.chief,
            {
                "corporation_id": FREIGHT_CORPORATION_ID,
                "default_expiration_days": 9,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["can_edit_corporation"])
        self.assertEqual(response.json()["default_expiration_days"], 9)
        self.assertFalse(
            self.call("get", "/settings", self.chief).json()[
                "can_edit_corporation"
            ]
        )

    def test_the_corporation_id_is_read_from_the_settings(self):
        self.assertEqual(freight_corporation_id(), FREIGHT_CORPORATION_ID)
        self.call("patch", "/settings", self.admin, {"corporation_id": 555})
        self.assertEqual(freight_corporation_id(), 555)
        corp = EveCorporation.objects.create(
            corporation_id=555, name="Other", ticker="O"
        )
        contract = {
            "corporation": corp,
            "type": FREIGHT_CONTRACT_TYPE,
            "status": "outstanding",
            "issuer_id": 9,
        }
        FreightContract.objects.create(
            contract_id=1, assignee_id=555, **contract
        )
        FreightContract.objects.create(
            contract_id=2, assignee_id=FREIGHT_CORPORATION_ID, **contract
        )
        self.assertEqual(
            list(
                FreightContract.objects.values_list("contract_id", flat=True)
            ),
            [1],
        )

    def test_new_route_starts_at_the_defaults(self):
        self.call(
            "patch",
            "/settings",
            self.chief,
            {
                "default_max_m3": 300_000,
                "default_max_collateral": 9_000_000_000,
                "default_expiration_days": 5,
                "default_days_to_complete": 6,
            },
        )
        body = self.call(
            "post",
            "/routes",
            self.chief,
            {"origin_location_id": 1, "destination_location_id": 2},
        ).json()
        self.assertEqual(body["max_m3"], 300_000)
        self.assertEqual(body["max_collateral"], 9_000_000_000)
        self.assertEqual(body["expiration_days"], 5)
        self.assertEqual(body["days_to_complete"], 6)

    def test_a_route_with_its_own_values_keeps_them(self):
        self.call(
            "patch", "/settings", self.chief, {"default_expiration_days": 5}
        )
        body = self.call(
            "post",
            "/routes",
            self.chief,
            {
                "origin_location_id": 1,
                "destination_location_id": 2,
                "expiration_days": 2,
                "max_m3": None,
            },
        ).json()
        self.assertEqual(body["expiration_days"], 2)
        self.assertIsNone(body["max_m3"])

    def test_quote_options_carry_the_disclaimer_for_everyone(self):
        url = "/api/freight/quote-options"
        self.assertEqual(self.client.get(url).json()["quote_disclaimer"], "")
        self.assertEqual(FreightSettings.objects.count(), 0)
        self.call(
            "patch", "/settings", self.chief, {"quote_disclaimer": "Hello"}
        )
        body = self.client.get(url).json()
        self.assertEqual(body["quote_disclaimer"], "Hello")
        self.assertIn("express_fee", body)


class ChangeLogTests(ServiceSettingsBase):
    def test_route_changes_are_logged_with_before_and_after(self):
        created = self.call(
            "post",
            "/routes",
            self.chief,
            {
                "origin_location_id": 1,
                "destination_location_id": 2,
                "isk_per_m3": 400,
                "add_return": True,
            },
        ).json()
        self.call(
            "patch",
            f"/routes/{created['route_id']}",
            self.admin,
            {"isk_per_m3": 450, "active": False},
        )
        rows = FreightChangeLog.objects.filter(action="changed")
        self.assertEqual(
            {r.field: (r.old_value, r.new_value) for r in rows},
            {"isk_per_m3": ("400", "450"), "active": ("true", "false")},
        )
        # Added forward, added return, changed twice.
        self.assertEqual(
            FreightChangeLog.objects.filter(action="created").count(), 2
        )
        body = self.call("get", "/changelog", self.chief).json()
        self.assertEqual(body["total"], 4)
        first = body["entries"][0]
        self.assertEqual(first["user_name"], "admin")
        self.assertIn("created_at", first)

    def test_pricing_edits_are_logged_as_settings(self):
        self.call("patch", "/pricing", self.chief, {"hauler_pay_millions": 30})
        row = FreightChangeLog.objects.get()
        self.assertEqual(row.target, "settings")
        self.assertEqual(row.target_label, "Pricing")
        self.assertEqual((row.old_value, row.new_value), ("100.0", "30.0"))

    def test_paging_and_filter(self):
        for number in range(5):
            self.call(
                "patch",
                "/settings",
                self.chief,
                {"default_expiration_days": number + 10},
            )
        route = self._route()
        self.call(
            "patch", f"/routes/{route.pk}", self.chief, {"isk_per_m3": 9}
        )
        page = self.call(
            "get", "/changelog?limit=2&offset=1", self.chief
        ).json()
        self.assertEqual(len(page["entries"]), 2)
        self.assertEqual(page["total"], 6)
        only = self.call("get", "/changelog?target=route", self.chief).json()
        self.assertEqual(only["total"], 1)
        for bad in ("limit=0", "limit=500", "offset=-1", "target=other"):
            self.assertEqual(
                self.call("get", f"/changelog?{bad}", self.chief).status_code,
                422,
            )
