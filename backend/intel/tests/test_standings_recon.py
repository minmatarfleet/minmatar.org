"""Recon fills in what they find on Affiliations, and nothing else (#4191)."""

from __future__ import annotations

from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.db import connection
from django.test.utils import CaptureQueriesContext

from app.testing import auth_headers
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from intel.models import (
    IntelAffiliation,
    IntelBloc,
    IntelEntity,
    IntelRecord,
    IntelStanding,
)
from intel.tests.test_standings_api import BASE, FOE, PET, StandingsTestCase
from tribes.models import TribeGroupMembership

SEARCH = "intel.endpoints.standings.get_search"
GROUP = f"/alliance/{FOE}"
FILLED = ["structure", "staging", "ship_cache", "note"]
FORMS = {
    "structure": {"system_id": 30002537, "type_id": 35833},
    "staging": {"system_id": 30002537, "purpose": "main"},
    "ship_cache": {"system_id": 30002537, "ships": ""},
    "note": {"text": "They form at 19:00"},
    "agreement": {"agreement": "other", "blue": False, "text": "A border"},
    "contact": {"pilot": "Nobody"},
}


class ReconMixin:
    def setUp(self):
        super().setUp()
        self.recon = self.member("recon", "intel.scouts")
        SyncCommand().handle()
        clear_feature_cache()
        # The intel team: staff who review who flies for whom.
        self.reviewer = self.member("reviewer")
        self.reviewer.user_permissions.add(
            Permission.objects.get(codename="change_intelaffiliation")
        )
        self.reviewer = User.objects.get(pk=self.reviewer.pk)

    def note(self, writer, audience="fleet_commanders", **fields):
        return self.record(audience, writer=writer, text="Old", **fields)

    def patch_note(self, user, record, **body):
        return self.call(
            "patch",
            f"/records/{record.id}",
            user,
            {"audience": "fleet_commanders", "text": "New", **body},
        )


class RolesTests(ReconMixin, StandingsTestCase):
    def test_what_each_role_is_offered(self):
        everything = list(IntelRecord.Kind.values)
        two = ["alliance", "fleet_commanders"]
        three = [*two, "diplomats"]
        for user, can_edit, adds, saves_for in (
            (self.pilot, False, [], []),
            (self.recon, False, FILLED, two),
            (self.fc, True, everything, three),
            (self.diplomat, True, everything, three),
            (self.reviewer, True, everything, three),
        ):
            with self.subTest(user.username):
                page = self.page(user)
                self.assertEqual(page["can_edit"], can_edit)
                self.assertEqual(self.listed(user)["can_edit"], can_edit)
                self.assertCountEqual(page["adds"], adds)
                self.assertEqual(page["saves_for"], saves_for)

    def test_recon_reads_what_is_for_fleet_commanders_and_no_more(self):
        self.note(self.fc)
        self.note(self.diplomat, "diplomats")
        [seen] = self.page(self.recon)["records"]
        self.assertEqual(seen["audience"], "fleet_commanders")
        self.assertFalse(seen["can_change"])
        self.assertEqual(self.page(self.pilot)["records"], [])

    def test_recon_adds_only_what_they_find(self):
        for kind, fields in FORMS.items():
            body = {"kind": kind, "audience": "fleet_commanders", **fields}
            status = self.call(
                "post", f"{GROUP}/records", self.recon, body
            ).status_code
            with self.subTest(kind):
                if kind in FILLED:
                    # Without the map or ships the form is refused as a form.
                    self.assertIn(status, (200, 400))
                else:
                    self.assertEqual(status, 403)
        note = {"kind": "note", "text": "x"}
        for audience, status in (
            ("alliance", 200),
            ("fleet_commanders", 200),
            ("diplomats", 403),
        ):
            answer = self.call(
                "post",
                f"{GROUP}/records",
                self.recon,
                {**note, "audience": audience},
            )
            self.assertEqual(answer.status_code, status, audience)
        self.assertFalse(
            IntelRecord.objects.filter(audience="diplomats").exists()
        )

    def test_the_rest_is_refused_to_recon(self):
        pact = self.record("alliance", "agreement", agreement="other")
        bloc = IntelBloc.objects.create(
            name="Foes", anchor=self.foe, manual=True
        )
        pet = IntelEntity.objects.create(
            kind="alliance", eve_id=PET, name="Pets"
        )
        link = IntelAffiliation.objects.create(
            entity=pet, bloc=bloc, relation="pet"
        )
        for method, path, body in (
            ("put", GROUP, {"standing": "friend"}),
            ("delete", GROUP, None),
            ("post", f"{GROUP}/read", None),
            ("post", f"/records/{pact.id}/end", None),
            ("post", "/campaign", {"campaign_id": 1}),
        ):
            answer = self.call(method, path, self.recon, body)
            self.assertEqual(answer.status_code, 403, (method, path))
        answer = self.client.post(
            f"/api/intel/affiliations/{link.id}/decision",
            data={"status": "confirmed"},
            content_type="application/json",
            **auth_headers(self.recon),
        )
        self.assertEqual(answer.status_code, 403)
        self.assertFalse(IntelStanding.objects.exists())

    def test_recon_changes_and_removes_only_their_own(self):
        mine, theirs = self.note(self.recon), self.note(self.fc)
        self.assertEqual(self.patch_note(self.recon, mine).status_code, 200)
        self.assertEqual(self.patch_note(self.recon, theirs).status_code, 403)
        refused = self.patch_note(self.recon, mine, audience="diplomats")
        self.assertEqual(refused.status_code, 403)
        for record, status in ((theirs, 403), (mine, 200)):
            path = f"/records/{record.id}"
            self.assertEqual(
                self.call("delete", path, self.recon).status_code, status
            )
        theirs.refresh_from_db()
        self.assertEqual(theirs.text, "Old")
        self.assertEqual(self.patch_note(self.fc, theirs).status_code, 200)

    def test_what_a_diplomat_kept_stays_kept(self):
        record = self.note(self.recon, "diplomats")
        answer = self.patch_note(self.recon, record, audience="alliance")
        self.assertEqual(answer.status_code, 403)
        [row] = self.page(self.recon)["records"]
        self.assertFalse(row["can_change"])

    def test_who_left_recon_only_reads(self):
        record = self.note(self.recon)
        TribeGroupMembership.objects.filter(user=self.recon).delete()
        clear_feature_cache()
        self.assertEqual(self.patch_note(self.recon, record).status_code, 403)
        [row] = self.page(self.recon)["records"]
        self.assertFalse(row["can_change"])


class NoStandingYetTests(ReconMixin, StandingsTestCase):
    def names(self, user):
        return [
            (g["name"], g["standing"], g["stagings"], g["structures"])
            for g in self.listed(user)["groups"]
        ]

    def test_a_group_with_only_something_saved_is_listed(self):
        self.assertEqual(self.names(self.recon), [])
        self.record(
            "fleet_commanders",
            "staging",
            writer=self.recon,
            system_name="Amamake",
        )
        row = ("Foes", None, ["Amamake"], 0)
        for user in (self.recon, self.fc, self.diplomat):
            self.assertEqual(self.names(user), [row])
        self.assertEqual(self.names(self.pilot), [])

    def test_a_secret_group_is_no_hint(self):
        self.record("diplomats", writer=self.diplomat)
        self.assertEqual(len(self.names(self.diplomat)), 1)
        for user in (self.recon, self.fc, self.pilot):
            self.assertEqual(self.names(user), [])

    def test_part_of_the_name_gives_no_hint_of_a_secret_group(self):
        def found(user):
            with patch(f"{SEARCH}.groups_named", return_value=[]):
                answer = self.client.get(
                    f"{BASE}/search", {"q": "foe"}, **auth_headers(user)
                )
            return [r["name"] for r in answer.json()["results"]]

        IntelEntity.objects.update(sightings=0)
        self.record("diplomats", writer=self.diplomat)
        self.assertEqual(found(self.recon), [])
        self.note(self.fc)
        self.assertEqual(found(self.recon), ["Foes"])
        self.assertEqual(found(self.pilot), [])

    def test_every_group_in_an_agreement_is_listed_once(self):
        other = IntelEntity.objects.create(
            kind="alliance", eve_id=PET, name="Others"
        )
        for _ in range(2):
            pact = self.record("alliance", "agreement", agreement="other")
            pact.parties.add(other)
        IntelStanding.objects.create(entity=other, standing="friend")
        self.assertEqual(
            self.names(self.pilot),
            [("Foes", None, [], 0), ("Others", "friend", [], 0)],
        )

    def test_they_cost_no_more_queries(self):
        def fill(number):
            entity = IntelEntity.objects.create(
                kind="alliance", eve_id=99000600 + number, name=f"N{number}"
            )
            IntelRecord.objects.create(
                entity=entity, kind="note", audience="alliance"
            )

        def cost():
            clear_feature_cache()
            with CaptureQueriesContext(connection) as queries:
                self.listed(self.pilot)
            return len(queries)

        fill(1)
        before = cost()
        for number in range(2, 6):
            fill(number)
        self.assertEqual(len(self.names(self.pilot)), 5)
        self.assertEqual(cost(), before)
