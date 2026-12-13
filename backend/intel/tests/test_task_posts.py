"""The Discord message for intel tasks and the lapse job."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

import requests
from django.contrib.auth.models import Group
from django.db import DatabaseError, connection
from django.db.models import QuerySet
from django.utils import timezone
from ratelimit import RateLimitException
from urllib3.exceptions import (
    MaxRetryError,
    NewConnectionError,
    ProtocolError,
)

from app.queues import queue_for_task
from discord.models import DiscordRole
from intel.constants import INTEL_SCOUTS_CODE
from intel.helpers.task_posts import render
from intel.models import IntelTask, IntelTaskPost
from intel.services import tasks
from intel.tasks import lapse_intel_tasks, sync_intel_task_post
from structures.models import EveStructure
from tribes.models import TribeGroup

from .test_task_api import ASTRAHUS, SECRET, TaskApiTestCase
from .test_task_rules import AMAMAKE

CHANNEL = 555
ROLE = 4242
INSTRUCTIONS = "ZZHUSHHUSH"
SYSTEMS = ["Amamake", "Vard", "Siseide"]


def http_error(status):
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError(response=response)


class TaskPostTestCase(TaskApiTestCase):
    def setUp(self):
        super().setUp()
        self.group = TribeGroup.objects.get(code=INTEL_SCOUTS_CODE)
        auth_group = Group.objects.create(name="Scouts role")
        self.group.group = auth_group
        self.group.discord_channel_id = CHANNEL
        self.group.intel_task_alerts = True
        self.group.save()
        DiscordRole.objects.create(
            role_id=ROLE, name="Scouts", group=auth_group
        )

        patcher = patch("intel.tasks.DiscordClient")
        self.discord = patcher.start().return_value
        self.addCleanup(patcher.stop)
        self.discord.create_message.return_value.json.return_value = {
            "id": "111"
        }

    def run_committed(self, func, *args, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            return func(*args, **kwargs)

    def create_committed(self, **kwargs):
        return self.run_committed(self.create, **kwargs)

    def last_payload(self):
        calls = self.discord.update_message.call_args_list
        calls = calls or self.discord.create_message.call_args_list
        return calls[-1].kwargs["payload"]

    def description(self):
        return self.last_payload()["embeds"][0]["description"]


class PostTests(TaskPostTestCase):
    def test_sync_runs_on_the_fast_lane(self):
        # A person is waiting on the ping, and zKill work runs for minutes.
        self.assertEqual(queue_for_task(sync_intel_task_post.name), "celery")

    def test_discord_is_called_outside_the_row_lock(self):
        depth = len(connection.atomic_blocks)
        seen = []

        def create(*args, **kwargs):
            seen.append(len(connection.atomic_blocks) - depth)
            response = MagicMock()
            response.json.return_value = {"id": "111"}
            return response

        self.discord.create_message.side_effect = create
        self.create_committed()

        self.assertEqual(seen, [0])

    def test_a_change_made_during_a_send_reaches_the_message(self):
        created = self.create_committed()
        task = created[0]

        def edit(*args, **kwargs):
            # The task changes, and its sync runs, while this one is talking
            # to Discord.
            if self.discord.update_message.call_count == 1:
                IntelTask.objects.filter(pk=task.pk).update(
                    status=IntelTask.Status.CANCELLED
                )
                sync_intel_task_post(task.batch)

        self.discord.update_message.side_effect = edit
        self.run_committed(tasks.take, self.scout, task.pk)

        self.assertEqual(self.discord.update_message.call_count, 2)
        self.assertIn("**Amamake**: cancelled", self.description())
        self.assertIsNone(IntelTaskPost.objects.get().sending_at)

    def test_a_sync_during_the_first_post_makes_no_second_message(self):
        batch = []

        def create(*args, **kwargs):
            sync_intel_task_post(batch[0])
            response = MagicMock()
            response.json.return_value = {"id": "111"}
            return response

        self.discord.create_message.side_effect = create
        task = self.create()[0]
        batch.append(task.batch)
        sync_intel_task_post(task.batch)

        self.discord.create_message.assert_called_once()

    def test_a_first_post_whose_sender_died_is_never_repeated(self):
        task = self.create()[0]
        IntelTaskPost.objects.update(
            sending_at=timezone.now() - timedelta(minutes=10)
        )
        sync_intel_task_post(task.batch)

        self.discord.create_message.assert_not_called()
        post = IntelTaskPost.objects.get()
        self.assertEqual((post.gone, post.sending_at), (True, None))

    def test_a_message_whose_id_was_not_saved_is_not_posted_again(self):
        real = QuerySet.update

        def update(queryset, **fields):
            if "message_id" in fields:
                raise DatabaseError("write failed")
            return real(queryset, **fields)

        with patch.object(QuerySet, "update", update):
            self.create_committed()

        self.discord.create_message.assert_called_once()
        self.assertTrue(IntelTaskPost.objects.get().gone)

    def test_a_sender_that_died_is_taken_over(self):
        created = self.create_committed()
        IntelTaskPost.objects.update(
            sending_at=timezone.now() - timedelta(minutes=10)
        )
        self.run_committed(lapse_intel_tasks)

        self.discord.update_message.assert_called_once()
        self.assertIsNone(
            IntelTaskPost.objects.get(batch=created[0].batch).sending_at
        )

    def test_one_message_for_a_batch(self):
        created = self.create_committed(system_names=SYSTEMS)

        self.discord.create_message.assert_called_once()
        self.discord.update_message.assert_not_called()
        self.assertEqual(
            self.discord.create_message.call_args.args, (CHANNEL,)
        )
        post = IntelTaskPost.objects.get(batch=created[0].batch)
        self.assertEqual((post.channel_id, post.message_id), (CHANNEL, 111))
        for system in SYSTEMS:
            self.assertIn(f"**{system}**: open", self.description())

    def test_two_takes_show_both(self):
        first, second = self.create_committed(system_names=SYSTEMS[:2])
        self.run_committed(tasks.take, self.scout, first.pk)
        self.run_committed(tasks.take, self.other, second.pk)

        self.discord.create_message.assert_called_once()
        self.assertEqual(
            self.discord.update_message.call_args.args, (CHANNEL, 111)
        )
        self.assertIn("**Amamake**: taken", self.description())
        self.assertIn("**Vard**: taken", self.description())

    def test_sync_before_any_post_posts_the_current_status_once(self):
        # The queued sync never ran: callbacks are not executed.
        task = self.create()[0]
        tasks.take(self.scout, task.pk)

        sync_intel_task_post(task.batch)
        self.discord.update_message.assert_not_called()
        self.assertIn("taken", self.description())
        sync_intel_task_post(task.batch)

        self.discord.create_message.assert_called_once()
        self.discord.update_message.assert_called_once()

    def test_late_first_post_does_not_ping_for_a_closed_task(self):
        # The queued sync never ran: callbacks are not executed.
        task = self.create(urgency="urgent")[0]
        tasks.take(self.scout, task.pk)

        sync_intel_task_post(task.batch)

        payload = self.last_payload()
        self.assertEqual(payload["content"], "")
        self.assertEqual(payload["allowed_mentions"], {"parse": []})

    def test_late_first_post_still_pings_for_an_open_task(self):
        task = self.create(system_names=SYSTEMS[:2], urgency="urgent")[0]
        tasks.take(self.scout, task.pk)

        sync_intel_task_post(task.batch)

        payload = self.last_payload()
        self.assertEqual(payload["content"], f"<@&{ROLE}>")
        self.assertEqual(
            payload["allowed_mentions"], {"parse": [], "roles": [str(ROLE)]}
        )

    def test_failed_send_is_reported(self):
        self.discord.create_message.side_effect = requests.HTTPError(
            response=MagicMock(status_code=500)
        )

        with self.assertLogs("intel.tasks", "ERROR"):
            self.create_committed()

    def test_deleted_message_is_never_reposted(self):
        task = self.create_committed()[0]
        self.discord.update_message.side_effect = requests.HTTPError(
            response=MagicMock(status_code=404)
        )

        self.run_committed(tasks.take, self.scout, task.pk)
        self.assertTrue(IntelTaskPost.objects.get(batch=task.batch).gone)
        self.run_committed(tasks.hand_back, self.scout, task.pk)

        self.discord.create_message.assert_called_once()
        self.discord.update_message.assert_called_once()

    def test_other_errors_leave_the_message_for_the_next_change(self):
        task = self.create_committed()[0]
        self.discord.update_message.side_effect = requests.HTTPError(
            response=MagicMock(status_code=500)
        )

        self.run_committed(tasks.take, self.scout, task.pk)

        self.assertFalse(IntelTaskPost.objects.get(batch=task.batch).gone)

    def test_payload_names_no_instructions_or_structure(self):
        structure = EveStructure.objects.create(
            id=1000000000002,
            system_id=AMAMAKE,
            system_name="Amamake",
            type_id=ASTRAHUS,
            type_name="Astrahus",
            name=SECRET,
        )
        with patch(
            "intel.services.tasks.can_see_structure", return_value=True
        ):
            self.create_committed(
                kind="check_structure",
                system_names=[],
                structure_id=structure.pk,
                instructions=INSTRUCTIONS,
            )

        payload = self.last_payload()
        embed = payload["embeds"][0]
        self.assertEqual(embed["title"], "Normal · Check structure")
        self.assertIn("**Amamake**: open", embed["description"])
        self.assertIn("Asked by fc", embed["description"])
        self.assertTrue(embed["url"].endswith("/intel/tasks"))
        for secret in (SECRET, "Astrahus", INSTRUCTIONS):
            self.assertNotIn(secret, str(payload))

    def test_only_urgent_tasks_ping_the_role(self):
        self.create_committed()
        payload = self.last_payload()
        self.assertEqual(payload["content"], "")
        self.assertEqual(payload["allowed_mentions"], {"parse": []})

        self.create_committed(urgency="urgent")
        payload = self.discord.create_message.call_args.kwargs["payload"]
        self.assertEqual(payload["content"], f"<@&{ROLE}>")
        self.assertEqual(
            payload["allowed_mentions"], {"parse": [], "roles": [str(ROLE)]}
        )

    def test_every_status_change_edits_the_message(self):
        task = self.create_committed()[0]

        def check(status, func, *args):
            self.discord.update_message.reset_mock()
            self.run_committed(func, *args)
            self.discord.update_message.assert_called_once()
            self.assertIn(f"**Amamake**: {status}", self.description())

        check("taken", tasks.take, self.scout, task.pk)
        check("open", tasks.hand_back, self.scout, task.pk)
        check("taken", tasks.take, self.scout, task.pk)
        self.age(task, hours=25)
        check("open", lapse_intel_tasks)
        check("taken", tasks.take, self.scout, task.pk)
        tasks.add_note(self.scout, task.pk, "Nothing here")
        check("done", tasks.finish, self.scout, task.pk)

        task = self.create_committed()[0]
        check("cancelled", tasks.cancel, self.fc, task.pk)

        task = self.create_committed()[0]
        IntelTask.objects.filter(pk=task.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        check("expired", lapse_intel_tasks)

    def test_long_batch_is_cut_short_and_a_gone_asker_is_someone(self):
        batch = [
            IntelTask(kind="scan_system", system_name=f"System {n}")
            for n in range(41)
        ]
        text = render(batch)["embeds"][0]["description"]

        self.assertNotIn("System 40", text)
        self.assertIn("…and 1 more", text)
        self.assertIn("Asked by someone", text)

    def test_post_without_tasks_sends_nothing(self):
        IntelTaskPost.objects.create(batch="empty", channel_id=CHANNEL)

        sync_intel_task_post("empty")

        self.discord.create_message.assert_not_called()


class RetryTests(TaskPostTestCase):
    """The lapse beat sends a first post that failed."""

    def failed(self, error=requests.ConnectTimeout):
        self.discord.create_message.side_effect = error
        with self.assertLogs("intel.tasks", "ERROR"):
            task = self.create_committed()[0]
        self.discord.create_message.reset_mock()
        self.discord.create_message.side_effect = None
        return task

    def beat(self):
        self.run_committed(lapse_intel_tasks)

    def test_posts_once_then_leaves_it(self):
        task = self.failed()

        self.beat()
        self.beat()

        self.discord.create_message.assert_called_once()
        self.discord.update_message.assert_not_called()
        post = IntelTaskPost.objects.get(batch=task.batch)
        self.assertEqual(post.message_id, 111)

    def test_a_released_claim_is_posted_once(self):
        task = self.failed()
        self.run_committed(tasks.take, self.scout, task.pk)
        self.discord.create_message.reset_mock()
        IntelTaskPost.objects.update(message_id=None)
        IntelTask.objects.update(taken_at=timezone.now() - timedelta(hours=25))

        self.beat()

        self.discord.create_message.assert_called_once()
        self.discord.update_message.assert_not_called()

    def test_only_failures_that_surely_posted_nothing_are_retried(self):
        refused = requests.ConnectionError(
            MaxRetryError(None, "/", NewConnectionError(None, "refused"))
        )
        dropped = requests.ConnectionError(
            ProtocolError("Connection aborted.")
        )
        cases = [
            (http_error(429), True),
            (http_error(503), True),
            (RateLimitException("slow down", 1), True),
            (refused, True),
            (http_error(403), False),
            (http_error(404), False),
            (http_error(500), False),
            (http_error(502), False),
            (requests.ReadTimeout(), False),
            (dropped, False),
        ]
        for error, retried in cases:
            with self.subTest(error=repr(error)):
                IntelTask.objects.all().delete()
                self.failed(error)

                self.beat()

                self.assertEqual(
                    self.discord.create_message.call_count, int(retried)
                )

    def test_follows_the_group_switch_and_channel(self):
        task = self.failed()
        self.group.intel_task_alerts = False
        self.group.save()
        self.beat()
        self.discord.create_message.assert_not_called()

        self.group.intel_task_alerts = True
        self.group.discord_channel_id = CHANNEL + 1
        self.group.save()
        self.beat()

        self.assertEqual(
            self.discord.create_message.call_args.args, (CHANNEL + 1,)
        )
        post = IntelTaskPost.objects.get(batch=task.batch)
        self.assertEqual(post.channel_id, CHANNEL + 1)

    def test_not_without_an_open_task_or_once_gone(self):
        task = self.failed()
        IntelTask.objects.update(status=IntelTask.Status.CANCELLED)
        self.beat()

        IntelTask.objects.filter(pk=task.pk).update(
            status=IntelTask.Status.OPEN
        )
        IntelTaskPost.objects.update(gone=True)
        self.beat()

        self.discord.create_message.assert_not_called()


class ApiTests(TaskPostTestCase):
    body = {"kind": "scan_system", "system_names": ["Amamake"]}

    def create_through_api(self):
        response = self.run_committed(self.post, "", self.fc, self.body)
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def test_says_when_it_is_posted(self):
        self.assertTrue(self.create_through_api()["posted_to_discord"])

    def test_no_toggle_or_channel_still_creates_the_task(self):
        for changes in (
            {"intel_task_alerts": False},
            {"discord_channel_id": None},
        ):
            TribeGroup.objects.filter(pk=self.group.pk).update(
                **{
                    "intel_task_alerts": True,
                    "discord_channel_id": CHANNEL,
                    **changes,
                }
            )
            self.group.tribe.__class__.objects.filter(
                pk=self.group.tribe_id
            ).update(discord_channel_id=None)

            self.assertFalse(self.create_through_api()["posted_to_discord"])

        self.assertEqual(IntelTask.objects.count(), 2)
        self.assertEqual(IntelTaskPost.objects.count(), 0)
        self.discord.create_message.assert_not_called()

    def test_discord_failure_does_not_fail_the_action(self):
        self.discord.create_message.side_effect = requests.ConnectTimeout
        self.discord.update_message.side_effect = requests.ConnectTimeout
        task_id = self.create_through_api()["tasks"][0]["id"]

        response = self.run_committed(
            self.post, f"/{task_id}/actions/take", self.scout
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "taken")
        self.assertEqual(self.discord.create_message.call_count, 2)
