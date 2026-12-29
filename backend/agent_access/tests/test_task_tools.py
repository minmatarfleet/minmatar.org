"""Giving tasks, running projects and help tickets (#3850, step 6)."""

from datetime import timedelta
from unittest import mock

from django.test import SimpleTestCase
from django.utils import timezone

from agent_access import help_ticket_tools, task_tools
from agent_access.discord_api import AgentDiscordError
from agent_access.rules import RuleRefused
from agent_access.site_calls import SiteRefused
from agent_access.tests.test_change_tools import ChangeCase
from discord.models import DiscordUser
from help_tickets.models import (
    HelpRequestCategory,
    HelpTicket,
    HelpTicketPanel,
)
from taskboard.models import Project, Task

GIVE = next(t for t in task_tools.TASK_TOOLS if t.name == "give_task")


class LeaderCase(ChangeCase):
    def setUp(self):
        super().setUp()
        self.corporation_led = self.corporation(98000001, ceo=self.pilot)
        self.recruit = self.member("recruit")
        self.main_in(self.recruit, 9300, 98000001)
        self.stranger = self.member("stranger")
        self.main_in(self.stranger, 9301, 98000002)


class GiveTaskTest(LeaderCase):
    def applied(self, user=None, **args):
        plan = GIVE.plan(user or self.pilot, args)
        self.assertEqual(plan.now(), plan.before)
        plan.save()
        self.assertEqual(plan.now(), plan.after)
        return plan

    def test_a_leader_gives_one_pilot_a_task(self):
        due = timezone.localdate() + timedelta(days=5)
        plan = self.applied(
            action="give",
            to="pilot 9300",
            title="Move the Rifters",
            details="All ten of them",
            due_date=due.isoformat(),
            link="https://my.minmatar.org/ships/",
        )
        task = Task.objects.get(title="Move the Rifters")
        self.assertEqual(
            (task.user, task.created_by, task.due_date, task.body),
            (self.recruit, self.pilot, due, "All ten of them"),
        )
        self.assertIn("All ten of them", plan.text)

    def test_the_date_and_the_stage_are_the_ones_saved(self):
        base = {"action": "give", "to": "pilot 9300", "title": "Move"}
        project = Project.objects.create(name="Haul", lead=self.pilot)
        for more in (
            {"when": "this_week", "due_date": "2099-01-05"},
            {"when": "date"},
            {"stage_id": 1},
            {"project_id": project.pk, "stage_id": 999},
        ):
            with self.subTest(more), self.assertRaises(RuleRefused):
                GIVE.plan(self.pilot, {**base, **more})
        plan = self.applied(**base, project_id=project.pk)
        self.assertIn("in the project “Haul”", plan.after)

    def test_someone_the_pilot_does_not_lead_is_not_found(self):
        with self.assertRaises(Exception) as caught:
            GIVE.plan(
                self.pilot,
                {"action": "give", "to": "stranger", "title": "Do this"},
            )
        self.assertIn("one clear target", str(caught.exception))

    def test_a_pilot_who_leads_nobody_gives_nothing(self):
        with self.assertRaises(SiteRefused):
            GIVE.plan(
                self.recruit,
                {"action": "give", "to": "recruit", "title": "Do this"},
            )

    def test_an_unsafe_link_is_a_wrong_argument(self):
        with self.assertRaises(Exception) as caught:
            GIVE.plan(
                self.pilot,
                {
                    "action": "give",
                    "to": "Pilot 9300",
                    "title": "Do this",
                    "link": "javascript:alert(1)",
                },
            )
        self.assertIn("a value that fits", str(caught.exception))

    def test_a_reminder_goes_out_once(self):
        now = timezone.now()
        task = self.task(
            kind=Task.KIND_AUTOMATIC,
            rule="reauth_character",
            title="Log in with EVE again",
            user=self.recruit,
            opened_at=now - timedelta(days=60),
        )
        where = {
            "action": "remind",
            "team_kind": "corporation",
            "team_id": 98000001,
            "rule": "reauth_character",
            "task_id": task.pk,
        }
        with self.assertRaises(SiteRefused) as caught:
            GIVE.plan(self.pilot, where)
        self.assertIn("turned on reminders", str(caught.exception))
        with mock.patch(
            "taskboard.queries.wants_reminders", return_value=True
        ), mock.patch(
            "taskboard.messages.wants_reminders", return_value=True
        ), mock.patch(
            "taskboard.messages.send_task_message"
        ) as sent:
            self.applied(**where)
            again = GIVE.plan(self.pilot, where)
        sent.assert_called_once()
        self.assertEqual(again.before, again.after)
        with self.assertRaises(SiteRefused):
            GIVE.plan(self.stranger, where)


class RunProjectTest(LeaderCase):
    def test_a_project_starts_gets_an_update_and_finishes(self):
        self.change("run_project", action="start", name="Move home")
        project = Project.objects.get()
        self.assertEqual(project.lead, self.pilot)
        self.change(
            "run_project",
            action="update",
            project_id=project.pk,
            health="at_risk",
            details="No freighter yet",
        )
        self.assertEqual(project.updates.get().body, "No freighter yet")
        task = self.task(project=project)
        preview = self.preview(
            "run_project", action="finish", project_id=project.pk
        )
        self.assertEqual(preview["current"], "Open, 1 open tasks")
        self.change("run_project", action="finish", project_id=project.pk)
        task.refresh_from_db()
        self.assertEqual(task.status, Task.STATUS_CANCELLED)
        self.refused(
            "the site said no",
            "run_project",
            action="update",
            project_id=project.pk,
            health="on_track",
            details="More",
        )

    def test_only_the_lead_runs_it(self):
        theirs = Project.objects.create(name="Theirs", lead=self.stranger)
        text = self.refused(
            "the site said no",
            "run_project",
            action="finish",
            project_id=theirs.pk,
        )
        self.assertNotIn("Theirs", text)
        # One they started for someone else: seen, not theirs to finish.
        given = Project.objects.create(
            name="Given", lead=self.recruit, created_by=self.pilot
        )
        text = self.refused(
            "the site said no",
            "run_project",
            action="finish",
            project_id=given.pk,
        )
        self.assertIn("lead", text)

    def test_a_wrong_date_or_a_second_start_is_refused(self):
        start = {"action": "start", "name": "Move home"}
        self.refused(
            "a value that fits", "run_project", **start, target_date="soon"
        )
        self.change("run_project", **start)
        self.refused("nothing to change", "run_project", **start)


class HelpTicketTest(ChangeCase):
    def setUp(self):
        super().setUp()
        self.topic = HelpRequestCategory.objects.create(
            title="Freight", code="supply.freighters", description="Hello"
        )
        self.helper = self.member("helper")
        DiscordUser.objects.create(
            id=222222222222222222, user=self.helper, discord_tag="h"
        )
        self.topic.assignees.add(self.helper)
        HelpTicketPanel.objects.update_or_create(
            pk=1, defaults={"channel_id": 777777777777777777}
        )
        patch = mock.patch.object(help_ticket_tools, "discord_api")
        self.discord = patch.start()
        self.addCleanup(patch.stop)
        self.discord.create_thread.return_value = {"id": "888888888888888888"}

    def link(self):
        DiscordUser.objects.create(
            id=111111111111111111, user=self.pilot, discord_tag="p"
        )

    def open(self, **more):
        return {
            "action": "open",
            "topic": "Freight",
            "details": "My contract is stuck",
            **more,
        }

    def test_a_ticket_opens_as_the_bot_opens_one(self):
        self.link()
        self.change("open_help_ticket", **self.open())
        ticket = HelpTicket.objects.get()
        self.assertEqual(
            (ticket.opener, ticket.body, ticket.thread_name),
            (self.pilot, "My contract is stuck", "supply-freighters-pilot"),
        )
        channel, thread = self.discord.create_thread.call_args.args
        self.assertEqual(channel, "777777777777777777")
        self.assertEqual((thread["type"], thread["invitable"]), (12, False))
        self.discord.add_thread_member.assert_called_once_with(
            "888888888888888888", "111111111111111111"
        )
        _, message = self.discord.post_message.call_args.args
        self.assertEqual(message["content"], "<@222222222222222222>")
        self.assertEqual(
            message["allowed_mentions"],
            {"parse": [], "users": ["222222222222222222"]},
        )
        self.assertIn("My contract is stuck", str(message["embeds"]))

        text = self.refused(
            "the site said no", "open_help_ticket", **self.open()
        )
        self.assertIn("a moment ago", text)

    def test_a_ticket_nobody_was_told_about_is_not_kept(self):
        self.link()
        self.discord.post_message.side_effect = AgentDiscordError("no", 403)
        preview = self.preview("open_help_ticket", **self.open())
        self.refused(
            "the site said no",
            "open_help_ticket",
            **self.open(),
            **self.confirmed(preview),
        )
        self.assertFalse(HelpTicket.objects.exists())
        self.discord.close_thread.assert_called_once()

    def test_a_ticket_stays_when_discord_may_have_told_the_team(self):
        self.link()
        self.discord.post_message.side_effect = AgentDiscordError("timeout")
        preview = self.preview("open_help_ticket", **self.open())
        self.refused(
            "the site said no",
            "open_help_ticket",
            **self.open(),
            **self.confirmed(preview),
        )
        self.assertEqual(HelpTicket.objects.count(), 1)
        self.discord.close_thread.assert_not_called()
        self.refused("the site said no", "open_help_ticket", **self.open())

    def test_the_longest_topic_and_details_fit_one_message(self):
        self.topic.description = "x" * 4000
        ticket = HelpTicket(pk=1, body="y" * help_ticket_tools.MAX_BODY)
        message = (
            help_ticket_tools._message(  # pylint: disable=protected-access
                self.topic, ticket, "z" * 150
            )
        )
        size = sum(
            len(e["title"])
            + len(e["description"])
            + len(e.get("footer", {}).get("text", ""))
            for e in message["embeds"]
        )
        self.assertLessEqual(size, 6000)

    def test_a_ticket_needs_a_linked_discord_a_live_topic_and_clean_text(self):
        self.refused("the site said no", "open_help_ticket", **self.open())
        self.link()
        self.refused(
            "clean text", "open_help_ticket", **self.open(details="@everyone")
        )
        self.topic.is_active = False
        self.topic.save()
        self.refused("one clear target", "open_help_ticket", **self.open())
        self.discord.create_thread.assert_not_called()

    def ticket(self, user, thread_id=5):
        return HelpTicket.objects.create(
            category=self.topic,
            opener=user,
            opener_discord_id=1,
            thread_id=thread_id,
            thread_name="t",
            body="b",
        )

    def test_the_pilot_closes_only_their_own(self):
        mine = self.ticket(self.pilot)
        theirs = self.ticket(self.helper, 6)
        text = self.refused(
            "a value that fits", "open_help_ticket", action="close"
        )
        self.assertIn(str(mine.pk), text)
        self.refused(
            "the site said no",
            "open_help_ticket",
            action="close",
            ticket_id=theirs.pk,
        )
        self.change(
            "open_help_ticket",
            action="close",
            ticket_id=mine.pk,
            details="Solved",
        )
        mine.refresh_from_db()
        self.assertEqual(
            (mine.closed_by, mine.close_reason), (self.pilot, "Solved")
        )
        self.discord.close_thread.assert_called_once_with("5")

    def test_a_ticket_closes_once_its_note_is_posted(self):
        mine = self.ticket(self.pilot)
        self.discord.close_thread.side_effect = AgentDiscordError("no")
        args = {"action": "close", "ticket_id": mine.pk}
        self.change("open_help_ticket", **args)
        mine.refresh_from_db()
        self.assertEqual(mine.status, HelpTicket.STATUS_CLOSED)


class ProjectFinishTest(LeaderCase):
    def test_a_task_added_after_the_preview_stops_the_finish(self):
        project = Project.objects.create(name="Move", lead=self.pilot)
        args = {"action": "finish", "project_id": project.pk}
        preview = self.preview("run_project", **args)
        task = self.task(project=project)
        self.refused(
            "know the current value",
            "run_project",
            **args,
            **self.confirmed(preview),
        )
        task.refresh_from_db()
        self.assertEqual(task.status, Task.STATUS_OPEN)


class ThreadNameTest(SimpleTestCase):
    def test_a_name_discord_takes(self):
        name = help_ticket_tools._thread_name  # pylint: disable=W0212
        self.assertEqual(
            name("supply.freighters", "A_b C"), "supply-freighters-a-b-c"
        )
        self.assertEqual(name("", "…"), "help-ticket")
        self.assertEqual(len(name("x" * 80, "y" * 80)), 100)
