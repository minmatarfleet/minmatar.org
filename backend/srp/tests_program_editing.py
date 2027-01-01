from django.contrib.auth.models import Group, User
from django.db.models import signals
from django.test import Client
from django.urls import reverse
from eveuniverse.models import EveCategory, EveGroup, EveType

from app.test import TestCase
from app.testing import make_token
from groups.helpers.feature_access import clear_feature_cache
from srp.models import (
    EveFleetShipReimbursement,
    ReimbursementAmountChange,
    ShipReimbursementProgram,
    ShipReimbursementProgramAmount,
)
from users.helpers import add_user_permission

BASE = "/api/srp/programs"


class SrpProgramEditingTestCase(TestCase):
    def setUp(self):
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        super().setUp()
        self.client = Client()
        category = EveCategory.objects.create(
            id=6, name="Ship", published=True
        )
        group = EveGroup.objects.create(
            id=25, name="Frigate", eve_category=category, published=True
        )
        self.ship = EveType.objects.create(
            id=587, name="Rifter", eve_group=group, published=True
        )
        self.program = ShipReimbursementProgram.objects.create(
            eve_type=self.ship
        )
        ShipReimbursementProgramAmount.objects.create(
            program=self.program, srp_value=1_000_000
        )

    def _auth(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {make_token(self.user)}"}

    def _grant(self):
        add_user_permission(self.user, "change_shipreimbursementprogram")
        clear_feature_cache()

    def _grant_view(self):
        add_user_permission(self.user, "view_evefleetshipreimbursement")
        self._grant()

    def _claim(self, status, amount):
        return EveFleetShipReimbursement.objects.create(
            external_killmail_link="x",
            status=status,
            killmail_id=1,
            character_id=1,
            character_name="Pilot",
            primary_character_id=1,
            primary_character_name="Pilot",
            amount=amount,
            ship_name="Rifter",
            ship_type_id=self.ship.id,
        )

    def _post(self, path, body=None):
        return self.client.post(
            f"{BASE}/{path}" if path else BASE,
            body or {},
            content_type="application/json",
            **self._auth(),
        )

    def test_set_amount_requires_permission(self):
        response = self._post(f"{self.program.id}/amount", {"srp_value": 5})
        self.assertEqual(403, response.status_code)
        self.assertEqual(1, self.program.amounts.count())

    def test_set_amount_appends_history(self):
        self._grant()
        response = self._post(
            f"{self.program.id}/amount", {"srp_value": 2_500_000}
        )
        self.assertEqual(200, response.status_code)
        self.assertEqual(2, self.program.amounts.count())
        latest = self.program.amounts.order_by("-created_at", "-id").first()
        self.assertEqual(2_500_000, latest.srp_value)

    def test_set_amount_rejects_negative_and_unknown(self):
        self._grant()
        negative = self._post(f"{self.program.id}/amount", {"srp_value": -1})
        self.assertEqual(400, negative.status_code)
        unknown = self._post("9999/amount", {"srp_value": 1})
        self.assertEqual(404, unknown.status_code)

    def test_recalculate_requires_permission(self):
        preview = self.client.get(f"{BASE}/recalculate", **self._auth())
        self.assertEqual(403, preview.status_code)
        self.assertEqual(403, self._post("recalculate").status_code)

    def test_preview_then_apply(self):
        self._grant()
        pending = self._claim("pending", 500_000)
        rejected = self._claim("rejected", 500_000)
        preview = self.client.get(f"{BASE}/recalculate", **self._auth())
        self.assertEqual(200, preview.status_code)
        body = preview.json()
        self.assertEqual(1, body["outstanding_count"])
        self.assertEqual(1, body["changed_count"])
        self.assertEqual(500_000, body["current_total"])
        self.assertEqual(1_000_000, body["new_total"])
        pending.refresh_from_db()
        self.assertEqual(500_000, pending.amount)

        applied = self._post("recalculate")
        self.assertEqual(200, applied.status_code)
        self.assertEqual(1, applied.json()["updated"])
        pending.refresh_from_db()
        rejected.refresh_from_db()
        self.assertEqual(1_000_000, pending.amount)
        self.assertEqual(500_000, rejected.amount)

    def test_programs_list_counts_open_and_stale_requests(self):
        self._grant_view()
        self._claim("pending", 500_000)
        self._claim("approved", 1_000_000)
        self._claim("rejected", 500_000)
        response = self.client.get(BASE, **self._auth())
        self.assertEqual(200, response.status_code)
        row = response.json()[0]
        self.assertEqual(1, row["open_requests"])
        self.assertEqual(1, row["stale_requests"])

    def test_hull_preview_lists_only_stale_requests(self):
        self._grant()
        stale = self._claim("pending", 500_000)
        self._claim("pending", 1_000_000)
        preview = self.client.get(
            f"{BASE}/recalculate?ship_type_id={self.ship.id}", **self._auth()
        )
        self.assertEqual(200, preview.status_code)
        body = preview.json()
        self.assertEqual(1, body["outstanding_count"])
        self.assertEqual([stale.id], [c["id"] for c in body["changes"]])
        self.assertEqual(1, body["changes"][0]["character_id"])
        other = self.client.get(
            f"{BASE}/recalculate?ship_type_id=999", **self._auth()
        )
        self.assertEqual(0, other.json()["changed_count"])

    def test_hull_pay_rewrites_only_that_hull(self):
        self._grant()
        stale = self._claim("pending", 500_000)
        other_hull = self._claim("pending", 500_000)
        other_hull.ship_type_id = 999
        other_hull.save()
        applied = self._post(f"recalculate?ship_type_id={self.ship.id}")
        self.assertEqual(200, applied.status_code)
        self.assertEqual(1, applied.json()["updated"])
        stale.refresh_from_db()
        other_hull.refresh_from_db()
        self.assertEqual(1_000_000, stale.amount)
        self.assertEqual(500_000, other_hull.amount)

    def test_an_approved_claim_keeps_its_amount(self):
        self._grant_view()
        approved = self._claim("approved", 500_000)
        url = f"{BASE}/recalculate"
        hull = f"?ship_type_id={self.ship.id}"
        for query in ("", hull):
            body = self.client.get(url + query, **self._auth()).json()
            self.assertEqual(0, body["outstanding_count"], query)
            self.assertEqual([], body["changes"], query)
            applied = self._post(f"recalculate{query}")
            self.assertEqual(0, applied.json()["updated"], query)
        self.assertEqual(
            0, self._post(f"recalculate/keep{hull}").json()["updated"]
        )
        approved.refresh_from_db()
        self.assertEqual(500_000, approved.amount)
        self.assertIsNone(approved.reimbursement_program_amount_id)
        row = self.client.get(BASE, **self._auth()).json()[0]
        self.assertEqual((0, 0), (row["open_requests"], row["stale_requests"]))

    def test_a_changed_amount_is_logged(self):
        self._grant()
        for query in ("", f"?ship_type_id={self.ship.id}"):
            claim = self._claim("pending", 500_000)
            self._claim("pending", 1_000_000)
            self._post(f"recalculate{query}")
            # Again changes nothing, so it logs nothing.
            self._post(f"recalculate{query}")
            change = claim.amount_changes.get()
            self.assertEqual(500_000, change.old_amount)
            self.assertEqual(1_000_000, change.new_amount)
            self.assertEqual(self.user, change.changed_by)
        self.assertEqual(2, ReimbursementAmountChange.objects.count())

    def test_a_hull_srp_dropped_pays_nothing_and_is_logged(self):
        self._grant()
        claim = self._claim("pending", 500_000)
        self.program.delete()
        self._post("recalculate")
        claim.refresh_from_db()
        self.assertEqual(0, claim.amount)
        self.assertEqual(500_000, claim.amount_changes.get().old_amount)

    def test_admin_actions_leave_decided_claims_alone(self):
        self.user.is_staff = True
        self.make_superuser()
        pending = self._claim("pending", 500_000)
        decided = [
            self._claim(status, 500_000)
            for status in ("approved", "rejected", "withdrawn")
        ]
        self.client.force_login(self.user)
        url = reverse("admin:srp_evefleetshipreimbursement_changelist")
        for action in (
            "recalculate_selected_amounts",
            "refresh_all_outstanding",
        ):
            EveFleetShipReimbursement.objects.update(amount=500_000)
            response = self.client.post(
                url,
                {
                    "action": action,
                    "_selected_action": [pending.id, *[c.id for c in decided]],
                },
                follow=True,
            )
            self.assertEqual(200, response.status_code)
            self.assertEqual(1, response.context["outstanding_count"])
            pending.refresh_from_db()
            self.assertEqual(1_000_000, pending.amount)
            for claim in decided:
                claim.refresh_from_db()
                self.assertEqual(500_000, claim.amount, claim.status)
        page = self.client.get(f"{url}{pending.id}/change/")
        self.assertContains(page, "500,000 to 1,000,000 ISK")

    def test_keep_filed_amounts_clears_the_stale_count(self):
        self._grant_view()
        stale = self._claim("pending", 500_000)
        kept = self._post(f"recalculate/keep?ship_type_id={self.ship.id}")
        self.assertEqual(200, kept.status_code)
        self.assertEqual(1, kept.json()["updated"])
        stale.refresh_from_db()
        self.assertEqual(500_000, stale.amount)
        row = self.client.get(BASE, **self._auth()).json()[0]
        self.assertEqual(1, row["open_requests"])
        self.assertEqual(0, row["stale_requests"])
        # A new amount makes the kept request stale again.
        self._post(f"{self.program.id}/amount", {"srp_value": 2_000_000})
        row = self.client.get(BASE, **self._auth()).json()[0]
        self.assertEqual(1, row["stale_requests"])

    def test_keep_requires_permission(self):
        response = self._post(f"recalculate/keep?ship_type_id={self.ship.id}")
        self.assertEqual(403, response.status_code)

    def test_add_hull(self):
        self._grant()
        slasher = EveType.objects.create(
            id=585,
            name="Slasher",
            eve_group=self.ship.eve_group,
            published=True,
        )
        response = self._post("", {"eve_type_id": 585, "srp_value": 800_000})
        self.assertEqual(200, response.status_code)
        program = ShipReimbursementProgram.objects.get(eve_type=slasher)
        self.assertEqual(800_000, program.amounts.get().srp_value)
        again = self._post("", {"eve_type_id": 585, "srp_value": 1})
        self.assertEqual(400, again.status_code)

    def test_add_hull_rejects_non_ships_and_needs_permission(self):
        self.assertEqual(
            403,
            self._post("", {"eve_type_id": 587, "srp_value": 1}).status_code,
        )
        self._grant()
        category = EveCategory.objects.create(
            id=4, name="Material", published=True
        )
        group = EveGroup.objects.create(
            id=18, name="Mineral", eve_category=category, published=True
        )
        EveType.objects.create(
            id=34, name="Tritanium", eve_group=group, published=True
        )
        response = self._post("", {"eve_type_id": 34, "srp_value": 1})
        self.assertEqual(400, response.status_code)

    def _patch(self, program_id, body):
        return self.client.patch(
            f"{BASE}/{program_id}",
            body,
            content_type="application/json",
            **self._auth(),
        )

    def test_fleet_role_change_needs_permission(self):
        response = self._patch(self.program.id, {"fleet_role": "cynos"})
        self.assertEqual(403, response.status_code)
        self.program.refresh_from_db()
        self.assertEqual("", self.program.fleet_role)

    def test_fleet_role_change(self):
        self._grant_view()
        listed = self.client.get(BASE, **self._auth()).json()
        self.assertEqual("fleet-support", listed[0]["fleet_role"])
        response = self._patch(self.program.id, {"fleet_role": "cynos"})
        self.assertEqual(200, response.status_code)
        listed = self.client.get(BASE, **self._auth()).json()
        self.assertEqual("cynos", listed[0]["fleet_role"])

    def test_fleet_role_change_rejects_unknown(self):
        self._grant()
        self.assertEqual(
            422,
            self._patch(
                self.program.id, {"fleet_role": "electronic-warfare"}
            ).status_code,
        )
        self.assertEqual(
            404, self._patch(9999, {"fleet_role": "cynos"}).status_code
        )

    def test_added_hull_takes_the_role_given_or_its_class(self):
        self._grant()
        logistics = EveGroup.objects.create(
            id=832,
            name="Logistics",
            eve_category_id=6,
            published=True,
        )
        for type_id, name in ((11987, "Guardian"), (11985, "Basilisk")):
            EveType.objects.create(
                id=type_id, name=name, eve_group=logistics, published=True
            )
        self._post("", {"eve_type_id": 11987, "srp_value": 1})
        self._post(
            "",
            {"eve_type_id": 11985, "srp_value": 1, "fleet_role": "damage"},
        )
        roles = dict(
            ShipReimbursementProgram.objects.values_list(
                "eve_type_id", "fleet_role"
            )
        )
        self.assertEqual("remote-repair", roles[11987])
        self.assertEqual("damage", roles[11985])
