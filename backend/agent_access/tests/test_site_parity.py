"""An assistant and the website answer the same pilot the same way.

Most pilot tools call the website's own endpoint functions, so they can't
answer more than it does. These tests hold what that leaves open: the
endpoint's sign-in class, which a direct call skips, and the corporation
tools, which have gates of their own.
"""

import inspect
from datetime import timedelta

from django.contrib.auth.models import Group
from django.utils import timezone

from agent_access import (
    buy_order_tools,
    change_tools,
    fight_tools,
    fitting_tools,
    fleet_request_tools,
    fleet_tools,
    industry_tools,
    industry_work_tools,
    market_tools,
    order_tools,
    read_tools,
    rules,
    site_calls,
    trade_setting_tools,
)
from agent_access.models import (
    AgentAreaSwitch,
    AgentPilotCall,
    AgentPilotSettings,
)
from agent_access.tests.test_read_tools import ReadCase
from applications.models import EveCorporationApplication
from authentication import AuthBearer, AuthLenient, AuthOptional
from eveonline.models import EveCorporation
from exits.models import STATUS_CONFIRMED, Departure
from fleets.models import EveFleet
from groups.helpers.feature_access import clear_feature_cache
from groups.models import PilotFeature
from taskboard.models import Task
from tribes.models import Tribe, TribeGroup, TribeGroupMembership

# These only say who is calling. A class that also decided what they may do
# would be skipped by a tool that calls the endpoint function.
SIGN_IN_ONLY = {AuthBearer, AuthOptional, AuthLenient}


def without_nulls(data):
    if isinstance(data, dict):
        return {k: without_nulls(v) for k, v in data.items() if v is not None}
    if isinstance(data, list):
        return [without_nulls(item) for item in data]
    return data


class EndpointRightsTest(ReadCase):
    def endpoints(self):
        """Every endpoint function a pilot tool calls."""
        # pylint: disable-next=protected-access
        operations = site_calls._operations()
        found = {
            section.function
            for tool in read_tools.READ_TOOLS
            for section in tool.sections.values()
        }
        for module in (
            buy_order_tools,
            change_tools,
            fight_tools,
            fitting_tools,
            fleet_request_tools,
            fleet_tools,
            industry_tools,
            industry_work_tools,
            market_tools,
            order_tools,
            trade_setting_tools,
        ):
            found |= {
                value
                for value in vars(module).values()
                if inspect.isfunction(value)
                and inspect.unwrap(value) in operations
            }
        # change_tools calls these through their module.
        found |= {
            change_tools.notifications.put_preferences,
            change_tools.notifications.subscribe_topic,
            change_tools.notifications.unsubscribe_topic,
            change_tools.users.patch_discord_nickname,
            change_tools.users.patch_desktop_settings,
        }
        return found

    def test_no_endpoint_keeps_its_rights_in_its_sign_in_class(self):
        endpoints = self.endpoints()
        self.assertIn(change_tools.post_task_action, endpoints)
        self.assertIn(fitting_tools.post_fitting_change_request, endpoints)
        for function in endpoints:
            operation = site_calls.operation_of(function)
            with self.subTest(endpoint=function.__name__):
                self.assertLessEqual(
                    {type(auth) for auth in operation.auth_callbacks},
                    SIGN_IN_ONLY,
                )


def by_character(rows):
    return sorted(rows, key=lambda row: row["character_id"])


class CorporationToolsTest(ReadCase):
    def setUp(self):
        super().setUp()
        AgentPilotSettings.objects.filter(pk=1).update(refusals_to_revoke=999)
        self.ceo = self.member("ceo")
        self.corp = self.corporation(98000001, ceo=self.ceo)
        self.corporation(98000002, ceo=self.member("other_ceo"))
        self.director = self.member("director")
        self.add_director(self.corp, self.director, 9001)
        self.executor = self.member("executor")
        self.make_executor(self.corporation(98000100, ceo=self.executor))
        self.people = self.member("people")
        self.people.groups.add(
            Group.objects.get_or_create(name="People Team")[0]
        )
        for number, corporation in enumerate(EveCorporation.objects.all()):
            pilot_user = self.member(f"pilot{number}")
            character = self.main_in(
                pilot_user, 7000 + number, corporation.corporation_id
            )
            Departure.objects.create(
                corporation=corporation,
                character_id=character.character_id,
                user=pilot_user,
                first_missing_at=timezone.now() - timedelta(days=3),
                confirmed_at=timezone.now(),
                status=STATUS_CONFIRMED,
                kind="exit",
                reason="other",
                answered_at=timezone.now(),
            )
            EveCorporationApplication.objects.create(
                user=self.guest(f"applicant{number}"),
                corporation_id=corporation.corporation_id,
            )

    def compared(self, user, token, corporation_id):
        """(the tool's rows or None, the site's or None) for each tool."""
        path = f"eveonline/corporations/corporations/{corporation_id}"
        for tool, rows, page in (
            ("list_corporation_members", "members", "members"),
            ("corp_application_tasks", "pending", "applications/open"),
        ):
            arguments = {"corporation_id": corporation_id}
            if tool == "list_corporation_members":
                arguments["full"] = True
            reply = self.call_tool(token, tool, arguments).json()
            told = reply.get("result", {}).get("structuredContent")
            shown = self.site(user, f"{path}/{page}")
            yield tool, told and told[rows], (
                shown.json() if shown.status_code == 200 else None
            )

    def test_a_leader_is_told_what_the_site_shows_them(self):
        histories = 0
        for user in (
            self.ceo,
            self.director,
            self.executor,
            self.superuser(),
        ):
            token = self.token(user)
            for corporation_id in (98000001, 98000002, 98000100):
                for tool, told, shown in self.compared(
                    user, token, corporation_id
                ):
                    with self.subTest(
                        user=user.username, corp=corporation_id, tool=tool
                    ):
                        self.assertEqual(told is None, shown is None)
                        if tool == "list_corporation_members" and shown:
                            # The tool lists them by name, the site doesn't.
                            self.assertEqual(
                                by_character(without_nulls(told)),
                                # The tool leaves the site's buttons out.
                                by_character(
                                    without_nulls(
                                        [
                                            {
                                                k: v
                                                for k, v in row.items()
                                                if k != "can_promote"
                                            }
                                            for row in shown
                                        ]
                                    )
                                ),
                            )
                            histories += sum(
                                row["has_alliance_history"] for row in told
                            )
                        elif shown:
                            self.assertEqual(
                                [row["application_id"] for row in told],
                                [row["application_id"] for row in shown],
                            )
        self.assertTrue(histories)

    def test_nobody_else_is_told_more_than_the_site_shows(self):
        for user in (self.member("plain"), self.people):
            token = self.token(user)
            for corporation_id in (98000001, 98000100):
                for tool, told, _ in self.compared(
                    user, token, corporation_id
                ):
                    with self.subTest(user=user.username, tool=tool):
                        self.assertIsNone(told)


class AnotherPilotTest(ReadCase):
    """No role changes what is another pilot's."""

    def setUp(self):
        super().setUp()
        AgentPilotSettings.objects.filter(pk=1).update(refusals_to_revoke=999)
        AgentAreaSwitch.objects.update(changes=True)
        self.other = self.member("other")
        self.main_in(self.other, 8001, None)
        for code in ("fleets.view", "fleets.view_alliance"):
            PilotFeature.objects.get(code=code).affiliations.add(self.alliance)
        clear_feature_cache()

    def told(self, token, tool, /, **args):
        """Why the tool said no. Forgets the calls before this one: the
        same mistake three times would pause the tool instead."""
        AgentPilotCall.objects.all().delete()
        return self.error(token, tool, **args)

    def roles(self):
        ceo, director = self.member("ceo"), self.member("director")
        corporation = self.corporation(98000001, ceo=ceo)
        self.add_director(corporation, director, 9001)
        commander, chief = self.member("fc"), self.member("chief")
        tribe = Tribe.objects.create(name="Pulse", slug="pulse", chief=chief)
        TribeGroupMembership.objects.create(
            user=commander,
            tribe_group=TribeGroup.objects.create(
                tribe=tribe,
                name="Fleet Commanders",
                code="pulse.fleet-commanders",
            ),
            status=TribeGroupMembership.STATUS_ACTIVE,
        )
        return (
            self.member(),
            commander,
            chief,
            ceo,
            director,
            self.superuser(),
        )

    def test_no_role_acts_on_another_pilots_task(self):
        now = timezone.now()
        task = Task.objects.create(
            kind=Task.KIND_ASSIGNED,
            title="Theirs",
            user=self.other,
            opened_at=now,
            last_activity_at=now,
        )
        before = Task.objects.filter(pk=task.pk).values().get()
        for user in self.roles():
            token = self.token(user)
            for action in set(change_tools.TASK_ACTIONS) - {"comment"}:
                with self.subTest(user=user.username, action=action):
                    said = self.told(
                        token, "act_on_task", task_id=task.pk, action=action
                    )
                    self.assertRegex(said, "Task not found|can't do that")
        self.assertEqual(
            Task.objects.filter(pk=task.pk).values().get(), before
        )

    def test_no_role_answers_for_another_pilots_character(self):
        fleet = self.fleet(self.other)
        calls = [
            ("answer_fleet", {"fleet_id": fleet.pk, "answer": answer})
            for answer in ("bring_ship", "leave_character", "lead_logi")
        ] + [
            ("plan_training", {"action": action})
            for action in change_tools.TRAINING_ACTIONS
        ]
        for number, user in enumerate(self.roles()):
            self.main_in(user, 8100 + number, None)
            token = self.token(user)
            for name, args in calls:
                for who in ("8001", "Pilot 8001"):
                    with self.subTest(user=user.username, tool=name, **args):
                        said = self.told(
                            token, name, character=who, ship="1", **args
                        )
                        self.assertIn("matches no character", said)

    def test_no_role_answers_a_private_fleet(self):
        fleet = self.fleet(self.other, invite_only=True)
        self.assertTrue(EveFleet.objects.filter(pk=fleet.pk).exists())
        for user in self.roles():
            with self.subTest(user=user.username):
                said = self.error(
                    self.token(user),
                    "answer_fleet",
                    fleet_id=fleet.pk,
                    answer="coming",
                )
                self.assertIn(rules.SITE, said)
                self.assertIn(site_calls.NOT_FOUND, said)

    def test_rights_lost_after_the_preview_stop_the_save(self):
        director = self.member("director")
        corporation = self.corporation(98000001)
        self.add_director(corporation, director, 9001)
        now = timezone.now()
        task = Task.objects.create(
            kind=Task.KIND_ASSIGNED,
            title="For the leaders",
            team_kind="corporation",
            team_id=98000001,
            team_role="leaders",
            opened_at=now,
            last_activity_at=now,
        )
        token = self.token(director)
        args = {"task_id": task.pk, "action": "take"}
        preview = self.read(token, "act_on_task", **args)["structuredContent"]
        corporation.directors.clear()
        said = self.error(
            token,
            "act_on_task",
            **args,
            code=preview["code"],
            current=preview["current"],
            reason="The pilot asked for this in our chat.",
            answers="Yes, they said so",
        )
        self.assertIn("Task not found", said)
        task.refresh_from_db()
        self.assertIsNone(task.user_id)
