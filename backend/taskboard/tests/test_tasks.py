import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import Group, Permission, User
from django.test import Client
from django.utils import timezone

from app.test import TestCase
from app.testing import auth_headers
from applications.models import EveCorporationApplication
from discord.models import DiscordGuild
from discord.testing import without_discord_group_sync
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCorporation,
    EvePlayer,
)
from groups.helpers.feature_access import clear_feature_cache
from groups.models import UserCommunityStatus
from taskboard import services, sync
from taskboard.models import (
    Project,
    ProjectTemplate,
    Task,
    TaskPreferences,
    TaskRuleSetting,
    TeamKind,
    Weight,
)
from taskboard.queries import my_tasks, needs_you_count, task_count
from taskboard.rules import RULES
from taskboard.teams import Membership
from tribes.models import (
    Tribe,
    TribeExternalGuild,
    TribeExternalGuildSeat,
    TribeGroup,
    TribeGroupMembership,
)


def make_pilot(name: str, character_id: int, corporation_id=None) -> User:
    user = User.objects.create(username=name)
    character = EveCharacter.objects.create(
        character_id=character_id,
        character_name=name,
        user=user,
        corporation_id=corporation_id,
    )
    EvePlayer.objects.create(
        user=user, primary_character=character, nickname=name
    )
    return user


def team_task(**fields) -> Task:
    now = timezone.now()
    values = {
        "kind": Task.KIND_ASSIGNED,
        "title": "Shared work",
        "team_kind": TeamKind.STAFF,
        "team_role": "payout_codes",
        "opened_at": now,
        "last_activity_at": now,
    }
    values.update(fields)
    return Task.objects.create(**values)


class AutomaticTaskTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.pilot = make_pilot("Teysha", 9001)
        # The pilot's timezone is on record, so only the token rule fires.
        EvePlayer.objects.filter(user=self.pilot).update(prime_time="EU")

    def test_broken_token_opens_a_task_that_closes_once_fixed(self):
        character = EveCharacter.objects.get(character_id=9001)
        character.esi_suspended = True
        character.save()
        sync.sync_rule(RULES["reauth_character"])

        task = Task.objects.get(rule="reauth_character")
        self.assertEqual(task.user, self.pilot)
        self.assertEqual(task.weight, Weight.NEEDS_YOU)
        self.assertEqual(task.title, "Re-add Teysha")

        character.esi_suspended = False
        character.save()
        sync.sync_rule(RULES["reauth_character"])
        task.refresh_from_db()
        self.assertEqual(task.status, Task.STATUS_DONE)
        self.assertEqual(task.close_note, "Closed by itself")

    def test_the_same_thing_breaking_again_reopens_one_row(self):
        character = EveCharacter.objects.get(character_id=9001)
        for suspended in (True, False, True):
            character.esi_suspended = suspended
            character.save()
            sync.sync_rule(RULES["reauth_character"])
        self.assertEqual(
            Task.objects.filter(rule="reauth_character").count(), 1
        )
        self.assertEqual(
            Task.objects.get(rule="reauth_character").status, Task.STATUS_OPEN
        )

    def test_turning_a_rule_off_closes_its_tasks(self):
        character = EveCharacter.objects.get(character_id=9001)
        character.esi_suspended = True
        character.save()
        sync.sync_rule(RULES["reauth_character"])
        setting = TaskRuleSetting.objects.create(
            rule="reauth_character", enabled=False
        )
        sync.sync_rule(RULES["reauth_character"], setting=setting)
        self.assertEqual(
            Task.objects.get(rule="reauth_character").status,
            Task.STATUS_CANCELLED,
        )

    def test_suggestions_stop_asking_and_stay_stopped(self):
        EvePlayer.objects.filter(user=self.pilot).update(prime_time="")
        long_ago = timezone.now() - timedelta(days=31)
        sync.sync_rule(RULES["set_timezone"], now=long_ago)
        sync.sweep()
        task = Task.objects.get(rule="set_timezone")
        self.assertEqual(task.status, Task.STATUS_STOPPED)

        # The pilot still has no timezone, but it doesn't ask again...
        sync.sync_rule(RULES["set_timezone"])
        task.refresh_from_db()
        self.assertEqual(task.status, Task.STATUS_STOPPED)
        # ...until they bring it back.
        services.bring_back(self.pilot, task)
        self.assertEqual(task.status, Task.STATUS_OPEN)

    def test_applications_from_accounts_without_characters_are_skipped(self):
        ghost = User.objects.create(username="m4hx")
        EveCorporationApplication.objects.create(
            corporation_id=98726134, user=ghost, description="Old"
        )
        sync.sync_rule(RULES["review_applications"])
        self.assertFalse(Task.objects.filter(rule="review_applications"))

        EveCorporationApplication.objects.create(
            corporation_id=98726134, user=self.pilot, description="Hi"
        )
        sync.sync_rule(RULES["review_applications"])
        task = Task.objects.get(rule="review_applications")
        self.assertEqual(task.title, "Review 1 application to 98726134")

    def test_sync_user_only_touches_that_pilot(self):
        other = make_pilot("Other", 9002)
        EveCharacter.objects.update(esi_suspended=True)
        sync.sync_user(self.pilot)
        self.assertTrue(
            Task.objects.filter(
                rule="reauth_character", user=self.pilot
            ).exists()
        )
        self.assertFalse(
            Task.objects.filter(rule="reauth_character", user=other).exists()
        )


class DirectorTokenRuleTestCase(TestCase):
    def test_director_token_task_for_tracked_corporation(self):
        EveCorporation.objects.create(
            corporation_id=98000077, name="Mining Corp", track_exits=True
        )
        items = RULES["corp_director_token"].collect(None)
        [item] = [i for i in items if i.team_id == 98000077]
        self.assertEqual(item.title, "Add a director token")
        self.assertEqual(item.detail, "Departures can't be tracked without it")


class MyTasksTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.pilot = make_pilot("Teysha", 9001)
        now = timezone.now()
        base = {
            "kind": Task.KIND_ASSIGNED,
            "user": self.pilot,
            "opened_at": now,
            "last_activity_at": now,
        }
        self.overdue = Task.objects.create(
            title="Overdue",
            when=Task.WHEN_DATE,
            due_date=timezone.localdate() - timedelta(days=1),
            **base,
        )
        self.week = Task.objects.create(title="This week", **base)
        self.relaxed = Task.objects.create(
            title="Whenever", when=Task.WHEN_NO_RUSH, **base
        )
        self.suggestion = Task.objects.create(
            title="Optional", weight=Weight.SUGGESTION, **base
        )

    def test_groups_and_badge(self):
        board = my_tasks(self.pilot)
        self.assertEqual([t["title"] for t in board["now"]], ["Overdue"])
        self.assertEqual(
            [t["title"] for t in board["this_week"]], ["This week"]
        )
        self.assertEqual([t["title"] for t in board["later"]], ["Whenever"])
        self.assertEqual([t["title"] for t in board["minute"]], ["Optional"])
        # Suggestions never count.
        self.assertEqual(board["needs_you"], 3)
        self.assertEqual(needs_you_count(self.pilot), 3)

    def test_snoozed_tasks_leave_the_list_and_the_count(self):
        services.snooze(self.pilot, self.week)
        board = my_tasks(self.pilot)
        self.assertEqual(board["this_week"], [])
        self.assertEqual(board["snoozed"], 1)
        self.assertEqual(needs_you_count(self.pilot), 2)

    def test_badge_counts_every_open_task_the_pilot_holds(self):
        # Suggestions count in the badge; only needs-you tasks turn it yellow.
        self.assertEqual(
            task_count(self.pilot), {"needs_you": 3, "open": 4}
        )

    def test_badge_counts_a_lone_suggestion(self):
        Task.objects.filter(weight=Weight.NEEDS_YOU).delete()
        self.assertEqual(
            task_count(self.pilot), {"needs_you": 0, "open": 1}
        )

    def test_badge_leaves_out_snoozed_closed_and_up_for_grabs_tasks(self):
        services.snooze(self.pilot, self.suggestion)
        Task.objects.filter(pk=self.relaxed.pk).update(
            status=Task.STATUS_DONE
        )
        Task.objects.create(
            title="Up for grabs",
            kind=Task.KIND_ASSIGNED,
            team_kind=TeamKind.STAFF,
            team_role="applications",
            opened_at=timezone.now(),
            last_activity_at=timezone.now(),
        )
        self.assertEqual(
            task_count(self.pilot), {"needs_you": 2, "open": 2}
        )

    def test_hiding_suggestions(self):
        TaskPreferences.objects.create(user=self.pilot, show_suggestions=False)
        self.assertEqual(my_tasks(self.pilot)["minute"], [])
        self.assertEqual(
            task_count(self.pilot), {"needs_you": 3, "open": 3}
        )

    def test_pausing_and_on_leave_zero_the_count(self):
        prefs = TaskPreferences.objects.create(user=self.pilot, paused=True)
        self.assertEqual(needs_you_count(self.pilot), 0)
        prefs.paused = False
        prefs.save()
        # bulk_create skips the Discord group sync signal.
        UserCommunityStatus.objects.bulk_create(
            [
                UserCommunityStatus(
                    user=self.pilot,
                    status=UserCommunityStatus.STATUS_ON_LEAVE,
                )
            ]
        )
        self.assertEqual(needs_you_count(self.pilot), 0)
        self.assertEqual(task_count(self.pilot), {"needs_you": 0, "open": 0})
        self.assertTrue(my_tasks(self.pilot)["paused"])

    def test_not_now_is_for_suggestions_only(self):
        with self.assertRaises(services.TaskError):
            services.not_now(self.pilot, self.week)
        services.not_now(self.pilot, self.suggestion)
        self.assertEqual(self.suggestion.status, Task.STATUS_STOPPED)
        self.assertEqual(len(my_tasks(self.pilot)["stopped"]), 1)


class ActionsTestCase(TestCase):
    def setUp(self):
        super().setUp()
        clear_feature_cache()
        self.pilot = make_pilot("Teysha", 9001)
        self.root = User.objects.create_superuser("root", "r@x", "pw")

    def tearDown(self):
        clear_feature_cache()
        super().tearDown()

    def test_a_repeating_task_never_stacks(self):
        task = services.create_task(
            self.root,
            title="Schedule next week's fleets",
            assignee=self.pilot,
        )
        task.recurrence = "weekly:3"
        task.save()
        services.mark_done(self.pilot, task)
        services.mark_done(
            self.pilot,
            Task.objects.get(status=Task.STATUS_OPEN, title=task.title),
        )
        open_copies = Task.objects.filter(
            title=task.title, status=Task.STATUS_OPEN
        )
        self.assertEqual(open_copies.count(), 1)
        self.assertEqual(open_copies.get().due_date.weekday(), 3)

    def test_hand_back_returns_the_task_to_its_author(self):
        task = services.create_task(
            self.root, title="Write the guide", assignee=self.pilot
        )
        services.hand_back(self.pilot, task)
        task.refresh_from_db()
        self.assertEqual(task.user, self.root)
        self.assertEqual(task.detail, "Teysha handed it back")

    def test_only_the_team_can_take_shared_work(self):
        task = team_task()
        with self.assertRaises(services.TaskError) as raised:
            services.take(self.pilot, task)
        self.assertEqual(raised.exception.status_code, 403)
        services.take(self.root, task)
        self.assertEqual(task.user, self.root)
        with self.assertRaises(services.TaskError):
            services.take(self.root, task)

    def test_quiet_claims_return_to_the_team(self):
        task = team_task(rule="map_payout_codes", source_key="screen:x")
        services.take(self.root, task)
        Task.objects.filter(pk=task.pk).update(
            last_activity_at=timezone.now() - timedelta(days=15)
        )
        sync.sweep()
        task.refresh_from_db()
        self.assertIsNone(task.user)
        self.assertIsNone(task.claimed_at)

    def test_untouched_assigned_tasks_ask_their_author_then_close(self):
        task = services.create_task(
            self.root, title="Update the SRP guide", assignee=self.pilot
        )
        Task.objects.filter(pk=task.pk).update(
            last_activity_at=timezone.now() - timedelta(days=31)
        )
        sync.sweep()
        task.refresh_from_db()
        self.assertIsNotNone(task.still_needed_asked_at)
        self.assertEqual(
            [t["title"] for t in my_tasks(self.root)["minute"]],
            ["Update the SRP guide"],
        )
        Task.objects.filter(pk=task.pk).update(
            still_needed_asked_at=timezone.now() - timedelta(days=15)
        )
        sync.sweep()
        task.refresh_from_db()
        self.assertEqual(task.status, Task.STATUS_STOPPED)

    def test_keep_clears_the_question(self):
        task = services.create_task(
            self.root, title="Still wanted", assignee=self.pilot
        )
        Task.objects.filter(pk=task.pk).update(
            still_needed_asked_at=timezone.now()
        )
        task.refresh_from_db()
        services.keep(self.root, task)
        task.refresh_from_db()
        self.assertIsNone(task.still_needed_asked_at)

    def test_thanks_go_to_finished_work_once(self):
        task = services.create_task(
            self.root, title="Seed hulls", assignee=self.pilot
        )
        services.mark_done(self.pilot, task)
        services.thank(self.root, task)
        self.assertEqual(task.thanked_by, self.root)
        with self.assertRaises(services.TaskError):
            services.thank(self.pilot, task)

    def test_line_pilots_cannot_give_out_tasks(self):
        with self.assertRaises(services.TaskError) as raised:
            services.create_task(self.pilot, title="x", assignee=self.root)
        self.assertEqual(raised.exception.status_code, 403)


class ProjectTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.root = User.objects.create_superuser("root", "r@x", "pw")
        self.lead = make_pilot("Sycamoria", 9100)

    def test_a_template_fills_in_stages_and_tasks(self):
        template = ProjectTemplate.objects.get(kind="campaign")
        project = services.create_project(
            self.root,
            name="December campaign",
            lead=self.lead,
            template=template,
        )
        self.assertEqual(
            list(project.stages.values_list("name", flat=True)),
            ["Before it starts", "While it runs", "Wrap up"],
        )
        self.assertEqual(project.tasks.count(), template.tasks.count())
        shared = project.tasks.get(title="Accept the week's targets")
        self.assertEqual(shared.team_role, "campaigns")
        self.assertIsNone(shared.user)
        self.assertEqual(shared.due_date.weekday(), 0)
        self.assertEqual(
            project.tasks.get(title="Write the campaign orders").user,
            self.lead,
        )

    def test_only_the_lead_posts_updates_and_finishes(self):
        project = services.create_project(
            self.root, name="Town Hall #39", lead=self.lead
        )
        stranger = make_pilot("Stranger", 9200)
        with self.assertRaises(services.TaskError):
            services.post_update(stranger, project, "on_track", "Fine")
        services.post_update(self.lead, project, "at_risk", "Slides late")
        self.assertEqual(project.updates.get().health, "at_risk")
        services.finish_project(self.lead, project)
        self.assertEqual(project.status, Project.STATUS_FINISHED)


class TasksApiTestCase(TestCase):
    def setUp(self):
        super().setUp()
        clear_feature_cache()
        self.client = Client()
        self.root = User.objects.create_superuser("root", "r@x", "pw")
        self.pilot = make_pilot("Teysha", 9001)

    def tearDown(self):
        clear_feature_cache()
        super().tearDown()

    def get(self, path, user):
        return self.client.get(f"/api/tasks{path}", **auth_headers(user))

    def post(self, path, user, body=None):
        return self.client.post(
            f"/api/tasks{path}",
            data=json.dumps(body or {}),
            content_type="application/json",
            **auth_headers(user),
        )

    def test_requires_sign_in(self):
        self.assertEqual(401, self.client.get("/api/tasks/mine").status_code)

    def test_my_tasks_refreshes_my_own_automatic_tasks(self):
        EveCharacter.objects.filter(character_id=9001).update(
            esi_suspended=True
        )
        response = self.get("/mine", self.pilot)
        self.assertEqual(response.status_code, 200)
        titles = [row["title"] for row in response.json()["this_week"]]
        self.assertIn("Re-add Teysha", titles)
        self.assertEqual(
            self.get("/mine/count", self.pilot).json(),
            # The re-add task, plus the pilot's automatic suggestion.
            {"needs_you": 1, "open": 2},
        )

    def test_actions(self):
        created = self.post(
            "",
            self.root,
            {"title": "Write the guide", "assignee_id": self.pilot.pk},
        )
        self.assertEqual(created.status_code, 201)
        task_id = created.json()["id"]
        self.assertIn("done", created.json()["actions"] + ["done"])
        done = self.post(f"/{task_id}/actions/done", self.pilot)
        self.assertEqual(done.status_code, 200)
        self.assertEqual(done.json()["status"], "done")
        self.assertEqual(
            400,
            self.post(f"/{task_id}/actions/explode", self.pilot).status_code,
        )

    def test_task_links_must_be_http_or_a_site_path(self):
        # OPS-1: the link is the assignee's "Show" href.
        for link in ("javascript:alert(document.domain)", "data:text/html,x"):
            response = self.post(
                "",
                self.root,
                {
                    "title": "Check your fit",
                    "assignee_id": self.pilot.pk,
                    "link_url": link,
                },
            )
            self.assertEqual(response.status_code, 422, link)
        self.assertFalse(Task.objects.filter(title="Check your fit").exists())
        response = self.post(
            "/projects",
            self.root,
            {"name": "Bad link", "link_url": "javascript:alert(1)"},
        )
        self.assertEqual(response.status_code, 422)
        for link in ("/fleets/1", "https://discord.com/channels/1/2", ""):
            response = self.post(
                "",
                self.root,
                {
                    "title": "Fine",
                    "assignee_id": self.pilot.pk,
                    "link_url": link,
                },
            )
            self.assertEqual(response.status_code, 201, link)

    def test_strangers_cannot_see_other_pilots_tasks(self):
        task = services.create_task(
            self.root, title="Private", assignee=self.root
        )
        self.assertEqual(404, self.get(f"/{task.pk}", self.pilot).status_code)

    def test_line_pilots_cannot_assign(self):
        response = self.post(
            "", self.pilot, {"title": "x", "assignee_id": self.root.pk}
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            403, self.get("/assignees?q=te", self.pilot).status_code
        )

    def test_comments(self):
        task = services.create_task(
            self.root, title="Discuss", assignee=self.pilot
        )
        response = self.post(
            f"/{task.pk}/comments", self.pilot, {"body": "I can take Thursday"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["comments"][0]["body"], "I can take Thursday"
        )

    def test_projects(self):
        template = ProjectTemplate.objects.get(kind="doctrine")
        created = self.post(
            "/projects",
            self.root,
            {"name": "Stabber Fleet Issue", "template_id": template.pk},
        )
        self.assertEqual(created.status_code, 201)
        project_id = created.json()["id"]
        self.assertEqual(created.json()["tasks_total"], template.tasks.count())
        listing = self.get("/projects", self.root).json()
        self.assertEqual([row["id"] for row in listing["open"]], [project_id])
        # A line pilot with no tasks in it doesn't see it.
        self.assertEqual(
            404, self.get(f"/projects/{project_id}", self.pilot).status_code
        )
        update = self.post(
            f"/projects/{project_id}/updates",
            self.root,
            {"health": "on_track", "body": "Fits agreed"},
        )
        self.assertEqual(update.json()["health"], "on_track")

    def test_team_views_are_for_leaders(self):
        corporation = EveCorporation.objects.create(
            corporation_id=98726134, name="Rattini Tribe"
        )
        self.assertEqual(
            404,
            self.get(
                f"/teams/corporation/{corporation.corporation_id}", self.pilot
            ).status_code,
        )
        self.assertEqual(
            self.get("/teams", self.pilot).json()["corporations"], []
        )

    def test_admins_see_only_the_corporations_they_direct(self):
        alliance = EveAlliance.objects.create(
            alliance_id=99011978, name="Minmatar Fleet Alliance"
        )
        led = EveCorporation.objects.create(
            corporation_id=98726134, name="Rattini Tribe", alliance=alliance
        )
        EveCorporation.objects.create(
            corporation_id=98000002, name="Other Corp", alliance=alliance
        )
        director = EveCharacter.objects.create(
            character_id=9300, character_name="Root", user=self.root
        )
        led.directors.add(director)
        corporations = self.get("/teams", self.root).json()["corporations"]
        self.assertEqual(
            [row["name"] for row in corporations], ["Rattini Tribe"]
        )
        self.assertEqual(
            404, self.get("/teams/corporation/98000002", self.root).status_code
        )

    def test_alliance_members_do_not_see_application_review_tasks(self):
        with without_discord_group_sync():
            self._alliance_members_do_not_see_application_review_tasks()

    def _alliance_members_do_not_see_application_review_tasks(self):
        alliance = Group.objects.create(name="Alliance")
        alliance.permissions.set(
            Permission.objects.filter(
                content_type__app_label="applications",
                codename__in=[
                    "view_evecorporationapplication",
                    "change_evecorporationapplication",
                ],
            )
        )
        member = make_pilot("Member", 9102)
        member.groups.add(alliance)
        EveCorporation.objects.create(
            corporation_id=98726134, name="Rattini Tribe"
        )
        EveCorporationApplication.objects.create(
            corporation_id=98726134, user=self.pilot, description="Hi"
        )
        sync.sync_rule(RULES["review_applications"])
        title = "Review 1 application to Rattini Tribe"
        grabbed = [row["title"] for row in my_tasks(member)["up_for_grabs"]]
        self.assertNotIn(title, grabbed)

        recruiter_group = Group.objects.create(name="Corp L3ARN Recruiter")
        recruiter_group.permissions.set(alliance.permissions.all())
        recruiter = make_pilot("Recruiter", 9103)
        recruiter.groups.add(alliance, recruiter_group)
        grabbed = [row["title"] for row in my_tasks(recruiter)["up_for_grabs"]]
        self.assertIn(title, grabbed)

    def test_admins_get_application_tasks_only_where_they_lead(self):
        membership = Membership(self.root)
        self.assertFalse(
            membership.can_act("corporation", 98726134, "recruiters")
        )

    def test_suggestions_are_never_listed_by_name(self):
        response = self.get(
            "/teams/corporation/1/rules/set_timezone", self.root
        )
        self.assertEqual(response.status_code, 404)

    def test_rule_settings_are_for_task_admins(self):
        self.assertEqual(403, self.get("/rules", self.pilot).status_code)
        rules = self.get("/rules", self.root).json()
        self.assertEqual({row["rule"] for row in rules}, set(RULES))
        response = self.client.patch(
            "/api/tasks/rules/set_timezone",
            data=json.dumps({"stop_after_days": 10}),
            content_type="application/json",
            **auth_headers(self.root),
        )
        self.assertEqual(response.json()["stop_after_days"], 10)

    def test_a_rule_day_value_can_be_cleared(self):
        # OPS-18 (#3458): null meant "unchanged", so 5 stayed 5 forever.
        TaskRuleSetting.objects.create(
            rule="set_timezone", stop_after_days=5, remind_after_days=7
        )

        def send(body):
            return self.client.patch(
                "/api/tasks/rules/set_timezone",
                data=json.dumps(body),
                content_type="application/json",
                **auth_headers(self.root),
            )

        send({"enabled": False})
        setting = TaskRuleSetting.objects.get(rule="set_timezone")
        self.assertEqual(setting.stop_after_days, 5)
        send({"stop_after_days": None, "remind_after_days": 9})
        setting.refresh_from_db()
        self.assertIsNone(setting.stop_after_days)
        self.assertEqual(setting.remind_after_days, 9)
        self.assertFalse(setting.enabled)

    def test_chiefs_assign_only_to_their_own_people(self):
        # OPS-2 (#3458): any leader could task anyone on the site.
        chief = make_pilot("Chief", 9101)
        tribe = Tribe.objects.create(name="Pulse", slug="pulse", chief=chief)
        group = TribeGroup.objects.create(
            tribe=tribe, name="Thinkspeak", code="pulse.thinkspeak"
        )
        member = make_pilot("Tellus Member", 9102)
        TribeGroupMembership.objects.create(
            user=member,
            tribe_group=group,
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        stranger = make_pilot("Tellus Stranger", 9103)
        nobody = User.objects.create(username="no-character")
        for outsider in (stranger, nobody):
            response = self.post(
                "", chief, {"title": "x", "assignee_id": outsider.pk}
            )
            self.assertEqual(response.status_code, 403)
        self.assertFalse(Task.objects.filter(created_by=chief).exists())
        response = self.post(
            "", chief, {"title": "x", "assignee_id": member.pk}
        )
        self.assertEqual(response.status_code, 201, response.content)
        found = self.get("/assignees?q=tellus", chief).json()["people"]
        self.assertEqual([row["user_id"] for row in found], [member.pk])

    def test_staff_assign_to_alliance_pilots_only(self):
        # OPS-2 (#3458): manage-screen staff reach the member alliances.
        alliance = EveAlliance.objects.create(
            alliance_id=99011978, name="Minmatar Fleet Alliance"
        )
        EveCorporation.objects.create(
            corporation_id=98726134, name="Rattini Tribe", alliance=alliance
        )
        staff = make_pilot("Staffer", 9201)
        member = make_pilot("Alliance Pilot", 9202, corporation_id=98726134)
        stranger = make_pilot("Neutral Pilot", 9203, corporation_id=98000001)
        screens = [SimpleNamespace(key="payout_codes")]
        with patch("taskboard.teams.reachable_screens", return_value=screens):
            membership = Membership(staff)
            self.assertTrue(membership.can_assign_to(member))
            self.assertTrue(membership.can_assign_to(staff))
            self.assertFalse(membership.can_assign_to(stranger))

    def test_a_task_cannot_be_due_in_the_past(self):
        # OPS-9 (#3458): due_date=2020-01-01 was accepted.
        response = self.post(
            "",
            self.root,
            {
                "title": "Late",
                "assignee_id": self.pilot.pk,
                "when": "date",
                "due_date": "2020-01-01",
            },
        )
        self.assertEqual(response.status_code, 400)
        response = self.post(
            "",
            self.root,
            {
                "title": "On time",
                "assignee_id": self.pilot.pk,
                "when": "date",
                "due_date": timezone.localdate().isoformat(),
            },
        )
        self.assertEqual(response.status_code, 201, response.content)

    def test_assigned_tasks_never_show_the_site_username(self):
        # OPS-10 (#3458): the row read "<username> asked".
        response = self.post(
            "",
            self.root,
            {"title": "Write the guide", "assignee_id": self.pilot.pk},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["detail"], "")
        self.assertNotIn("root", Task.objects.get().detail)
        task_id = response.json()["id"]
        handed = self.post(f"/{task_id}/actions/hand_back", self.pilot)
        self.assertEqual(handed.status_code, 200)
        self.assertEqual(Task.objects.get().detail, "Teysha handed it back")

    def test_preferences(self):
        response = self.client.patch(
            "/api/tasks/preferences",
            data=json.dumps({"paused": True}),
            content_type="application/json",
            **auth_headers(self.pilot),
        )
        self.assertEqual(
            response.json(),
            {
                "show_suggestions": True,
                "paused": True,
                "on_leave": False,
                "dm_weekly": False,
                "dm_reminders": False,
                "dm_assigned": False,
                "quiet_start": None,
                "quiet_end": None,
            },
        )


class WatchedRuleRefreshTestCase(TestCase):
    """A team task follows the rows it is about without waiting for beat."""

    def setUp(self):
        super().setUp()
        self.tribe = Tribe.objects.create(name="Capitals", slug="capitals")
        self.group = TribeGroup.objects.create(tribe=self.tribe, name="Dreads")
        self.pilot = make_pilot("Jaru", 9101)

    def ask_to_join(self, user, when=None):
        membership = TribeGroupMembership.objects.create(
            tribe_group=self.group, user=user, status="pending"
        )
        if when:
            TribeGroupMembership.objects.filter(pk=membership.pk).update(
                created_at=when
            )
        return membership

    def test_handling_the_last_request_closes_the_task_on_commit(self):
        membership = self.ask_to_join(self.pilot)
        sync.sync_rule(RULES["review_join_requests"])
        task = Task.objects.get(rule="review_join_requests")
        self.assertEqual(task.title, "Review 1 request to join Dreads")

        with self.captureOnCommitCallbacks(execute=True):
            membership.status = "inactive"
            membership.save()

        task.refresh_from_db()
        self.assertEqual(task.status, Task.STATUS_DONE)
        self.assertEqual(task.close_note, "Closed by itself")

    def test_a_new_request_opens_the_task_on_commit(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.ask_to_join(self.pilot)
        self.assertTrue(
            Task.objects.filter(
                rule="review_join_requests", status=Task.STATUS_OPEN
            ).exists()
        )

    def test_unwatched_saves_queue_nothing(self):
        with self.captureOnCommitCallbacks() as callbacks:
            EveCharacter.objects.filter(character_id=9101).first().save()
        self.assertEqual(callbacks, [])

    def test_waiting_follows_the_oldest_request_still_waiting(self):
        now = timezone.now()
        old = self.ask_to_join(self.pilot, when=now - timedelta(days=120))
        sync.sync_rule(RULES["review_join_requests"], now=now)
        task = Task.objects.get(rule="review_join_requests")
        self.assertEqual((now - task.opened_at).days, 120)

        newer = make_pilot("Revolution", 9102)
        self.ask_to_join(newer, when=now - timedelta(days=2))
        old.status = "active"
        old.save()
        sync.sync_rule(RULES["review_join_requests"], now=now)

        task.refresh_from_db()
        self.assertEqual(task.status, Task.STATUS_OPEN)
        self.assertEqual((now - task.opened_at).days, 2)


class ExternalGuildCleanupRuleTestCase(TestCase):
    """#3232: a seat the bot can't kick is a task for the group's chiefs."""

    def setUp(self):
        super().setUp()
        tribe = Tribe.objects.create(name="Pulse", slug="pulse")
        self.group = TribeGroup.objects.create(
            tribe=tribe, name="Fishermen", code="pulse.fishermen"
        )
        guild = DiscordGuild.objects.create(
            guild_id=834087499658952735, name="Fishermen Discord"
        )
        self.binding = TribeExternalGuild.objects.create(
            tribe_group=self.group, guild=guild, member_role_id=111
        )
        self.seat = TribeExternalGuildSeat.objects.create(
            binding=self.binding,
            discord_user_id=124039469488799746,
            discord_username="pilot",
            eve_name="Gray Vixen",
            status=TribeExternalGuildSeat.STATUS_CLEANUP_FAILED,
            failure_count=3,
            last_error=(
                "kick: 403 Missing Permissions (code 50013). Member is still "
                "in the guild; the bot cannot kick them (role hierarchy or "
                "missing Kick Members)."
            ),
        )

    def test_a_stuck_seat_opens_one_task_for_the_group(self):
        sync.sync_rule(RULES["external_guild_cleanup"])
        sync.sync_rule(RULES["external_guild_cleanup"])

        task = Task.objects.get(rule="external_guild_cleanup")
        self.assertEqual(task.status, Task.STATUS_OPEN)
        self.assertEqual(
            task.title, "Remove Gray Vixen from Fishermen Discord"
        )
        self.assertIn("Kick Members", task.detail)
        self.assertEqual(task.team_kind, TeamKind.TRIBE_GROUP)
        self.assertEqual(task.team_id, self.group.pk)
        self.assertEqual(
            task.source_key, f"external_guild_seat:{self.seat.pk}"
        )

    def test_the_task_closes_once_the_seat_is_removed(self):
        sync.sync_rule(RULES["external_guild_cleanup"])
        self.seat.status = TribeExternalGuildSeat.STATUS_REMOVED
        self.seat.save()
        sync.sync_rule(RULES["external_guild_cleanup"])

        task = Task.objects.get(rule="external_guild_cleanup")
        self.assertEqual(task.status, Task.STATUS_DONE)

    def test_a_switched_off_binding_still_shows_its_stuck_seats(self):
        self.binding.is_active = False
        self.binding.save()
        sync.sync_rule(RULES["external_guild_cleanup"])
        self.assertTrue(Task.objects.filter(rule="external_guild_cleanup"))
