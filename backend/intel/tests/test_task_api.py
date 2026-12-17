"""The intel task API: who may call it and what it tells each viewer."""

from datetime import datetime, timedelta, timezone as dt_timezone
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from app.testing import auth_headers
from eveonline.models import EveCharacter
from eveonline.helpers.characters import set_primary_character
from groups.helpers.feature_access import (
    can_use_feature,
    clear_feature_cache,
)
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import AffiliationType, UserAffiliation
from intel.constants import INTEL_SCOUTS_CODE
from intel.models import IntelReport, IntelTask
from intel.services import tasks
from structures.models import EveStructure, EveStructureTimer
from structures.reported import ReportDetails, record_report
from tribes.models import Tribe, TribeGroup, TribeGroupMembership
from universe.access import visible_structures

from .test_task_rules import AMAMAKE, TaskTestCase, user_with

SECRET = "ZZSECRETFORT"
LABEL = "Amamake Astrahus ZZTYPEDLABEL"
ASTRAHUS = 35832


class TaskApiTestCase(TaskTestCase):
    def get(self, path, user=None):
        headers = auth_headers(user) if user else {}
        return self.client.get(f"/api/intel/tasks{path}", **headers)

    def post(self, path, user=None, body=None):
        headers = auth_headers(user) if user else {}
        return self.client.post(
            f"/api/intel/tasks{path}",
            body or {},
            content_type="application/json",
            **headers,
        )

    def task_for(self, user, task):
        response = self.get("", user)
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        rows = [r for r in data["open"] + data["done"] if r["id"] == task.pk]
        return rows[0]

    def hidden_structure(self):
        """A private row: no scout or FC here can see it."""
        return EveStructure.objects.create(
            id=1000000000001,
            system_id=AMAMAKE,
            system_name="Amamake",
            type_id=ASTRAHUS,
            type_name="Astrahus",
            name=SECRET,
            visibility=EveStructure.VISIBILITY_PRIVATE,
        )

    def timer(self, **kwargs):
        kwargs.setdefault("name", SECRET)
        return EveStructureTimer.objects.create(
            state="armor",
            type="astrahus",
            timer=timezone.now(),
            system_name="Amamake",
            **kwargs,
        )

    def join_alliance(self, user):
        affiliation, _ = AffiliationType.objects.get_or_create(
            name="Alliance",
            defaults={
                "group": Group.objects.get_or_create(name="Alliance")[0],
                "priority": 10,
            },
        )
        UserAffiliation.objects.create(user=user, affiliation=affiliation)


class AccessTests(TaskApiTestCase):
    def calls(self, task, user=None):
        return [
            self.get("", user),
            self.post(
                "",
                user,
                {"kind": "scan_system", "system_names": ["Amamake"]},
            ),
            *[
                self.post(f"/{task.pk}/actions/{action}", user)
                for action in ("take", "hand_back", "done", "cancel")
            ],
            self.post(f"/{task.pk}/notes", user, {"note": "x"}),
            self.get("/activity", user),
        ]

    def test_anonymous_gets_401(self):
        task = self.create()[0]
        for response in self.calls(task):
            self.assertEqual(response.status_code, 401, response.content)

    def test_pilot_with_neither_feature_gets_403(self):
        task = self.create()[0]
        for response in self.calls(task, user_with("pilot")):
            self.assertEqual(response.status_code, 403, response.content)
        self.assertEqual(IntelTask.objects.get().status, "open")

    def test_scout_cannot_create_or_cancel(self):
        task = self.create()[0]
        response = self.post(
            "",
            self.scout,
            {"kind": "scan_system", "system_names": ["Amamake"]},
        )
        self.assertEqual(response.status_code, 403, response.content)
        response = self.post(f"/{task.pk}/actions/cancel", self.scout)
        self.assertEqual(response.status_code, 403, response.content)
        self.assertEqual(IntelTask.objects.get().status, "open")


class FlowTests(TaskApiTestCase):
    def test_create_take_note_done(self):
        EveCharacter.objects.create(
            character_id=1001, character_name="Ardo Kesh", user=self.scout
        )
        set_primary_character(
            self.scout, EveCharacter.objects.get(character_id=1001)
        )
        response = self.post(
            "",
            self.fc,
            {
                "kind": "scan_system",
                "system_names": ["Amamake"],
                "urgency": "urgent",
                "instructions": "Look at the gates",
            },
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertFalse(response.json()["posted_to_discord"])
        task_id = response.json()["tasks"][0]["id"]

        response = self.post(f"/{task_id}/actions/take", self.scout)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["taken_by_me"])
        self.assertEqual(response.json()["taken_by"], "Ardo Kesh")
        self.assertEqual(response.json()["created_by"], "fc")
        again = self.post(f"/{task_id}/actions/take", self.other)
        self.assertEqual(again.status_code, 409, again.content)

        response = self.post(
            f"/{task_id}/notes", self.scout, {"note": "Found nothing"}
        )
        self.assertEqual(response.status_code, 200, response.content)
        delivery = response.json()["deliveries"][0]
        self.assertEqual(delivery["kind"], "note")
        self.assertEqual(delivery["by"], "Ardo Kesh")
        self.assertEqual(delivery["note"], "Found nothing")

        response = self.post(f"/{task_id}/actions/done", self.scout)
        self.assertEqual(response.status_code, 200, response.content)
        board = self.get("", self.fc).json()
        self.assertEqual(board["open"], [])
        self.assertEqual([t["id"] for t in board["done"]], [task_id])
        self.assertTrue(board["can_manage"])
        self.assertFalse(self.get("", self.scout).json()["can_manage"])

    def test_hand_back_and_cancel(self):
        task = self.taken()
        response = self.post(f"/{task.pk}/actions/hand_back", self.scout)
        self.assertEqual(response.json()["status"], "open")
        response = self.post(f"/{task.pk}/actions/cancel", self.fc)
        self.assertEqual(response.json()["status"], "cancelled")
        board = self.get("", self.fc).json()
        self.assertEqual((board["open"], board["done"]), ([], []))

    def test_errors(self):
        response = self.post(
            "", self.fc, {"kind": "scan_system", "system_names": ["Nowhere"]}
        )
        self.assertEqual(response.status_code, 400, response.content)
        response = self.post("/999/actions/take", self.scout)
        self.assertEqual(response.status_code, 404, response.content)


class ClaimLapseTests(TaskApiTestCase):
    def lapses_at(self, task):
        value = self.task_for(self.scout, task)["claim_lapses_at"]
        return value and parse_datetime(value).replace(microsecond=0)

    def expected(self, moment):
        return (moment + timedelta(hours=24)).replace(microsecond=0)

    def test_runs_from_the_take_then_the_newest_delivery(self):
        task = self.create()[0]
        self.assertIsNone(self.lapses_at(task))
        tasks.take(self.scout, task.pk)
        an_hour_ago = timezone.now() - timedelta(hours=1)
        IntelTask.objects.filter(pk=task.pk).update(taken_at=an_hour_ago)
        self.assertEqual(self.lapses_at(task), self.expected(an_hour_ago))

        note = tasks.add_note(self.scout, task.pk, "Quiet")
        self.assertEqual(self.lapses_at(task), self.expected(note.created_at))

    def test_never_runs_past_the_task_itself(self):
        task = self.taken()
        soon = timezone.now() + timedelta(hours=1)
        IntelTask.objects.filter(pk=task.pk).update(expires_at=soon)
        self.assertEqual(self.lapses_at(task), soon.replace(microsecond=0))


class LeakTests(TaskApiTestCase):
    def test_report_delivery_does_not_reveal_a_hidden_match(self):
        self.join_alliance(self.scout)
        hidden = self.hidden_structure()
        task = self.taken()
        for name in (SECRET, "ZZNEWFORT"):
            with patch(
                "structures.reported.solar_system_id", return_value=AMAMAKE
            ):
                structure = record_report(
                    self.scout,
                    ReportDetails("Amamake", ASTRAHUS, name=name),
                    None,
                    visible_structures(self.scout),
                )
            tasks.link_delivery(
                self.scout, task.pk, structure=structure, label=LABEL
            )
        linked = [d.structure_id for d in task.deliveries.order_by("pk")]
        # One matched the hidden row, one made a row the scout can see.
        self.assertEqual(linked[0], hidden.pk)
        self.assertTrue(
            visible_structures(self.scout).filter(pk=linked[1]).exists()
        )

        matched, new = self.task_for(self.scout, task)["deliveries"]
        del matched["at"], new["at"]
        self.assertEqual(matched, new)
        self.assertEqual(matched["label"], LABEL)
        self.assertIsNone(matched["structure"])

    def test_hidden_target_is_not_named(self):
        structure = self.hidden_structure()
        task = self.create()[0]
        IntelTask.objects.filter(pk=task.pk).update(
            kind="check_structure", structure=structure
        )
        for user in (self.scout, self.fc):
            row = self.task_for(user, task)
            self.assertIsNone(row["structure"])
            self.assertTrue(row["hidden_structure"])
            self.assertNotIn(SECRET, self.get("", user).content.decode())
        response = self.post(f"/{task.pk}/actions/take", self.scout)
        self.assertNotIn(SECRET, response.content.decode())

    def test_visible_target_is_named(self):
        structure = self.hidden_structure()
        structure.visibility = EveStructure.VISIBILITY_ALLIANCE
        structure.save()
        self.join_alliance(self.fc)
        task = self.create(
            kind="check_structure",
            system_names=[],
            structure_id=structure.pk,
        )[0]
        row = self.task_for(self.fc, task)
        self.assertEqual(
            row["structure"],
            {
                "id": structure.pk,
                "name": SECRET,
                "type_name": "Astrahus",
                "is_target": False,
                "target_note": "",
                "condition": "",
            },
        )
        self.assertFalse(row["hidden_structure"])
        self.assertTrue(self.task_for(self.scout, task)["hidden_structure"])

    def test_hitlist_and_condition_follow_the_structure_visibility(self):
        structure = self.hidden_structure()
        structure.is_target = True
        structure.target_note = "ZZTARGETNOTE"
        structure.condition = "low_power"
        structure.save()
        task = self.create()[0]
        IntelTask.objects.filter(pk=task.pk).update(
            kind="check_structure", structure=structure
        )
        # Nobody here can see the private row.
        for user in (self.scout, self.fc):
            body = self.get("", user).content.decode()
            self.assertIsNone(self.task_for(user, task)["structure"])
            for secret in ("ZZTARGETNOTE", "low_power"):
                self.assertNotIn(secret, body)

        structure.visibility = EveStructure.VISIBILITY_ALLIANCE
        structure.save()
        self.join_alliance(self.fc)
        seen = self.task_for(self.fc, task)["structure"]
        self.assertTrue(seen["is_target"])
        self.assertEqual(seen["target_note"], "ZZTARGETNOTE")
        self.assertEqual(seen["condition"], "low_power")
        self.assertNotIn(
            "ZZTARGETNOTE", self.get("", self.scout).content.decode()
        )

    def test_hidden_delivery_is_not_named(self):
        structure = self.hidden_structure()
        task = self.taken()
        tasks.link_delivery(self.scout, task.pk, structure=structure)
        tasks.link_delivery(
            self.scout, task.pk, timer=self.timer(structure=structure)
        )
        for user in (self.scout, self.other, self.fc):
            response = self.get("", user)
            self.assertNotIn(SECRET, response.content.decode())
        found, timed = self.task_for(self.fc, task)["deliveries"]
        self.assertIsNone(found["structure"])
        self.assertIsNone(timed["timer"])
        for user in (self.scout, self.other):
            self.assertIsNone(
                self.task_for(user, task)["deliveries"][1]["timer"]
            )

    def test_unlinked_timer_needs_the_timer_board(self):
        task = self.taken()
        tasks.link_delivery(
            self.scout, task.pk, timer=self.timer(), label=LABEL
        )

        def timer_for(user):
            return self.task_for(user, task)["deliveries"][0]["timer"]

        # The submitter gets their label, never the timer.
        self.assertIsNone(timer_for(self.scout))
        self.assertEqual(
            self.task_for(self.scout, task)["deliveries"][0]["label"], LABEL
        )
        self.assertIsNone(timer_for(self.fc))
        with patch(
            "intel.endpoints.tasks.common.can_use_feature", return_value=True
        ):
            seen = timer_for(self.fc)
        self.assertEqual((seen["name"], seen["state"]), (SECRET, "armor"))

    def test_label_is_for_the_submitter_only(self):
        task = self.taken()
        tasks.link_delivery(
            self.scout,
            task.pk,
            structure=self.hidden_structure(),
            label=LABEL,
        )
        self.assertEqual(
            self.task_for(self.scout, task)["deliveries"][0]["label"], LABEL
        )
        for user in (self.fc, self.other):
            delivery = self.task_for(user, task)["deliveries"][0]
            self.assertIsNone(delivery["label"])
            self.assertIsNone(delivery["structure"])
            self.assertNotIn(LABEL, self.get("", user).content.decode())

    def test_report_delivery_gives_the_public_id(self):
        task = self.taken()
        report = IntelReport.objects.create(kind="dscan", raw="x")
        tasks.link_delivery(self.scout, task.pk, report=report)
        delivery = self.task_for(self.fc, task)["deliveries"][0]
        self.assertEqual(delivery["report_id"], report.public_id)


class ActivityTests(TaskApiTestCase):
    def finished(self, user, when, status="done"):
        task = self.create()[0]
        IntelTask.objects.filter(pk=task.pk).update(
            status=status, taken_by=user, done_at=when
        )

    def test_activity_counts_done_by_month(self):
        def at(month, day):
            return datetime(2026, month, day, tzinfo=dt_timezone.utc)

        self.finished(self.scout, at(11, 1))
        self.finished(self.other, at(11, 2))
        self.finished(self.other, at(11, 30))
        self.finished(self.scout, at(10, 31))
        self.finished(self.scout, at(12, 1))
        self.finished(self.scout, at(11, 3), status="cancelled")
        self.finished(self.scout, None, status="taken")

        response = self.get("/activity?month=2026-11", self.fc)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            response.json(),
            {
                "month": "2026-11",
                "scouts": [
                    {"name": "other", "character_id": None, "done": 2},
                    {"name": "scout", "character_id": None, "done": 1},
                ],
            },
        )

    def test_activity_is_for_managers_and_the_intel_chief(self):
        response = self.get("/activity", self.scout)
        self.assertEqual(response.status_code, 403, response.content)
        tribe = TribeGroup.objects.get(code=INTEL_SCOUTS_CODE).tribe
        tribe.chief = self.scout
        tribe.save()
        response = self.get("/activity", self.scout)
        self.assertEqual(response.status_code, 200, response.content)
        response = self.get("/activity", self.other)
        self.assertEqual(response.status_code, 403, response.content)

    def test_activity_refuses_a_bad_month(self):
        for month in ("2026-13", "November", "0000-01", "9999-12"):
            response = self.get(f"/activity?month={month}", self.fc)
            self.assertEqual(response.status_code, 400, response.content)


class QueryCountTests(TaskApiTestCase):
    """The board and activity cost the same however much they list."""

    def add_work(self, number):
        """One taken and one done task, each with every kind of delivery."""
        scout = self.make_scout(f"counted{number}")
        # A check task only takes a structure its scout can see.
        self.join_alliance(scout)
        structure = EveStructure.objects.create(
            id=1000000000100 + number,
            system_id=AMAMAKE,
            system_name="Amamake",
            type_id=ASTRAHUS,
            type_name="Astrahus",
            name=f"Fort {number}",
            visibility=EveStructure.VISIBILITY_ALLIANCE,
        )
        for done in (False, True):
            task = self.create(
                kind="check_structure",
                system_names=[],
                structure_id=structure.pk,
            )[0]
            tasks.take(scout, task.pk)
            report = IntelReport.objects.create(
                kind="dscan",
                solar_system_id=AMAMAKE,
                system_name="Amamake",
                reporter=scout,
                raw="x",
            )
            for record in (
                {"structure": structure},
                {"timer": self.timer(structure=structure)},
                {"report": report},
            ):
                self.assertIsNotNone(
                    tasks.link_delivery(scout, task.pk, **record)
                )
            if done:
                tasks.finish(scout, task.pk)

    def assert_flat(self, path, listed):
        # The FC reads and creates, so structures are named to them.
        self.join_alliance(self.fc)
        self.add_work(0)
        self.assertEqual(self.get(path, self.fc).status_code, 200)
        with CaptureQueriesContext(connection) as one:
            self.get(path, self.fc)
        for number in range(1, 4):
            self.add_work(number)
        with self.assertNumQueries(len(one.captured_queries)):
            response = self.get(path, self.fc)
        self.assertEqual(len(response.json()[listed]), 4)

    def test_board(self):
        self.assert_flat("", "open")

    def test_activity(self):
        self.assert_flat("/activity", "scouts")


class FleetCommanderTests(TaskApiTestCase):
    """Any fleet commander posts and cancels, not only Strategic FCs."""

    def setUp(self):
        super().setUp()
        tribe, _ = Tribe.objects.get_or_create(
            slug="pulse", defaults={"name": "Pulse"}
        )
        group, _ = TribeGroup.objects.get_or_create(
            code="pulse.fleet-commanders",
            defaults={"tribe": tribe, "name": "Fleet Commanders"},
        )
        SyncCommand(stdout=StringIO()).handle()
        clear_feature_cache()
        self.commander = user_with("commander")
        TribeGroupMembership.objects.create(
            user=self.commander,
            tribe_group=group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        self.assertFalse(can_use_feature(self.commander, "fleets.manage_any"))

    def test_creates_and_cancels_a_task(self):
        response = self.post(
            "",
            self.commander,
            {"kind": "scan_system", "system_names": ["Amamake"]},
        )
        self.assertEqual(response.status_code, 201, response.content)
        task_id = response.json()["tasks"][0]["id"]
        cancelled = self.post(f"/{task_id}/actions/cancel", self.commander)
        self.assertEqual(cancelled.status_code, 200, cancelled.content)
        self.assertEqual(
            IntelTask.objects.get(pk=task_id).status,
            IntelTask.Status.CANCELLED,
        )

    def test_does_not_see_scout_activity(self):
        response = self.get("/activity", self.commander)
        self.assertEqual(response.status_code, 403, response.content)

    def test_too_many_systems_are_refused(self):
        response = self.post(
            "",
            self.commander,
            {"kind": "scan_system", "system_names": ["Amamake"] * 51},
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(IntelTask.objects.exists())
