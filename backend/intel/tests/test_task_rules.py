"""Who may create, take and deliver intel tasks, and how claims lapse."""

from datetime import timedelta
from io import StringIO

from django.contrib.auth.models import Group, Permission, User
from django.db.models import signals
from django.utils import timezone

from app.test import TestCase
from eveonline.models import EveCorporation
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from intel.constants import INTEL_SCOUTS_CODE
from intel.models import IntelReport, IntelTask, IntelTaskDelivery
from intel.services import tasks
from structures.models import EveStructure, EveStructureTimer
from tribes.models import TribeGroup, TribeGroupMembership

AMAMAKE = 30002537


def user_with(username, permission=None):
    user = User.objects.create_user(username=username)
    if permission:
        app_label, codename = permission.split(".")
        user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label=app_label, codename=codename
            )
        )
    return user


class TaskTestCase(TestCase):
    def setUp(self):
        super().setUp()
        signals.post_save.disconnect(
            sender=Group, dispatch_uid="group_post_save"
        )
        signals.m2m_changed.disconnect(
            sender=User.groups.through, dispatch_uid="user_group_changed"
        )
        clear_feature_cache()
        SyncCommand(stdout=StringIO()).handle()
        clear_feature_cache()
        self.fc = user_with("fc", "fleets.manage_any_fleet")
        self.scout = self.make_scout("scout")
        self.other = self.make_scout("other")

    def tearDown(self):
        clear_feature_cache()
        super().tearDown()

    def make_scout(self, username):
        user = user_with(username)
        TribeGroupMembership.objects.create(
            user=user,
            tribe_group=TribeGroup.objects.get(code=INTEL_SCOUTS_CODE),
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        return user

    def create(self, **kwargs):
        kwargs.setdefault("kind", "scan_system")
        kwargs.setdefault("system_names", ["Amamake"])
        return tasks.create_tasks(self.fc, **kwargs)

    def taken(self):
        task = self.create()[0]
        return tasks.take(self.scout, task.pk)

    def assert_error(self, status_code, func, *args, **kwargs):
        with self.assertRaises(tasks.TaskError) as caught:
            func(*args, **kwargs)
        self.assertEqual(caught.exception.status_code, status_code)
        return str(caught.exception)

    def age(self, task, **delta):
        IntelTask.objects.filter(pk=task.pk).update(
            taken_at=timezone.now() - timedelta(**delta)
        )


class AccessTests(TaskTestCase):
    def test_scout_can_take_but_not_manage(self):
        self.assertTrue(tasks.can_take(self.scout))
        self.assertFalse(tasks.can_manage(self.scout))

    def test_outsider_can_do_neither(self):
        outsider = user_with("outsider")
        self.assertFalse(tasks.can_take(outsider))
        task = self.create()[0]
        self.assert_error(403, tasks.take, outsider, task.pk)

    def test_create_requires_manage(self):
        self.assert_error(
            403,
            tasks.create_tasks,
            self.scout,
            kind="scan_system",
            system_names=["Amamake"],
        )
        self.assertEqual(IntelTask.objects.count(), 0)

    def test_strategic_fc_can_manage(self):
        group = Group.objects.create(name="Strategic FC")
        group.permissions.add(
            Permission.objects.get(codename="manage_any_fleet")
        )
        user = user_with("strategic")
        user.groups.add(group)
        user = User.objects.get(pk=user.pk)
        self.assertTrue(tasks.can_manage(user))
        self.assertTrue(tasks.can_take(user))


class CreateTests(TaskTestCase):
    def test_one_task_per_system_in_one_batch(self):
        created = self.create(
            system_names=[" amamake ", "Huola", "Amamake"],
            instructions="  look around  ",
            urgency="urgent",
        )
        self.assertEqual(
            [t.system_name for t in created], ["Amamake", "Huola"]
        )
        self.assertEqual(created[0].solar_system_id, AMAMAKE)
        self.assertEqual(len(created[0].batch), 16)
        self.assertEqual({t.batch for t in created}, {created[0].batch})
        self.assertEqual(created[0].status, "open")
        self.assertEqual(created[0].urgency, "urgent")
        self.assertEqual(created[0].instructions, "look around")
        self.assertEqual(created[0].created_by, self.fc)
        self.assertAlmostEqual(
            created[0].expires_at,
            timezone.now() + timedelta(days=7),
            delta=timedelta(minutes=1),
        )
        self.assertNotEqual(self.create()[0].batch, created[0].batch)

    def test_unknown_system_creates_nothing(self):
        self.assert_error(
            400,
            tasks.create_tasks,
            self.fc,
            kind="scan_system",
            system_names=["Amamake", "Nowhere"],
        )
        self.assertEqual(IntelTask.objects.count(), 0)

    def test_bad_input_is_refused(self):
        for kwargs in (
            {"kind": "nonsense"},
            {"urgency": "whenever"},
            {"system_names": []},
            {"system_names": ["  "]},
            {"instructions": "x" * 501},
            {"structure_id": 1},
            {"kind": "check_structure", "system_names": []},
        ):
            with self.subTest(kwargs=kwargs):
                self.assert_error(400, self.create, **kwargs)
        self.assertEqual(IntelTask.objects.count(), 0)

    def make_structure(self, visibility):
        corporation = EveCorporation.objects.create(
            corporation_id=98000001, name="Owner"
        )
        return EveStructure.objects.create(
            id=1000000000001,
            system_id=AMAMAKE,
            system_name="Amamake",
            type_id=35832,
            type_name="Astrahus",
            name="Amamake - Home",
            corporation=corporation,
            visibility=visibility,
        )

    def test_check_structure_takes_the_system_from_the_structure(self):
        structure = self.make_structure(EveStructure.VISIBILITY_PRIVATE)
        self.fc.is_superuser = True
        self.fc.save()
        task = self.create(
            kind="check_structure",
            system_names=[],
            structure_id=structure.pk,
        )[0]
        self.assertEqual(task.structure, structure)
        self.assertEqual(task.system_name, "Amamake")
        self.assertEqual(task.solar_system_id, AMAMAKE)

    def test_check_structure_needs_a_structure_the_creator_sees(self):
        structure = self.make_structure(EveStructure.VISIBILITY_PRIVATE)
        hidden = self.assert_error(
            400,
            self.create,
            kind="check_structure",
            system_names=[],
            structure_id=structure.pk,
        )
        missing = self.assert_error(
            400,
            self.create,
            kind="check_structure",
            system_names=[],
            structure_id=999,
        )
        self.assertEqual(hidden, missing)
        self.assertEqual(IntelTask.objects.count(), 0)


class ClaimTests(TaskTestCase):
    def test_take(self):
        task = self.taken()
        self.assertEqual(task.status, "taken")
        self.assertEqual(task.taken_by, self.scout)
        self.assertIsNotNone(task.taken_at)

    def test_second_take_conflicts(self):
        task = self.taken()
        message = self.assert_error(409, tasks.take, self.other, task.pk)
        self.assertEqual(message, "Someone already took this.")
        task.refresh_from_db()
        self.assertEqual(task.taken_by, self.scout)

    def test_missing_task(self):
        self.assert_error(404, tasks.take, self.scout, 999)

    def test_closed_or_expired_task_cannot_be_taken(self):
        cancelled = self.create()[0]
        tasks.cancel(self.fc, cancelled.pk)
        stale = self.create()[0]
        IntelTask.objects.filter(pk=stale.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        for task in (cancelled, stale):
            self.assert_error(409, tasks.take, self.scout, task.pk)

    def test_hand_back(self):
        task = self.taken()
        self.assert_error(403, tasks.hand_back, self.other, task.pk)
        task = tasks.hand_back(self.scout, task.pk)
        self.assertEqual(task.status, "open")
        self.assertIsNone(task.taken_by)
        self.assertIsNone(task.taken_at)
        self.assert_error(409, tasks.hand_back, self.scout, task.pk)

    def test_cancel(self):
        task = self.taken()
        self.assert_error(403, tasks.cancel, self.scout, task.pk)
        self.assertEqual(tasks.cancel(self.fc, task.pk).status, "cancelled")
        self.assert_error(409, tasks.cancel, self.fc, task.pk)


class DeliveryTests(TaskTestCase):
    def test_finish_needs_a_delivery(self):
        task = self.taken()
        self.assert_error(400, tasks.finish, self.scout, task.pk)
        delivery = tasks.add_note(self.scout, task.pk, " found nothing ")
        self.assertEqual(delivery.kind, "note")
        self.assertEqual(delivery.note, "found nothing")
        task = tasks.finish(self.scout, task.pk)
        self.assertEqual(task.status, "done")
        self.assertIsNotNone(task.done_at)

    def test_note_must_say_something(self):
        task = self.taken()
        for note in ("   ", "x" * 501):
            self.assert_error(400, tasks.add_note, self.scout, task.pk, note)
        self.assertEqual(IntelTaskDelivery.objects.count(), 0)

    def test_only_the_taker_delivers(self):
        task = self.taken()
        self.assert_error(403, tasks.add_note, self.other, task.pk, "hi")
        tasks.add_note(self.scout, task.pk, "hi")
        self.assert_error(403, tasks.finish, self.other, task.pk)

    def assert_cannot_deliver(self, task):
        report = IntelReport.objects.create(kind="dscan", raw="x")
        before = IntelTaskDelivery.objects.count()
        self.assert_error(409, tasks.add_note, self.scout, task.pk, "late")
        self.assert_error(409, tasks.finish, self.scout, task.pk)
        self.assertIsNone(
            tasks.link_delivery(self.scout, task.pk, report=report)
        )
        self.assertEqual(IntelTaskDelivery.objects.count(), before)
        task.refresh_from_db()
        self.assertEqual(task.status, "taken")

    def test_lapsed_claim_cannot_deliver_before_the_sweep(self):
        task = self.taken()
        self.age(task, hours=25)
        self.assert_cannot_deliver(task)

    def test_recent_delivery_keeps_an_old_claim_alive(self):
        task = self.taken()
        tasks.add_note(self.scout, task.pk, "looking")
        self.age(task, hours=30)
        tasks.add_note(self.scout, task.pk, "still looking")
        self.assertEqual(tasks.finish(self.scout, task.pk).status, "done")

    def test_expired_task_cannot_be_delivered_before_the_sweep(self):
        task = self.taken()
        tasks.add_note(self.scout, task.pk, "looking")
        IntelTask.objects.filter(pk=task.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        self.assert_cannot_deliver(task)

    def test_finish_counts_only_the_takers_deliveries(self):
        task = self.taken()
        tasks.add_note(self.scout, task.pk, "looking")
        tasks.hand_back(self.scout, task.pk)
        tasks.take(self.other, task.pk)
        self.assert_error(400, tasks.finish, self.other, task.pk)
        tasks.add_note(self.other, task.pk, "found nothing")
        self.assertEqual(tasks.finish(self.other, task.pk).status, "done")

    def test_link_each_kind(self):
        task = self.taken()
        report = IntelReport.objects.create(kind="dscan", raw="x")
        timer = EveStructureTimer.objects.create(
            name="t",
            state="armor",
            type="astrahus",
            timer=timezone.now(),
            system_name="Amamake",
        )
        for kind, row in (("report", report), ("timer", timer)):
            delivery = tasks.link_delivery(
                self.scout, task.pk, label="L" * 300, **{kind: row}
            )
            self.assertEqual(delivery.kind, kind)
            self.assertEqual(getattr(delivery, kind), row)
            self.assertEqual(len(delivery.label), 255)
        self.assertEqual(task.deliveries.count(), 2)

    def test_link_ignores_foreign_or_lapsed_task(self):
        task = self.taken()
        report = IntelReport.objects.create(kind="dscan", raw="x")
        self.assertIsNone(
            tasks.link_delivery(self.other, task.pk, report=report)
        )
        self.assertIsNone(tasks.link_delivery(self.scout, 999, report=report))
        self.assertIsNone(tasks.link_delivery(self.scout, None, report=report))
        self.age(task, hours=25)
        tasks.lapse()
        self.assertIsNone(
            tasks.link_delivery(self.scout, task.pk, report=report)
        )
        self.assertEqual(IntelTaskDelivery.objects.count(), 0)


class LapseTests(TaskTestCase):
    def test_lapse(self):
        idle, busy, recent = (self.taken() for _ in range(3))
        old = self.create()[0]
        self.age(idle, hours=25)
        delivery = tasks.add_note(self.scout, busy.pk, "still looking")
        self.age(busy, hours=30)
        self.age(recent, hours=23)
        IntelTaskDelivery.objects.filter(pk=delivery.pk).update(
            created_at=timezone.now() - timedelta(hours=1)
        )
        IntelTask.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - timedelta(days=8),
            expires_at=timezone.now() - timedelta(days=1),
        )

        result = tasks.lapse()

        self.assertEqual(result, {"released": [idle.pk], "expired": [old.pk]})
        for task in (idle, busy, recent, old):
            task.refresh_from_db()
        self.assertEqual(idle.status, "open")
        self.assertIsNone(idle.taken_by)
        self.assertIsNone(idle.taken_at)
        self.assertEqual(busy.status, "taken")
        self.assertEqual(recent.status, "taken")
        self.assertEqual(old.status, "expired")

    def test_a_day_after_the_last_delivery_the_claim_lapses(self):
        task = self.taken()
        tasks.add_note(self.scout, task.pk, "looking")
        result = tasks.lapse(now=timezone.now() + timedelta(hours=25))
        self.assertEqual(result["released"], [task.pk])

    def test_taken_task_expires_rather_than_reopens(self):
        task = self.taken()
        result = tasks.lapse(now=timezone.now() + timedelta(days=8))
        self.assertEqual(result, {"released": [], "expired": [task.pk]})
