"""Tax changes pilots suggest for a structure, and managers decide (#3531)."""

from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from app.test import TestCase
from app.testing import make_token
from eveonline.models import EveLocation
from groups.helpers.feature_access import clear_feature_cache
from industry.helpers.reported_facilities import get_facility
from industry.models import IndustrySystemCostBonus
from structures import location_router, tax_requests
from structures import locations as svc
from structures.models import LocationChange, LocationTaxRequest

BASE = "/api/structures/locations"
TATARA = 35836


class TaxRequestTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.pilot = User.objects.create_user(username="taxpilot")
        self.manager = User.objects.create_user(username="taxmanager")
        self.manager.user_permissions.add(
            Permission.objects.get(
                codename="change_evelocation",
                content_type__app_label="eveonline",
            )
        )
        clear_feature_cache()
        self.refinery = self._location(1_050_000_000_001, "Huola - Refinery")

    def _location(self, location_id, name, **fields):
        values = {
            "location_name": name,
            "short_name": name[:32],
            "solar_system_id": 30003067,
            "solar_system_name": "Huola",
            "is_structure": True,
            "type_id": TATARA,
            "audience": EveLocation.AUDIENCE_PUBLIC,
            **fields,
        }
        return EveLocation.objects.create(location_id=location_id, **values)

    def _post(self, user, path, data=None):
        auth = (
            {"HTTP_AUTHORIZATION": f"Bearer {make_token(user)}"}
            if user
            else {}
        )
        return self.client.post(
            f"{BASE}/{path}",
            data=data or {},
            content_type="application/json",
            **auth,
        )

    def _get(self, user, path):
        return self.client.get(
            f"{BASE}/{path}",
            HTTP_AUTHORIZATION=f"Bearer {make_token(user)}",
        )

    def _submit(self, user=None, location=None, **data):
        location = location or self.refinery
        return self._post(
            user or self.pilot, f"{location.location_id}/tax-requests", data
        )

    def test_pilot_without_roles_can_suggest_and_nothing_changes_yet(self):
        response = self._submit(reprocessing_tax=0.01, note="Seen in game")
        self.assertEqual(response.status_code, 201, response.content)
        row = response.json()
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["submitted_by"], "taxpilot")
        self.assertEqual(
            row["changes"],
            [{"field": "reprocessing_tax", "current": None, "proposed": 0.01}],
        )
        self.refinery.refresh_from_db()
        self.assertIsNone(self.refinery.reprocessing_tax)

    def test_signed_out_is_refused(self):
        response = self._post(
            None,
            f"{self.refinery.location_id}/tax-requests",
            {"reprocessing_tax": 0.01},
        )
        self.assertEqual(response.status_code, 401)

    def test_structure_the_pilot_cannot_see_is_not_found(self):
        hidden = self._location(
            1_050_000_000_002,
            "Huola - Hidden",
            audience=EveLocation.AUDIENCE_ALLIANCE,
        )
        response = self._submit(location=hidden, reprocessing_tax=0.01)
        self.assertEqual(response.status_code, 404)
        self.assertFalse(LocationTaxRequest.objects.exists())

    def test_station_has_no_taxes_to_suggest(self):
        station = self._location(
            60003760, "Jita IV - Moon 4", is_structure=False, type_id=None
        )
        response = self._submit(location=station, reprocessing_tax=0.01)
        self.assertEqual(response.status_code, 400)

    def test_out_of_range_values_are_refused(self):
        for data in (
            {"facility_tax": 2.5},
            {"reprocessing_tax": -0.01},
            {"system_cost_bonus": 0.5},
            {"system_cost_bonus": -1.5},
        ):
            with self.subTest(data=data):
                self.assertEqual(self._submit(**data).status_code, 422)

    def test_empty_or_unchanged_suggestion_is_refused(self):
        self.refinery.reprocessing_tax = 0.01
        self.refinery.save()
        for data in (
            {},
            {"reprocessing_tax": 0.01, "system_cost_bonus": -0.5},
        ):
            with self.subTest(data=data):
                self.assertEqual(self._submit(**data).status_code, 400)

    def test_zero_tax_is_a_real_value(self):
        response = self._submit(facility_tax=0)
        self.assertEqual(response.status_code, 201)
        self._decide(response.json()["id"], "approve")
        self.refinery.refresh_from_db()
        self.assertEqual(self.refinery.industry_facility_tax, 0)

    def test_one_waiting_change_per_pilot_and_structure(self):
        self.assertEqual(self._submit(facility_tax=0.01).status_code, 201)
        self.assertEqual(self._submit(facility_tax=0.02).status_code, 400)
        # Someone else can still report the same structure.
        self.assertEqual(
            self._submit(self.manager, facility_tax=0.02).status_code, 201
        )
        pilot = self._get(self.pilot, f"{self.refinery.location_id}").json()
        self.assertTrue(pilot["tax_request_pending"])

    def _decide(self, request_id, action, user=None):
        return self._post(
            user or self.manager, f"tax-requests/{request_id}/{action}"
        )

    def test_approval_applies_the_taxes_and_the_planner_uses_them(self):
        request_id = self._submit(
            facility_tax=0.005, reprocessing_tax=0.01, system_cost_bonus=-0.3
        ).json()["id"]
        response = self._decide(request_id, "approve")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "approved")
        self.refinery.refresh_from_db()
        self.assertEqual(self.refinery.industry_facility_tax, 0.005)
        self.assertEqual(self.refinery.reprocessing_tax, 0.01)
        bonus = IndustrySystemCostBonus.objects.get(solar_system_id=30003067)
        self.assertEqual(bonus.system_cost_bonus, -0.3)
        facility = get_facility("huola")
        self.assertEqual(facility.reprocessing.facility_tax, 0.01)
        self.assertFalse(facility.reprocessing.facility_tax_assumed)
        self.assertEqual(facility.system_cost_bonus, -0.3)

    def test_approval_leaves_what_was_not_suggested(self):
        self.refinery.industry_facility_tax = 0.02
        self.refinery.save()
        request_id = self._submit(reprocessing_tax=0.01).json()["id"]
        self._decide(request_id, "approve")
        self.refinery.refresh_from_db()
        self.assertEqual(self.refinery.industry_facility_tax, 0.02)
        # Huola's bonus from the migration.
        self.assertEqual(get_facility("huola").system_cost_bonus, -0.5)

    def test_approval_is_in_the_history_with_the_pilot(self):
        request_id = self._submit(reprocessing_tax=0.0125).json()["id"]
        self._decide(request_id, "approve")
        rows = LocationChange.objects.filter(location=self.refinery)
        self.assertEqual(
            sorted(rows.values_list("user__username", "kind", "summary")),
            [
                ("taxmanager", "approved", "approved the tax change"),
                (
                    "taxpilot",
                    "taxes",
                    "changed the reprocessing tax to 1.25%",
                ),
            ],
        )

    def test_decline_changes_nothing(self):
        request_id = self._submit(reprocessing_tax=0.01).json()["id"]
        response = self._decide(request_id, "decline")
        self.assertEqual(response.json()["status"], "declined")
        self.refinery.refresh_from_db()
        self.assertIsNone(self.refinery.reprocessing_tax)
        # The pilot can send another one.
        self.assertEqual(self._submit(reprocessing_tax=0.02).status_code, 201)

    def test_pilot_cannot_decide(self):
        request_id = self._submit(reprocessing_tax=0.01).json()["id"]
        for action in ("approve", "decline"):
            with self.subTest(action=action):
                response = self._decide(request_id, action, self.pilot)
                self.assertEqual(response.status_code, 403)
        self.refinery.refresh_from_db()
        self.assertIsNone(self.refinery.reprocessing_tax)

    def test_second_decision_is_refused(self):
        request_id = self._submit(reprocessing_tax=0.01).json()["id"]
        self._decide(request_id, "decline")
        response = self._decide(request_id, "approve")
        self.assertEqual(response.status_code, 400)
        self.refinery.refresh_from_db()
        self.assertIsNone(self.refinery.reprocessing_tax)

    def test_unknown_request_is_not_found(self):
        self.assertEqual(self._decide(999_999, "approve").status_code, 404)
        self.assertEqual(self._decide(999_999, "decline").status_code, 404)

    def test_retired_structure_cannot_be_approved_and_leaves_the_queue(self):
        request_id = self._submit(reprocessing_tax=0.01).json()["id"]
        self.refinery.delete()
        self.assertEqual(self._decide(request_id, "approve").status_code, 400)
        row = LocationTaxRequest.objects.get(pk=request_id)
        self.assertEqual(row.status, LocationTaxRequest.STATUS_PENDING)
        overview = self._get(self.manager, "manage/overview").json()
        self.assertEqual(overview["tax_requests"], [])

    def _queue_count(self):
        with CaptureQueriesContext(connection) as captured:
            tax_requests.pending()
        return len(captured)

    def test_queue_costs_the_same_queries_for_one_or_many(self):
        self._submit(reprocessing_tax=0.01)
        one = self._queue_count()
        for index in range(3):
            user = User.objects.create_user(username=f"more{index}")
            place = self._location(
                1_050_000_000_010 + index, f"Huola - {index}"
            )
            self._submit(user, place, facility_tax=0.01)
        self.assertEqual(self._queue_count(), one)
        overview = self._get(self.manager, "manage/overview").json()
        self.assertEqual(len(overview["tax_requests"]), 4)

    def test_detail_says_who_can_suggest_and_the_reprocessing_tax(self):
        self.refinery.reprocessing_tax = 0.03
        self.refinery.save()
        detail = self._get(self.pilot, f"{self.refinery.location_id}").json()
        self.assertEqual(detail["reprocessing_tax"], 0.03)
        self.assertTrue(detail["takes_tax_requests"])
        self.assertFalse(detail["tax_request_pending"])
        signed_out = self.client.get(f"{BASE}/{self.refinery.location_id}")
        self.assertFalse(signed_out.json()["tax_request_pending"])

    def test_soft_deleted_structure_takes_no_suggestions(self):
        self.refinery.delete()
        response = self._submit(reprocessing_tax=0.01)
        self.assertEqual(response.status_code, 404, response.content)
        self.assertFalse(LocationTaxRequest.objects.exists())

    def test_signed_out_cannot_decide(self):
        request_id = self._submit(reprocessing_tax=0.01).json()["id"]
        for action in ("approve", "decline"):
            with self.subTest(action=action):
                response = self._post(
                    None, f"tax-requests/{request_id}/{action}"
                )
                self.assertEqual(response.status_code, 401)
        row = LocationTaxRequest.objects.get(pk=request_id)
        self.assertEqual(row.status, LocationTaxRequest.STATUS_PENDING)

    def test_approved_suggestion_cannot_be_applied_again(self):
        request_id = self._submit(reprocessing_tax=0.01).json()["id"]
        self.assertEqual(self._decide(request_id, "approve").status_code, 200)
        self.refinery.refresh_from_db()
        self.refinery.reprocessing_tax = 0.05
        self.refinery.save()
        history = LocationChange.objects.filter(location=self.refinery).count()
        for action in ("approve", "decline"):
            with self.subTest(action=action):
                response = self._decide(request_id, action)
                self.assertEqual(response.status_code, 400)
        self.refinery.refresh_from_db()
        self.assertEqual(self.refinery.reprocessing_tax, 0.05)
        self.assertEqual(
            LocationChange.objects.filter(location=self.refinery).count(),
            history,
        )

    def test_unchanged_value_is_dropped_and_not_written_back_later(self):
        self.refinery.industry_facility_tax = 0.02
        self.refinery.save()
        response = self._submit(facility_tax=0.02, reprocessing_tax=0.01)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(
            [c["field"] for c in response.json()["changes"]],
            ["reprocessing_tax"],
        )
        # A manager changes the other tax while the suggestion waits.
        self.refinery.industry_facility_tax = 0.04
        self.refinery.save()
        self._decide(response.json()["id"], "approve")
        self.refinery.refresh_from_db()
        self.assertEqual(self.refinery.industry_facility_tax, 0.04)
        self.assertEqual(self.refinery.reprocessing_tax, 0.01)

    def test_two_pilots_suggestions_are_decided_separately(self):
        first = self._submit(facility_tax=0.01).json()["id"]
        other = User.objects.create_user(username="otherpilot")
        second = self._submit(other, reprocessing_tax=0.02).json()["id"]
        self.assertEqual(self._decide(first, "approve").status_code, 200)
        self.assertEqual(
            LocationTaxRequest.objects.get(pk=second).status,
            LocationTaxRequest.STATUS_PENDING,
        )
        self.assertEqual(self._decide(second, "approve").status_code, 200)
        self.refinery.refresh_from_db()
        self.assertEqual(self.refinery.industry_facility_tax, 0.01)
        self.assertEqual(self.refinery.reprocessing_tax, 0.02)

    def test_zero_bonus_removes_the_system_discount(self):
        response = self._submit(system_cost_bonus=0)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(
            response.json()["changes"],
            [{"field": "system_cost_bonus", "current": -0.5, "proposed": 0}],
        )
        self._decide(response.json()["id"], "approve")
        self.assertEqual(get_facility("huola").system_cost_bonus, 0)

    def test_limits_of_the_ranges_are_accepted_and_long_note_is_not(self):
        response = self._submit(note="x" * 256, facility_tax=0.01)
        self.assertEqual(response.status_code, 422)
        response = self._submit(
            facility_tax=1,
            reprocessing_tax=0,
            system_cost_bonus=-1,
            note="x" * 255,
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(len(response.json()["changes"]), 3)

    def _approving_midway(self, real):
        """The wrapped call, with a tax approved while it runs."""
        row = tax_requests.submit(
            self.pilot, self.refinery, {"facility_tax": 0.02}
        )

        def run(*args, **kwargs):
            tax_requests.approve(row.id, self.manager)
            return real(*args, **kwargs)

        return run

    def test_scan_pasted_during_an_approval_keeps_the_new_tax(self):
        with (
            patch.object(svc, "can_view_alliance", return_value=True),
            patch.object(
                svc,
                "parse_paste",
                side_effect=self._approving_midway(svc.parse_paste),
            ),
        ):
            response = self._post(
                self.manager,
                f"{self.refinery.location_id}/fitting",
                {"text": "Standup Reprocessing Facility I"},
            )
        self.assertEqual(response.status_code, 200, response.content)
        self.refinery.refresh_from_db()
        self.assertTrue(self.refinery.fitting)
        self.assertEqual(self.refinery.industry_facility_tax, 0.02)

    def test_settings_saved_during_an_approval_keep_the_new_tax(self):
        # pylint: disable=protected-access
        real = location_router._patch_error
        with patch.object(
            location_router,
            "_patch_error",
            side_effect=self._approving_midway(real),
        ):
            response = self.client.patch(
                f"{BASE}/{self.refinery.location_id}",
                data={"description": "Public refinery"},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.manager)}",
            )
        self.assertEqual(response.status_code, 200, response.content)
        self.refinery.refresh_from_db()
        self.assertEqual(self.refinery.description, "Public refinery")
        self.assertEqual(self.refinery.industry_facility_tax, 0.02)

    def test_deployment_locks_every_row_before_reading_its_own(self):
        """The other order would let two managers' requests deadlock."""
        row = tax_requests.submit(
            self.pilot, self.refinery, {"facility_tax": 0.02}
        )

        def approve_once():
            if tax_requests.has_pending(self.pilot, self.refinery):
                tax_requests.approve(row.id, self.manager)

        with patch.object(
            svc, "lock_all_locations", side_effect=approve_once
        ) as lock:
            response = self.client.patch(
                f"{BASE}/{self.refinery.location_id}",
                data={"deployment_active": True},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {make_token(self.manager)}",
            )
        self.assertEqual(response.status_code, 200, response.content)
        lock.assert_called()
        self.refinery.refresh_from_db()
        self.assertTrue(self.refinery.deployment_active)
        # Its own row was read after the lock, so it has the new tax.
        self.assertEqual(self.refinery.industry_facility_tax, 0.02)

    def test_retiring_during_an_approval_keeps_the_new_tax(self):
        stale = EveLocation.objects.get(pk=self.refinery.pk)
        self._approving_midway(lambda: None)()
        svc.retire_location(stale, self.manager)
        row = EveLocation.all_objects.get(pk=self.refinery.pk)
        self.assertEqual(row.industry_facility_tax, 0.02)

    def test_history_names_no_discord_account_without_a_character(self):
        request_id = self._submit(facility_tax=0.02).json()["id"]
        self._decide(request_id, "approve")
        detail = self.client.get(f"{BASE}/{self.refinery.location_id}").json()
        names = {row["kind"]: row["user_name"] for row in detail["changes"]}
        self.assertEqual(names["taxes"], "A pilot")

    def test_structure_retired_while_submitting_is_refused(self):
        self.refinery.delete()
        with self.assertRaises(tax_requests.TaxRequestError):
            tax_requests.submit(
                self.pilot, self.refinery, {"facility_tax": 0.02}
            )
