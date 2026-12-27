"""One-off changes that wait for a person on the site (#3850, step 4): who
decides, what they see, and that it is done once, by the site's own rules."""

from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.utils import timezone

from agent_access import pilot, request_tools, rules
from agent_access.models import AgentChange, AgentGrant
from agent_access.rules import PLAN_SAYS, Action, ChangeTool, Plan
from agent_access.site_calls import SiteRefused
from agent_access.tests.test_change_tools import REASON, ChangeCase
from app.testing import auth_headers
from eveonline.models import EveCorporation
from manage_hub.assistant_requests import (
    SUPERUSERS,
    THE_PILOT,
    corporation_leaders,
    group_chiefs,
    waiting_for,
)
from manage_hub.models import AssistantRequest
from notifications.models import NotificationDelivery
from taskboard.models import TeamKind
from taskboard.rules import collect_assistant_requests
from taskboard.teams import Membership
from tribes.models import TribeGroupChief


class OneOffCase(ChangeCase):
    """A made-up tool: "say" puts words on a board as the person who saves.
    `self.decides` is who approves a "plan" change."""

    def setUp(self):
        super().setUp()
        self.board = {"text": "nothing", "by": None, "saves": 0}
        self.refuses = {}  # username: the site's words
        self.breaks = False
        self.decides = SUPERUSERS
        question = ("Did the pilot agree to the text?",)
        self.tool = ChangeTool(
            "say",
            "tribes",
            "Say something.",
            {},
            ("how", "words"),
            "how",
            {
                "mine": Action(question, approver=THE_PILOT),
                "admin": Action(question, approver=SUPERUSERS),
                "plan": Action(question, approver=PLAN_SAYS),
                "never": Action(question),
            },
            self.plan,
        )
        tools = mock.patch.object(pilot, "CHANGE_TOOLS", (self.tool,))
        tools.start()
        self.addCleanup(tools.stop)
        self.grant = AgentGrant.objects.filter(user=self.pilot).first()

    def plan(self, user, args):
        if user.username in self.refuses:
            raise SiteRefused(self.refuses[user.username])

        def save():
            if self.breaks:
                raise RuntimeError("Discord went away")
            if self.board.get("no"):
                raise SiteRefused(self.board["no"])
            self.board.update(text=args["words"], by=user)
            self.board["saves"] += 1

        return Plan(
            target=args.get("about", "The board"),
            before=self.board["text"],
            after=args["words"],
            save=save,
            now=lambda: self.board["text"],
            text=args["words"],
            approver=self.decides if args["how"] == "plan" else None,
        )

    def run_tool(self, user=None, **args):
        grant = self.grant
        who = SimpleNamespace(user=user or self.pilot, grant=grant)
        with self.captureOnCommitCallbacks(execute=True):
            return rules.run(self.tool, who, args, dict)

    def ask(self, how="mine", words="Hello", user=None, **more):
        """(answer, error) of the preview and the confirm."""
        args = {"how": how, "words": words, **more}
        preview, error = self.run_tool(user, **args)
        if error:
            return {}, error
        return self.run_tool(user, **args, **self.confirmed(preview))

    def filed(self, *args, **more) -> AssistantRequest:
        answer, error = self.ask(*args, **more)
        self.assertIsNone(error)
        return AssistantRequest.objects.get(pk=answer["request"])

    def page(self, request, user):
        return self.client.get(
            f"/api/manage/requests/{request.pk}", **auth_headers(user)
        )

    def answer(self, request, user, what="approve", now=None):
        page = self.page(request, user).json()
        body = {}
        if what == "approve":
            body = {
                "changes": [
                    {
                        "id": row["id"],
                        "now": row["now"] if now is None else now,
                    }
                    for row in page.get("changes", [{"id": 1, "now": ""}])
                ]
            }
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                f"/api/manage/requests/{request.pk}/{what}",
                body,
                content_type="application/json",
                **auth_headers(user),
            )

    def told(self):
        return set(
            NotificationDelivery.objects.filter(
                notification_type__startswith="assistants."
            ).values_list("user__username", flat=True)
        )


class PilotApprovesTestCase(OneOffCase):
    def test_nothing_changes_until_the_pilot_approves_on_the_site(self):
        answer, error = self.ask()
        self.assertIsNone(error)
        self.assertFalse(answer["saved"])
        request = AssistantRequest.objects.get(pk=answer["request"])
        self.assertTrue(
            answer["url"].endswith(f"/admin/approve/{request.pk}/")
        )
        self.assertEqual("nothing", self.board["text"])

        page = self.page(request, self.pilot).json()
        self.assertTrue(page["can_answer"])
        self.assertEqual("area_tribes", page["screen"])
        [row] = page["changes"]
        self.assertEqual(
            ("The board", "nothing", "Hello", "text"),
            (row["title"], row["now"], row["new"], row["unit"]),
        )
        self.assertEqual(REASON, row["why"]["reason"])

        done = self.answer(request, self.pilot)
        self.assertEqual(200, done.status_code)
        self.assertEqual("approved", done.json()["state"])
        self.assertEqual(
            ("Hello", self.pilot, 1),
            (self.board["text"], self.board["by"], self.board["saves"]),
        )

    def test_nobody_else_sees_or_answers_it(self):
        request = self.filed()
        for user in (self.member("other"), self.superuser()):
            self.assertEqual(404, self.page(request, user).status_code)
            self.assertEqual(404, self.answer(request, user).status_code)
            self.assertEqual([], waiting_for(user))
        self.assertEqual([request], waiting_for(self.pilot))
        self.assertEqual("nothing", self.board["text"])

    def test_the_pilot_gets_no_message_or_task_about_their_own(self):
        self.answer(self.filed(), self.pilot)
        self.filed(words="Again")
        self.assertEqual(set(), self.told())
        self.assertEqual([], collect_assistant_requests())

    def test_it_is_done_once(self):
        request = self.filed()
        self.assertEqual(200, self.answer(request, self.pilot).status_code)
        self.assertEqual(409, self.answer(request, self.pilot).status_code)
        self.assertEqual(1, self.board["saves"])

    def test_turned_down_or_withdrawn_does_nothing(self):
        for what in ("turn-down", "withdraw"):
            request = self.filed()
            self.assertEqual(
                200, self.answer(request, self.pilot, what).status_code
            )
            self.assertEqual(409, self.answer(request, self.pilot).status_code)
        self.assertEqual(0, self.board["saves"])

    def test_an_expired_request_does_nothing(self):
        request = self.filed()
        AssistantRequest.objects.update(expires_at=timezone.now())
        self.assertEqual(409, self.answer(request, self.pilot).status_code)
        self.assertEqual(0, self.board["saves"])

    def test_a_code_files_one_request(self):
        args = {"how": "mine", "words": "Hello"}
        preview, _ = self.run_tool(**args)
        confirm = {**args, **self.confirmed(preview)}
        self.assertIsNone(self.run_tool(**confirm)[1])
        self.assertIn("used already", self.run_tool(**confirm)[1])
        self.assertEqual(1, AssistantRequest.objects.count())


class MovedTestCase(OneOffCase):
    def test_a_value_that_moved_stops_the_approval(self):
        request = self.filed()
        self.board["text"] = "Someone else's words"
        refused = self.answer(request, self.pilot, now="nothing")
        self.assertEqual(409, refused.status_code)
        self.assertIn("changed while", refused.json()["detail"])
        self.assertEqual(0, self.board["saves"])
        # The page shows the new value; seen, it can be approved.
        self.assertEqual(200, self.answer(request, self.pilot).status_code)

    def test_what_the_site_refuses_now_cannot_be_ticked(self):
        request = self.filed()
        self.refuses["pilot"] = "This event is over"
        [row] = self.page(request, self.pilot).json()["changes"]
        self.assertFalse(row["exists"])
        refused = self.answer(request, self.pilot)
        self.assertEqual(409, refused.status_code)
        self.assertIn("This event is over", refused.json()["detail"])

    def test_a_refused_save_waits_again(self):
        request = self.filed()
        self.board["no"] = "The site says no"
        refused = self.answer(request, self.pilot)
        self.assertEqual(409, refused.status_code)
        self.assertIn("The site says no", refused.json()["detail"])
        self.board["no"] = ""
        page = self.page(request, self.pilot).json()
        self.assertEqual(
            ("waiting", "asked", None),
            (
                page["state"],
                page["changes"][0]["outcome"],
                page["decided_by"],
            ),
        )
        self.assertEqual(200, self.answer(request, self.pilot).status_code)

    def test_a_broken_save_is_never_tried_twice(self):
        request = self.filed()
        self.breaks = True
        with self.assertLogs("manage_hub.assistant_requests", "ERROR"):
            broken = self.answer(request, self.pilot)
        self.assertEqual(409, broken.status_code)
        self.assertIn("done in part", broken.json()["detail"])
        self.breaks = False
        self.assertEqual(409, self.answer(request, self.pilot).status_code)
        self.assertEqual(0, self.board["saves"])
        self.assertEqual(
            AgentChange.Status.FAILED, AgentChange.objects.get().status
        )

    def test_a_tool_that_is_gone_or_right_away_now_cannot_be_approved(self):
        request = self.filed()
        with mock.patch.object(pilot, "CHANGE_TOOLS", ()):
            self.assertEqual(409, self.answer(request, self.pilot).status_code)
        # Its superusers no longer decide on it.
        root = self.superuser()
        request = self.filed("admin", about="Another board")
        self.tool.actions["admin"] = Action((), rules.RIGHT_AWAY)
        self.assertEqual(409, self.answer(request, root).status_code)
        self.assertEqual(0, self.board["saves"])


class WhoDecidesTestCase(OneOffCase):
    def test_superusers_decide_and_save_as_themselves(self):
        boss = self.superuser("boss")
        request = self.filed("admin")
        self.assertEqual({"boss"}, self.told())
        page = self.page(request, self.pilot).json()
        self.assertFalse(page["can_answer"])
        self.assertTrue(page["can_withdraw"])
        # What the pilot's own preview said isn't hidden from them.
        self.assertEqual("nothing", page["changes"][0]["now"])
        self.assertEqual(404, self.answer(request, self.pilot).status_code)
        self.assertEqual(200, self.answer(request, boss).status_code)
        self.assertEqual(boss, self.board["by"])
        self.assertEqual({"boss", "pilot"}, self.told())

    def test_a_groups_chiefs_decide_and_get_the_task(self):
        boss, chief = self.superuser("boss"), self.member("chief")
        group = self.freighters(chief=chief)
        self.decides = group_chiefs(group.pk)
        request = self.filed("plan")
        self.assertEqual(404, self.page(request, boss).status_code)
        [task] = collect_assistant_requests()
        self.assertEqual("Approve 1 Tribes change", task.title)
        self.assertEqual(
            (TeamKind.TRIBE_GROUP, group.pk), (task.team_kind, task.team_id)
        )
        self.assertTrue(
            Membership(chief).can_act(
                task.team_kind, task.team_id, task.team_role
            )
        )
        self.assertEqual(200, self.answer(request, chief).status_code)
        self.assertEqual(chief, self.board["by"])

    def test_a_group_without_chiefs_falls_to_superusers(self):
        boss, chief = self.superuser("boss"), self.member("chief")
        group = self.freighters(chief=chief)
        self.decides = group_chiefs(group.pk)
        request = self.filed("plan")
        TribeGroupChief.objects.all().delete()
        self.assertEqual(404, self.page(request, chief).status_code)
        self.assertEqual(200, self.answer(request, boss).status_code)

    def test_a_corporations_ceo_and_directors_decide(self):
        people = [self.member(name) for name in ("ceo", "director")]
        ceo, director = (
            self.character(user, 9100 + i, 98_000_001)
            for i, user in enumerate(people)
        )
        corporation = EveCorporation.objects.create(
            corporation_id=98_000_001, name="Our Corp", ceo=ceo
        )
        corporation.directors.add(director)
        self.superuser("boss")
        self.decides = corporation_leaders(98_000_001)
        request = self.filed("plan")
        self.assertEqual({"ceo", "director"}, self.told())
        [task] = collect_assistant_requests()
        self.assertEqual(
            (TeamKind.CORPORATION, 98_000_001),
            (task.team_kind, task.team_id),
        )
        self.assertEqual(200, self.answer(request, people[1]).status_code)
        self.assertEqual(people[1], self.board["by"])

    def test_what_no_approver_could_do_is_not_filed(self):
        self.superuser("boss")
        self.refuses["boss"] = "Nobody may"
        _, error = self.ask("admin")
        self.assertIn("Nobody may", error)
        self.assertEqual(0, AssistantRequest.objects.count())
        self.assertEqual(0, self.board["saves"])

    def test_with_nobody_to_decide_it_is_not_filed(self):
        User.objects.filter(is_superuser=True).delete()
        self.assertIn("Nobody who decides", self.ask("admin")[1])

    def test_an_action_without_an_approver_stays_on_the_site(self):
        self.assertIn("on the site", self.ask("never")[1])
        self.assertEqual(0, AssistantRequest.objects.count())


class LimitsTestCase(OneOffCase):
    def test_one_request_for_each_item(self):
        self.superuser("boss")
        self.filed("admin")
        self.assertIn("already waits", self.ask("admin", "Bye")[1])
        other = self.member("other")
        self.assertIn("already waits", self.ask("admin", "Bye", other)[1])
        # Two pilots' own things may have the same name.
        self.filed("mine")
        self.filed("mine", user=other)
        self.assertIn("already waits", self.ask("mine", "Bye")[1])

    def test_three_requests_wait_for_each_area(self):
        for number in range(3):
            self.filed(about=f"Board {number}")
        self.assertIn("The most is 3", self.ask(about="Board 4")[1])

    def test_the_rules_say_who_approves(self):
        described = rules.described([self.tool], self.pilot)["tools"]["say"]
        self.assertEqual(
            ["the pilot, on the site", "superusers"],
            [described[verb]["approved_by"] for verb in ("mine", "admin")],
        )

    def test_the_pilots_list_has_the_request(self):
        request = self.filed()
        data = request_tools.list_requests(
            SimpleNamespace(user=self.pilot), {}
        )
        [row] = data["requests"]
        self.assertEqual(
            (request.pk, "Tribes", "waiting"),
            (row["id"], row["area"], row["state"]),
        )
        self.assertEqual("nothing", row["changes"][0]["from"])
        self.assertEqual("Hello", row["changes"][0]["to"])

    def test_an_assistant_can_take_it_back_but_not_approve_it(self):
        request = self.filed()
        _, result = self.result("withdraw_request", request_id=request.pk)
        self.assertFalse(result["isError"], result)
        request.refresh_from_db()
        self.assertEqual("withdrawn", request.state)
        self.assertEqual(0, self.board["saves"])
