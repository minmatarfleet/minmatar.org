from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.testing import auth_headers
from intel.endpoints.capitals import post_target
from intel.models import (
    CapitalPilot,
    CapitalSighting,
    CapitalTarget,
    IntelAffiliation,
    IntelBloc,
    IntelEntity,
)
from tribes.models import Tribe, TribeGroup, TribeGroupMembership

BASE = "/api/intel/capitals"


def months_ago(days):
    return (timezone.now().date() - timedelta(days=days)).replace(day=1)


@patch.object(post_target, "names_for", return_value={})
class CapitalApiTests(TestCase):
    def setUp(self):
        self.fc = User.objects.create(username="fc", is_superuser=True)
        self.pilot = User.objects.create(username="line")
        self.target = CapitalTarget.objects.create(alliance_id=1, name="Foes")

    def seen(self, character_id, alliance_id, active_days=0, checked=True):
        pilot = CapitalPilot.objects.create(
            character_id=character_id,
            name=f"Pilot {character_id}",
            alliance_id=alliance_id,
            activity_month=months_ago(active_days),
            activity_checked_at=timezone.now() if checked else None,
            hull_groups=[485],
        )
        CapitalSighting.objects.create(
            pilot=pilot,
            killmail_id=character_id,
            ship_type_id=19720,
            group_id=485,
            killed_at=timezone.now(),
            alliance_id=1,
        )
        return pilot

    def get(self, path, user):
        return self.client.get(BASE + path, **auth_headers(user))

    def post(self, path, body, user):
        return self.client.post(
            BASE + path,
            body,
            content_type="application/json",
            **auth_headers(user),
        )

    def test_everyone_else_is_refused_everywhere(self, _):
        responses = [
            self.get("/targets", self.pilot),
            self.get("/targets/1/pilots", self.pilot),
            self.post("/targets", {"name": "X"}, self.pilot),
            self.post("/check", {"text": "Pilot 1"}, self.pilot),
            self.client.delete(
                f"{BASE}/targets/1", **auth_headers(self.pilot)
            ),
        ]
        self.assertEqual([r.status_code for r in responses], [403] * 5)

    def test_a_fleet_commander_tribe_member_may_look(self, _):
        tribe = Tribe.objects.create(slug="pulse", name="Pulse")
        group = TribeGroup.objects.create(
            tribe=tribe, code="pulse.fleet-commanders", name="FCs"
        )
        call_command("sync_pilot_features", verbosity=0)
        TribeGroupMembership.objects.create(
            user=self.pilot,
            tribe_group=group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        self.assertEqual(self.get("/targets", self.pilot).status_code, 200)

    def queries(self, path):
        with CaptureQueriesContext(connection) as context:
            self.assertEqual(self.get(path, self.fc).status_code, 200)
        return len(context)

    def test_the_lists_cost_no_query_per_row(self, _):
        self.seen(11, 1)
        # The first reads fill the gate and bloc caches.
        for path in ("/targets", "/targets/1/pilots"):
            self.queries(path)
        before = [
            self.queries(path) for path in ("/targets", "/targets/1/pilots")
        ]
        for number in range(2, 5):
            CapitalTarget.objects.create(alliance_id=number, name=f"F{number}")
            self.seen(10 + number, 1)
            self.seen(20 + number, number)
        after = [
            self.queries(path) for path in ("/targets", "/targets/1/pilots")
        ]
        self.assertEqual(after, before)

    def test_the_overview_looks_up_no_names(self, names):
        self.seen(11, 1)
        self.assertEqual(self.get("/targets", self.fc).status_code, 200)
        names.assert_not_called()

    def test_counts_by_status_and_hull(self, _):
        self.seen(11, 1)
        self.seen(12, 1, active_days=400)
        self.seen(13, 1, checked=False)
        self.seen(14, 2)  # left
        row = self.get("/targets", self.fc).json()["targets"][0]
        self.assertEqual(
            (row["pilots"], row["active"], row["inactive"], row["pending"]),
            (3, 1, 1, 1),
        )
        self.assertEqual(row["hulls"], {"485": 3})
        self.assertTrue(row["partial"])

    def test_leavers_are_listed_apart(self, _):
        CapitalTarget.objects.update(synced_on="2026-12-09")
        self.seen(11, 1)
        self.seen(14, 2)
        body = self.get("/targets/1/pilots", self.fc).json()
        self.assertEqual([p["character_id"] for p in body["pilots"]], [11])
        self.assertEqual([p["character_id"] for p in body["moved_on"]], [14])
        self.assertEqual(body["synced_on"], "2026-12-09")

    def test_local_check_finds_known_pilots_whatever_the_case(self, _):
        self.seen(11, 1)
        body = self.post(
            "/check", {"text": "pilot 11\nNobody"}, self.fc
        ).json()
        self.assertEqual(body["names"], 2)
        self.assertEqual([p["character_id"] for p in body["pilots"]], [11])

    def esi(self, found=None, name="Bad Guys"):
        client = patch.object(post_target, "EsiClient").start().return_value
        self.addCleanup(patch.stopall)
        client.resolve_universe_ids.return_value.results.return_value = (
            {"alliances": [{"id": found, "name": name}]} if found else {}
        )
        return client

    def test_adds_an_alliance_by_name(self, _):
        client = self.esi(found=55)
        response = self.post("/targets", {"name": "Bad Guys"}, self.fc)
        self.assertEqual(response.json(), {"added": ["Bad Guys"]})
        target = CapitalTarget.objects.get(alliance_id=55)
        self.assertEqual(target.name, "Bad Guys")
        client.get_alliance.assert_not_called()

    def test_refuses_an_unknown_name_and_our_own_alliance(self, _):
        self.esi()
        self.assertEqual(
            self.post("/targets", {"name": "Nope"}, self.fc).status_code, 400
        )
        self.esi(found=99011978)
        self.assertEqual(
            self.post("/targets", {"name": "Us"}, self.fc).status_code, 400
        )
        self.assertEqual(CapitalTarget.objects.count(), 1)

    def test_says_when_esi_is_the_problem(self, _):
        client = self.esi()
        client.resolve_universe_ids.return_value.success.return_value = False
        response = self.post("/targets", {"name": "Bad Guys"}, self.fc)
        self.assertEqual(response.status_code, 400)
        self.assertIn("ESI", response.json()["detail"])

    def test_adds_the_anchor_and_confirmed_alliances_of_a_bloc(self, _):
        client = self.esi()
        anchor = IntelEntity.objects.create(
            kind="alliance", eve_id=60, name="Anchor"
        )
        bloc = IntelBloc.objects.create(name="Bloc", anchor=anchor)
        for eve_id, status in ((61, "confirmed"), (62, "suggested")):
            IntelAffiliation.objects.create(
                bloc=bloc,
                entity=IntelEntity.objects.create(
                    kind="alliance", eve_id=eve_id
                ),
                relation="pet",
                status=status,
                source="manual",
            )
        IntelAffiliation.objects.create(
            bloc=bloc,
            entity=IntelEntity.objects.create(
                kind="alliance", eve_id=63, name="Former"
            ),
            relation="pet",
            status="confirmed",
            source="manual",
            ended=True,
        )
        with patch.object(post_target, "names_for", return_value={61: "Pet"}):
            self.post("/targets", {"bloc_id": bloc.pk}, self.fc)
        self.assertEqual(
            sorted(
                CapitalTarget.objects.values_list("alliance_id", flat=True)
            ),
            [1, 60, 61],
        )
        self.assertFalse(CapitalTarget.objects.filter(alliance_id=63).exists())
        self.assertEqual(
            CapitalTarget.objects.get(alliance_id=60).name, "Anchor"
        )
        client.get_alliance.assert_not_called()

    def test_adding_again_keeps_what_was_read(self, _):
        CapitalTarget.objects.filter(alliance_id=1).update(
            is_active=False, history_complete=True
        )
        self.esi(found=1)
        self.post("/targets", {"name": "Foes"}, self.fc)
        self.target.refresh_from_db()
        self.assertTrue(self.target.is_active)
        self.assertTrue(self.target.history_complete)

    def test_the_list_names_corporations_from_what_the_job_stored(self, _):
        pilot = self.seen(11, 1)
        pilot.corporation_name = "Corp Nine"
        pilot.alliance_name = "Foes"
        pilot.save()
        with patch("intel.affiliations.names.esi_names") as esi:
            rows = self.get("/targets/1/pilots", self.fc).json()["pilots"]
        esi.assert_not_called()
        self.assertEqual(rows[0]["corporation_name"], "Corp Nine")
        self.assertEqual(rows[0]["alliance_name"], "Foes")

    def test_stopping_a_target_records_who_and_when(self, _):
        self.client.delete(f"{BASE}/targets/1", **auth_headers(self.fc))
        self.target.refresh_from_db()
        self.assertEqual(self.target.stopped_by, self.fc)
        self.assertIsNotNone(self.target.stopped_at)

    def test_tracking_again_no_longer_reads_as_stopped(self, _):
        self.client.delete(f"{BASE}/targets/1", **auth_headers(self.fc))
        self.esi(found=1)
        self.post("/targets", {"name": "Foes"}, self.fc)
        self.target.refresh_from_db()
        self.assertTrue(self.target.is_active)
        self.assertIsNone(self.target.stopped_by)
        self.assertIsNone(self.target.stopped_at)

    def test_an_intel_scout_may_look(self, _):
        tribe = Tribe.objects.get_or_create(
            slug="intel", defaults={"name": "Intel"}
        )[0]
        group = TribeGroup.objects.get_or_create(
            code="intel.scouts", defaults={"tribe": tribe, "name": "Scouts"}
        )[0]
        call_command("sync_pilot_features", verbosity=0)
        TribeGroupMembership.objects.create(
            user=self.pilot,
            tribe_group=group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        self.assertEqual(self.get("/targets", self.pilot).status_code, 200)

    def test_removing_a_target_keeps_its_pilots(self, _):
        self.seen(11, 1)
        response = self.client.delete(
            f"{BASE}/targets/1", **auth_headers(self.fc)
        )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(CapitalPilot.objects.count(), 1)
        self.assertEqual(self.get("/targets", self.fc).json()["targets"], [])
