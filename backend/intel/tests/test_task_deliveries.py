"""Reports, confirmations, timers and scans delivered to a task through the
tools pilots already use."""

from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.utils import timezone

from app.testing import auth_headers
from groups.helpers.feature_access import can_use_feature, clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from intel.models import IntelReport, IntelTask, IntelTaskDelivery
from intel.services import tasks
from structures.models import EveStructure, EveStructureTimer

from .test_paste import DSCAN_PASTE
from .test_task_api import ASTRAHUS, SECRET, TaskApiTestCase
from .test_task_rules import AMAMAKE, user_with

TYPED = "ZZTYPEDFORT"
BAD_TASK = 999999


class DeliveryTestCase(TaskApiTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        for module in ("structures.router", "structures.reported"):
            patcher = patch(f"{module}.solar_system_id", return_value=AMAMAKE)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.when = (timezone.now() + timedelta(days=2)).replace(microsecond=0)

    def send(self, url, user, body=None):
        return self.client.post(
            url,
            body or {},
            content_type="application/json",
            **auth_headers(user),
        )

    def member(self):
        """The scout as an Alliance pilot: structures and the timer board."""
        self.join_alliance(self.scout)
        # The features seeded to Alliance, now that it exists.
        SyncCommand(stdout=StringIO()).handle()
        clear_feature_cache()
        self.assertTrue(can_use_feature(self.scout, "structures.view"))
        self.assertTrue(
            can_use_feature(self.scout, "structures.timers.manage")
        )

    def condition(self, task_id, structure_id):
        return self.client.put(
            f"/api/universe/structures/{structure_id}/condition",
            {"condition": "low_power", "task_id": task_id},
            content_type="application/json",
            **auth_headers(self.scout),
        )

    def report(self, task_id, name=TYPED, user=None, **extra):
        return self.send(
            "/api/universe/structures/report",
            user or self.scout,
            {
                "system_name": "Amamake",
                "type_id": ASTRAHUS,
                "name": name,
                "task_id": task_id,
                **extra,
            },
        )

    def add_timer(
        self, task_id, system="Amamake", name=TYPED, user=None, **extra
    ):
        return self.send(
            "/api/structures/timers",
            user or self.scout,
            {
                "selected_item_window": (
                    f"{system} - {name}\n0 m\n"
                    f"Reinforced until {self.when:%Y.%m.%d %H:%M:%S}"
                ),
                "corporation_name": "Some Corp",
                "state": "armor",
                "type": "astrahus",
                "task_id": task_id,
                **extra,
            },
        )

    def scan(self, task_id):
        self.scout.user_permissions.add(
            Permission.objects.get(codename="add_intelreport")
        )
        clear_feature_cache()
        return self.send(
            "/api/intel/reports",
            self.scout,
            {"text": DSCAN_PASTE, "system": "Amamake", "task_id": task_id},
        )

    def confirm(self, task_id, structure_id):
        query = "" if task_id is None else f"?task_id={task_id}"
        return self.send(
            f"/api/universe/structures/{structure_id}/confirm{query}",
            self.scout,
        )

    def visible_structure(self):
        structure = self.hidden_structure()
        structure.visibility = EveStructure.VISIBILITY_ALLIANCE
        structure.save()
        return structure

    def ok(self, response):
        self.assertEqual(response.status_code, 200, response.content)
        return response


class LinkTests(DeliveryTestCase):
    def test_report_adds_a_labelled_delivery(self):
        self.member()
        task = self.taken()
        response = self.ok(self.report(task.pk))
        self.assertEqual(
            response.json(), {"status": "recorded", "task_linked": True}
        )
        delivery = task.deliveries.get()
        self.assertEqual(delivery.kind, "structure")
        self.assertEqual(delivery.label, f"Amamake Astrahus {TYPED}")

    def test_report_without_a_name_is_labelled_by_type(self):
        self.member()
        task = self.taken()
        self.ok(self.report(task.pk, name=""))
        self.assertEqual(task.deliveries.get().label, "Amamake Astrahus")

    def test_confirm_adds_a_delivery_for_a_visible_structure_only(self):
        self.member()
        task = self.taken()
        hidden = self.hidden_structure()
        response = self.confirm(task.pk, hidden.pk)
        self.assertEqual(response.status_code, 404, response.content)
        self.assertEqual(task.deliveries.count(), 0)

        EveStructure.objects.filter(pk=hidden.pk).update(
            visibility=EveStructure.VISIBILITY_ALLIANCE
        )
        self.ok(self.confirm(task.pk, hidden.pk))
        delivery = task.deliveries.get()
        self.assertEqual(
            (delivery.kind, delivery.structure_id, delivery.label),
            ("structure", hidden.pk, ""),
        )

    def test_timer_adds_a_labelled_delivery(self):
        self.member()
        task = self.taken()
        timer_id = self.ok(self.add_timer(task.pk)).json()["id"]
        delivery = task.deliveries.get()
        self.assertEqual(
            (delivery.kind, delivery.timer_id, delivery.label),
            ("timer", timer_id, f"Amamake Astrahus {TYPED}"),
        )

    def test_timer_without_a_name_is_labelled_by_type(self):
        self.member()
        task = self.taken()
        self.ok(self.add_timer(task.pk, name=""))
        self.assertEqual(task.deliveries.get().label, "Amamake Astrahus")

    def test_scan_adds_a_delivery(self):
        task = self.taken()
        response = self.ok(self.scan(task.pk))
        delivery = task.deliveries.get()
        self.assertEqual(delivery.kind, "report")
        self.assertEqual(
            delivery.report.public_id, response.json()["report_id"]
        )

    def test_a_task_that_is_not_theirs_links_nothing(self):
        self.member()
        task = self.create()[0]
        tasks.take(self.other, task.pk)
        structure = self.visible_structure()
        for number, task_id in enumerate((task.pk, BAD_TASK, 10**30)):
            self.ok(self.report(task_id, name=f"Fort {number}"))
            self.ok(self.confirm(task_id, structure.pk))
            self.ok(self.add_timer(task_id, name=f"Fort {number}"))
            self.ok(self.scan(task_id))
        self.assertEqual(IntelTaskDelivery.objects.count(), 0)

    def test_a_failing_link_never_fails_the_record(self):
        self.member()
        task = self.taken()
        structure = self.visible_structure()
        with patch(
            "intel.services.tasks._link", side_effect=RuntimeError
        ) as link:
            response = self.ok(self.report(task.pk))
            self.assertFalse(response.json()["task_linked"])
            self.ok(self.confirm(task.pk, structure.pk))
            self.ok(self.add_timer(task.pk))
            self.ok(self.scan(task.pk))
        self.assertEqual(link.call_count, 4)
        self.assertTrue(EveStructure.objects.filter(name=TYPED).exists())
        self.assertEqual(EveStructureTimer.objects.count(), 1)
        self.assertEqual(IntelReport.objects.count(), 1)


class ScanLinkTests(DeliveryTestCase):
    def test_scan_says_whether_the_task_took_it(self):
        task = self.taken()
        self.assertTrue(self.ok(self.scan(task.pk)).json()["task_linked"])
        self.assertIsNone(self.ok(self.scan(None)).json()["task_linked"])

    def test_scan_for_a_lapsed_claim_is_saved_and_says_so(self):
        task = self.taken()
        IntelTask.objects.filter(pk=task.pk).update(
            taken_at=timezone.now() - timedelta(hours=25)
        )

        body = self.ok(self.scan(task.pk)).json()

        self.assertFalse(body["task_linked"])
        self.assertTrue(
            IntelReport.objects.filter(public_id=body["report_id"]).exists()
        )
        self.assertFalse(task.deliveries.exists())


class NotAttachedTests(DeliveryTestCase):
    """What is saved but not linked says so."""

    def lapse_claim(self, task):
        IntelTask.objects.filter(pk=task.pk).update(
            taken_at=timezone.now() - timedelta(hours=25)
        )

    def test_report_confirm_condition_and_timer_say_they_were_taken(self):
        self.member()
        task = self.taken()
        structure = self.visible_structure()

        self.assertTrue(self.ok(self.report(task.pk)).json()["task_linked"])
        for response in (
            self.confirm(task.pk, structure.pk),
            self.condition(task.pk, structure.pk),
            self.add_timer(task.pk),
        ):
            self.assertTrue(self.ok(response).json()["task_linked"])
        self.assertEqual(task.deliveries.count(), 4)

    def test_without_a_task_there_is_nothing_to_say(self):
        self.member()
        structure = self.visible_structure()
        for response in (
            self.report(None),
            self.confirm(None, structure.pk),
            self.condition(None, structure.pk),
            self.add_timer(None),
        ):
            self.assertIsNone(self.ok(response).json()["task_linked"])

    def test_a_lapsed_claim_saves_and_says_it_was_not_attached(self):
        self.member()
        task = self.taken()
        structure = self.visible_structure()
        self.lapse_claim(task)

        for response in (
            self.report(task.pk),
            self.confirm(task.pk, structure.pk),
            self.condition(task.pk, structure.pk),
            self.add_timer(task.pk),
        ):
            self.assertFalse(self.ok(response).json()["task_linked"])
        self.assertTrue(EveStructure.objects.filter(name=TYPED).exists())
        self.assertEqual(EveStructureTimer.objects.count(), 1)
        self.assertFalse(task.deliveries.exists())


class FitTests(DeliveryTestCase):
    """A structure delivery links only if it fits the task."""

    def setUp(self):
        super().setUp()
        self.member()

    def check_task(self, structure):
        """The scout's check of ``structure``, which the FC can see."""
        task = self.create()[0]
        IntelTask.objects.filter(pk=task.pk).update(
            kind=IntelTask.Kind.CHECK_STRUCTURE, structure=structure
        )
        tasks.take(self.scout, task.pk)
        return task

    def other_structure(self, structure, **fields):
        copy = EveStructure.objects.get(pk=structure.pk)
        copy.pk = structure.pk - 1
        copy.name = "ZZELSEWHERE"
        for name, value in fields.items():
            setattr(copy, name, value)
        copy.save(force_insert=True)
        return copy

    def assert_linked(self, task, structure, linked):
        for response in (
            self.confirm(task.pk, structure.pk),
            self.condition(task.pk, structure.pk),
        ):
            self.assertIs(self.ok(response).json()["task_linked"], linked)
        self.assertEqual(task.deliveries.count(), 2 if linked else 0)

    def pick(self, task, structure):
        return self.ok(
            self.report(task.pk, name="", structure_id=structure.pk)
        ).json()["task_linked"]

    def test_a_check_takes_only_its_own_structure(self):
        target = self.visible_structure()
        other = self.other_structure(target)
        task = self.check_task(target)

        self.assert_linked(task, other, False)
        self.assertFalse(self.pick(task, other))
        self.assertTrue(self.pick(task, target))
        self.assertEqual(task.deliveries.get().structure_id, target.pk)

    def test_a_scan_takes_only_structures_in_its_system(self):
        task = self.taken()
        here = self.visible_structure()
        away = self.other_structure(here, system_id=AMAMAKE + 1)

        self.assert_linked(task, away, False)
        self.assertFalse(self.pick(task, away))
        self.assert_linked(task, here, True)

    def test_a_hidden_check_never_says_which_report_matched(self):
        hidden = self.hidden_structure()
        task = self.check_task(hidden)

        matched = self.ok(self.report(task.pk, name=SECRET)).json()
        new = self.ok(self.report(task.pk, name=TYPED)).json()

        self.assertEqual(matched, new)
        self.assertFalse(matched["task_linked"])
        self.assertFalse(task.deliveries.exists())
        hidden.refresh_from_db()
        self.assertEqual(hidden.last_confirmed_by, self.scout)

    def test_a_scan_answers_a_hidden_match_and_a_new_row_alike(self):
        self.hidden_structure()
        task = self.taken()

        matched = self.ok(self.report(task.pk, name=SECRET)).json()
        new = self.ok(self.report(task.pk, name=TYPED)).json()

        self.assertEqual(matched, new)
        self.assertTrue(matched["task_linked"])


class TaskTimerTests(DeliveryTestCase):
    """A scout without the timers feature, which covers Alliance only."""

    def setUp(self):
        super().setUp()
        self.assertFalse(
            can_use_feature(self.scout, "structures.timers.manage")
        )

    def assert_refused(self, response):
        self.assertEqual(response.status_code, 403, response.content)
        self.assertEqual(EveStructureTimer.objects.count(), 0)
        self.assertEqual(IntelTaskDelivery.objects.count(), 0)

    def test_own_taken_task_allows_a_timer(self):
        task = self.taken()
        self.ok(self.add_timer(task.pk))
        self.assertEqual(task.deliveries.get().kind, "timer")

    def test_a_skyhook_planet_counts_as_its_system(self):
        task = self.taken()
        self.ok(self.add_timer(task.pk, system="Amamake IV"))

    def test_refused_without_their_own_live_claim(self):
        self.assert_refused(self.add_timer(None))
        self.assert_refused(self.add_timer(BAD_TASK))
        task = self.create()[0]
        self.assert_refused(self.add_timer(task.pk))
        tasks.take(self.other, task.pk)
        self.assert_refused(self.add_timer(task.pk))

    def test_re_sending_a_reported_timer_adds_no_row_and_still_counts(self):
        existing = self.timer(name=TYPED)
        EveStructureTimer.objects.update(timer=self.when)
        task = self.taken()

        for _ in range(2):
            response = self.add_timer(task.pk)
            self.assertEqual(response.status_code, 409, response.content)
            self.assertEqual(
                response.json(),
                {
                    "detail": "Already reported",
                    "timer": None,
                    "task_linked": True,
                },
            )

        self.assertEqual(EveStructureTimer.objects.count(), 1)
        delivery = task.deliveries.get()
        self.assertEqual(delivery.timer_id, existing.pk)
        self.assertIn(TYPED, delivery.label)

    def test_an_out_of_range_task_id_is_refused(self):
        self.assert_refused(self.add_timer(10**30))
        pilot = user_with("pilot")
        self.assertFalse(tasks.can_take(pilot))
        self.assert_refused(self.add_timer(10**30, user=pilot))

    def test_refused_on_a_lapsed_claim(self):
        task = self.taken()
        IntelTask.objects.filter(pk=task.pk).update(
            taken_at=timezone.now() - timedelta(hours=25)
        )
        self.assert_refused(self.add_timer(task.pk))

    def test_refused_outside_the_task_system(self):
        task = self.taken()
        self.assert_refused(self.add_timer(task.pk, system="Siseide"))

    def test_refused_on_a_campaign(self):
        task = self.taken()
        self.assert_refused(self.add_timer(task.pk, campaign_id=1))


class SubmitterViewTests(DeliveryTestCase):
    """A submitter can't tell a hidden match from a new or visible row."""

    def own_deliveries(self, task):
        deliveries = self.task_for(self.scout, task)["deliveries"]
        for delivery in deliveries:
            del delivery["at"]
        return deliveries

    def test_report_matched_to_a_hidden_row_reads_like_a_new_one(self):
        self.member()
        task = self.taken()
        hidden = self.hidden_structure()
        self.ok(self.report(task.pk, name=SECRET))
        # Renamed, so the same report now makes a row of its own.
        EveStructure.objects.filter(pk=hidden.pk).update(name="ZZRENAMED")
        self.ok(self.report(task.pk, name=SECRET))

        first, second = task.deliveries.order_by("pk")
        self.assertEqual(first.structure_id, hidden.pk)
        self.assertNotEqual(second.structure_id, hidden.pk)
        self.assertEqual(
            second.structure.visibility, EveStructure.VISIBILITY_ALLIANCE
        )
        matched, new = self.own_deliveries(task)
        self.assertEqual(matched, new)
        self.assertIsNone(matched["structure"])

    def test_timer_on_a_hidden_row_reads_like_a_new_one(self):
        self.member()
        task = self.taken()
        hidden = self.hidden_structure()
        first = self.ok(self.add_timer(task.pk)).json()["id"]
        # As the ESI sync leaves it: on a hidden row, under its name.
        EveStructureTimer.objects.filter(pk=first).update(
            structure=hidden, name=SECRET
        )
        self.ok(self.add_timer(task.pk))

        matched, new = self.own_deliveries(task)
        self.assertEqual(matched, new)
        self.assertIsNone(matched["structure"])
        self.assertIsNone(matched["timer"])
        self.assertEqual(matched["label"], f"Amamake Astrahus {TYPED}")
