"""Counting a group's capitals for a fleet (docs/fleets/scouting.md)."""

from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

from fleets import test_scouting
from fleets.helpers.scouting_message import layout
from fleets.models import (
    EveFleet,
    EveFleetScoutReport,
    EveFleetScoutRequest,
)
from fleets.test_scouting import SEDITION, STRANGERS, ScoutingTestCase
from intel.models import CapitalPilot, CapitalTarget
from notifications.types.fleets import render_scout_report

DREAD, CARRIER, TITAN = 485, 547, 30
CAPITALS = "intel.capitals"


class CapitalsTestCase(ScoutingTestCase):
    def setUp(self):
        features = {
            who: codes | ({CAPITALS} if who in ("fc", "scout") else set())
            for who, codes in test_scouting.FEATURES.items()
        }
        patcher = patch.object(test_scouting, "FEATURES", features)
        patcher.start()
        self.addCleanup(patcher.stop)
        super().setUp()
        self.patch(
            "intel.endpoints.capitals.common.can_use_feature",
            lambda user, code: code in features.get(user.username, ()),
        )
        self.target = CapitalTarget.objects.create(
            alliance_id=SEDITION, name="Sedition."
        )
        self.pilot(90000000, "Ann", [DREAD, CARRIER])
        self.pilot(90000001, "Bob", [DREAD], lost=[TITAN])
        self.pilot(5, "Cy Elsewhere", [DREAD])

    def pilot(self, pk, name, hulls, alliance=SEDITION, lost=(), idle=0):
        now = timezone.now()
        return CapitalPilot.objects.create(
            character_id=pk,
            name=name,
            alliance_id=alliance,
            corporation_name="Heavy Industries",
            hull_groups=hulls,
            lost_groups=list(lost),
            activity_checked_at=now,
            activity_month=(now.date() - timedelta(days=idle)).replace(day=1),
        )

    def capitals(self, who="fc"):
        (row,) = self.call(who).json()["requests"]
        return row

    def asked_capitals(self):
        answer = self.ask(f"capitals:{SEDITION}")
        self.assertEqual(200, answer.status_code, answer.content)
        return EveFleetScoutRequest.objects.get(
            eve_fleet=self.fleet, count_capitals=True
        ).pk

    def counted(self, *pilots, system="Siseide", **body):
        pk = self.asked_capitals()
        self.take(pk)
        answer = self.send(pk, *pilots, system=system, **body)
        self.assertEqual(200, answer.status_code, answer.content)
        return pk

    def earlier(self, days, count, **fields):
        """A fleet of ``days`` ago whose scout counted this many."""
        fleet = EveFleet.objects.create(
            created_by=self.users["strategic"],
            type="strategic",
            status="complete",
            objective=f"Fleet {days} days ago",
            start_time=timezone.now() - timedelta(days=days),
            **fields,
        )
        request = EveFleetScoutRequest.objects.create(
            eve_fleet=fleet,
            alliance_id=SEDITION,
            name="Sedition.",
            count_capitals=True,
        )
        report = EveFleetScoutReport.objects.create(
            request=request,
            solar_system_id=1,
            system_name="Auga",
            capitals=[
                {"id": n, "name": str(n), "group": "", "hulls": [DREAD]}
                for n in range(count)
            ],
        )
        EveFleetScoutReport.objects.filter(pk=report.pk).update(
            created_at=fleet.start_time
        )
        return fleet


class AskTests(CapitalsTestCase):
    def test_only_tracked_groups_are_offered(self):
        self.entity(STRANGERS, "Strangers", 900)
        self.entity(SEDITION, "Sedition.", 1)
        CapitalTarget.objects.create(
            alliance_id=7, name="Stopped", is_active=False
        )
        body = self.call("fc").json()
        self.assertEqual(
            [(f"capitals:{SEDITION}", True)],
            [(r["key"], r["count_capitals"]) for r in body["capital_groups"]],
        )
        self.assertEqual(2, len(body["groups"]))
        for alliance_id in (7, STRANGERS):
            self.assertEqual(
                400, self.ask(f"capitals:{alliance_id}").status_code
            )

    def test_an_owner_nearby_comes_first_then_the_last_counted(self):
        for pk, name in ((1, "Alpha"), (2, "Beta"), (3, "Gamma")):
            CapitalTarget.objects.create(alliance_id=pk, name=name)
        self.earlier(3, 4)
        self.timer(alliance_name="Gamma")
        rows = self.call("fc").json()["capital_groups"]
        self.assertEqual(
            ["Gamma", "Sedition.", "Alpha", "Beta"], [r["name"] for r in rows]
        )

    def test_a_group_asked_for_makes_room_for_the_next(self):
        for pk in range(1, 7):
            CapitalTarget.objects.create(alliance_id=pk, name=f"Group {pk}")
        self.earlier(3, 4)

        def offered():
            rows = self.call("fc").json()["capital_groups"]
            return [row["name"] for row in rows]

        self.assertEqual(
            ["Sedition.", "Group 1", "Group 2", "Group 3"], offered()
        )
        self.asked_capitals()
        self.assertEqual(
            ["Group 1", "Group 2", "Group 3", "Group 4"], offered()
        )

    def test_a_group_and_its_capitals_are_two_requests(self):
        self.entity(SEDITION, "Sedition.", 1)
        keys = (f"alliance:{SEDITION}", f"capitals:{SEDITION}")
        self.assertEqual(200, self.ask(*keys).status_code)
        self.assertEqual(2, self.fleet.scout_requests.count())
        self.assertEqual(409, self.ask(*keys).status_code)
        body = self.call("fc").json()
        self.assertEqual([], body["groups"] + body["capital_groups"])

    def test_who_may_not_see_capital_intel_gets_none_of_it(self):
        pk = self.counted(("Ann", SEDITION, "neutral"))
        body = self.call("strategic").json()
        self.assertEqual([], body["requests"])
        self.assertEqual([], body["capital_groups"])
        self.assertEqual(
            400, self.ask(f"capitals:{SEDITION}", who="strategic").status_code
        )
        self.assertEqual(
            404, self.call("strategic", path=f"/{pk}/pilots").status_code
        )
        self.send(pk, nobody=True)
        self.assertEqual(404, self.take(pk, "other_scout").status_code)


class CountTests(CapitalsTestCase):
    def test_the_known_pilots_in_local_are_counted(self):
        self.pilot(90000003, "Dee", [DREAD], alliance=STRANGERS)
        self.pilot(6, "Idle", [DREAD], idle=400)
        # Bob joined another alliance since; Dee is in it, as far as we knew,
        # but ESI says Sedition now.
        pk = self.counted(
            ("Ann", SEDITION, "neutral"),
            ("Bob", STRANGERS, "neutral"),
            ("Not a capital pilot", SEDITION, "neutral"),
            ("Dee", SEDITION, "neutral"),
        )
        found = self.capitals()["capitals"]
        self.assertEqual((2, 3), (found["count"], found["active"]))
        self.assertEqual("Siseide", found["system_name"])
        self.assertEqual(self.fleet.pk, found["fleet_id"])
        self.assertEqual(
            [
                {"group_id": DREAD, "count": 2},
                {"group_id": CARRIER, "count": 1},
            ],
            found["hulls"],
        )
        body = self.call("scout", path=f"/{pk}/pilots").json()
        self.assertTrue(body["count_capitals"])
        self.assertEqual(["Ann", "Dee"], [p["name"] for p in body["pilots"]])
        self.assertEqual([DREAD, CARRIER], body["pilots"][0]["hulls"])

    def test_names_are_enough_when_esi_is_down(self):
        pk = self.asked_capitals()
        self.take(pk)
        with patch(
            "fleets.helpers.scouting.summarize_local",
            lambda names: {"resolved": False},
        ):
            self.call(
                "scout",
                "post",
                f"/{pk}/reports",
                {"local": "ann\nBob\nStranger", "system": "Auga"},
            )
        found = self.capitals()["capitals"]
        self.assertEqual(2, found["count"])
        self.assertIn({"group_id": TITAN, "count": 1}, found["hulls"])

    def test_everyone_in_that_local_still_counts_for_the_group(self):
        self.entity(SEDITION, "Sedition.", 1)
        self.ask(f"alliance:{SEDITION}")
        group = self.fleet.scout_requests.get().pk
        self.take(group)
        self.send(group, ("Xan", SEDITION, "neutral"), system="Auga")
        self.counted(
            ("Ann", SEDITION, "neutral"), ("Yas", SEDITION, "neutral")
        )
        rows = {r["id"]: r for r in self.call("fc").json()["requests"]}
        self.assertEqual(
            [("Siseide", 2), ("Auga", 1)],
            [
                (row["system_name"], row["count"])
                for row in rows[group]["systems"]
            ],
        )


class HistoryTests(CapitalsTestCase):
    def test_while_waiting_the_last_fleets_count_shows(self):
        for days, count in ((20, 1), (9, 9), (5, 6), (3, 11)):
            last = self.earlier(days, count)
        self.asked_capitals()
        row = self.capitals()
        self.assertEqual([9, 6, 11], [r["count"] for r in row["history"]])
        self.assertEqual(
            (11, "Auga", last.pk, "Fleet 3 days ago"),
            tuple(
                row["capitals"][key]
                for key in ("count", "system_name", "fleet_id", "fleet_name")
            ),
        )
        self.assertIsNone(row["report"])

    def test_each_count_says_which_fleet_it_was_for(self):
        """Assistants are told nothing about a private fleet, found by id."""
        fleets = [self.earlier(days, 1).pk for days in (5, 3)]
        self.counted(("Ann", SEDITION, "neutral"))
        self.assertEqual(
            [*fleets, self.fleet.pk],
            [r["fleet_id"] for r in self.capitals()["history"]],
        )

    def test_the_result_stands_next_to_earlier_fleets(self):
        self.earlier(3, 11)
        self.counted(("Ann", SEDITION, "neutral"))
        row = self.capitals()
        self.assertEqual([11, 1], [r["count"] for r in row["history"]])
        self.assertEqual(self.fleet.pk, row["capitals"]["fleet_id"])

    def test_no_sign_of_them(self):
        self.earlier(3, 11)
        self.counted(nobody=True)
        row = self.capitals()
        self.assertEqual([11, 0], [r["count"] for r in row["history"]])
        self.assertEqual("", row["capitals"]["system_name"])

    def test_a_private_fleets_count_stays_private(self):
        self.earlier(3, 11, invite_only=True)
        self.asked_capitals()
        row = self.capitals()
        self.assertEqual(([], None), (row["history"], row["capitals"]))
        self.assertEqual([], self.pilot_list()["scouted"])

    def pilot_list(self):
        from app.testing import make_token

        return self.client.get(
            f"/api/intel/capitals/targets/{SEDITION}/pilots",
            headers={
                "Authorization": f"Bearer {make_token(self.users['fc'])}"
            },
        ).json()

    def test_the_groups_page_lists_each_fleets_count(self):
        self.earlier(9, 9)
        last = self.earlier(3, 11)
        rows = self.pilot_list()["scouted"]
        self.assertEqual([11, 9], [row["count"] for row in rows])
        self.assertEqual(
            (last.pk, "Auga"), (rows[0]["fleet_id"], rows[0]["system_name"])
        )


class DiscordTests(CapitalsTestCase):
    def test_the_fcs_message_says_how_many_and_in_what(self):
        with patch("notifications.service.notify_user") as notify:
            self.counted(
                ("Ann", SEDITION, "neutral"), ("Bob", SEDITION, "neutral")
            )
        sent = render_scout_report(notify.call_args.args[2])
        self.assertEqual(
            "Capitals, Sedition.: 2 capital pilots in Siseide", sent["title"]
        )
        self.assertEqual("2 Dreads\n1 Carriers\n1 Titans", sent["body"])

    def test_recons_post_tells_the_two_requests_apart(self):
        self.entity(SEDITION, "Sedition.", 1)
        self.ask(f"alliance:{SEDITION}")
        self.counted(("Ann", SEDITION, "neutral"))
        requests = list(self.fleet.scout_requests.all())
        reports = list(EveFleetScoutReport.objects.all())
        post = str(
            layout(self.fleet, requests, reports, over=False, results=True)
        )
        self.assertIn("**Sedition.**", post)
        self.assertIn(
            "**Capitals, Sedition.** 1 capital pilot in Siseide", post
        )
