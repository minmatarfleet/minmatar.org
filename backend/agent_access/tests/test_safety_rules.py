"""The two rules for when it goes wrong (#3850): three requests turned down
make a pilot's assistant ask for everything, and three undone changes make
an action need approval."""

from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.utils import timezone

from agent_access import one_offs, pilot, rules
from agent_access.models import AgentArea, AgentChange
from agent_access.tests.test_change_tools import ChangeCase
from agent_access.tests.test_market_tools import (
    TOOL as TRACKING,
    TrackingCase,
)
from agent_access.tests.test_one_offs import OneOffCase
from agent_access.tests.test_setting_tools import SettingCase
from app.testing import auth_headers
from audit.models import AuditEntry
from fittings.models import EveFitting, FittingTag
from manage_hub.assistant_actions import needs_approval
from manage_hub.assistant_requests import THE_PILOT
from manage_hub.assistant_safety import asks_until, stop_if_undone
from manage_hub.models import AssistantActionMode, AssistantRequest
from manage_hub.screens import SCREENS
from market.models import EveMarketContractExpectation
from notifications.models import NotificationDelivery
from taskboard.models import TaskComment

State = AssistantRequest.State
TRACKS = "one_off.change_market_tracking.contracts"


def turned_down(asked_by, *days_ago, by=None, state=State.TURNED_DOWN):
    chief = by or User.objects.get_or_create(username="chief")[0]
    for days in days_ago:
        AssistantRequest.objects.create(
            asked_by=asked_by,
            assistant="Claude",
            screen="freight_routes",
            state=state,
            decided_by=chief,
            decided_at=timezone.now() - timedelta(days=days),
        )


class TrustTestCase(OneOffCase):
    def setUp(self):
        super().setUp()
        question = self.tool.actions["mine"].questions
        self.tool.actions["now"] = rules.Action(question, rules.RIGHT_AWAY)

    def assertTrusted(self):
        self.assertIsNone(asks_until(self.pilot))
        answer, error = self.ask("now", f"Hello {self.board['saves']}")
        self.assertIsNone(error)
        self.assertTrue(answer["saved"])

    def test_two_turned_down_change_nothing(self):
        turned_down(self.pilot, 1, 2)
        self.assertTrusted()

    def test_only_a_chiefs_no_to_this_pilot_counts(self):
        turned_down(self.pilot, 1, 2)
        turned_down(self.pilot, 1, by=self.pilot)
        turned_down(self.pilot, 1, 1, state=State.WITHDRAWN)
        turned_down(self.pilot, 1, 1, state=State.EXPIRED)
        turned_down(self.pilot, 1, 1, state=State.APPROVED)
        turned_down(self.superuser("other"), 1, 1, 1)
        self.assertTrusted()

    def test_three_over_more_than_30_days_change_nothing(self):
        turned_down(self.pilot, 1, 2, 32)
        self.assertTrusted()

    def test_it_lasts_30_days_from_the_third(self):
        turned_down(self.pilot, 29, 40, 50)
        until = asks_until(self.pilot)
        self.assertAlmostEqual(
            until,
            timezone.now() + timedelta(days=1),
            delta=timedelta(minutes=1),
        )
        AssistantRequest.objects.update(
            decided_at=timezone.now() - timedelta(days=31)
        )
        self.assertTrusted()

    def test_one_more_no_starts_the_30_days_again(self):
        turned_down(self.pilot, 0, 20, 22, 24)
        self.assertGreater(
            asks_until(self.pilot), timezone.now() + timedelta(days=29)
        )

    def test_a_right_away_change_waits_for_the_pilot_on_the_site(self):
        turned_down(self.pilot, 1, 2, 3)
        args = {"how": "now", "words": "Hello"}
        preview, _ = self.run_tool(**args)
        self.assertEqual("needs_approval", preview["mode"])
        self.assertIn("3 of this pilot's requests", preview["why_it_waits"])
        answer, error = self.run_tool(**args, **self.confirmed(preview))
        self.assertIsNone(error)
        self.assertFalse(answer["saved"])
        self.assertEqual(0, self.board["saves"])

        request = AssistantRequest.objects.get(pk=answer["request"])
        self.assertEqual(THE_PILOT, request.approver_group)
        root = self.superuser()
        self.assertEqual(404, self.answer(request, root).status_code)
        self.assertEqual(200, self.answer(request, self.pilot).status_code)
        self.assertEqual(self.pilot, self.board["by"])

    def test_a_preview_from_before_still_has_to_ask(self):
        args = {"how": "now", "words": "Hello"}
        preview, _ = self.run_tool(**args)
        turned_down(self.pilot, 1, 2, 3)
        answer, _ = self.run_tool(**args, **self.confirmed(preview))
        self.assertFalse(answer["saved"])
        self.assertEqual(0, self.board["saves"])

    def test_what_waits_can_be_approved_after_the_30_days(self):
        turned_down(self.pilot, 1, 2, 3)
        request = self.filed("now")
        AssistantRequest.objects.exclude(pk=request.pk).delete()
        self.assertEqual(200, self.answer(request, self.pilot).status_code)
        self.assertEqual("Hello", self.board["text"])

    def test_the_pilot_reads_all_the_assistant_sent(self):
        turned_down(self.pilot, 1, 2, 3)
        self.ask("now", "Hello", details="Ping the whole team")
        row = AssistantRequest.objects.latest("id").changes.get()
        self.assertEqual("Hello\nDetails: Ping the whole team", row.new)
        # Another about the same thing isn't a repeat; the same one is.
        _, error = self.ask("now", "Hello", details="Ping the leads")
        self.assertIsNone(error)
        _, error = self.ask("now", "Hello", details="Ping the leads")
        self.assertIn("Refused: requests waiting.", error)

    def test_who_decides_on_the_rest_stays_the_same(self):
        turned_down(self.pilot, 1, 2, 3)
        self.superuser()
        self.assertEqual("", self.filed("admin").approver_group)
        _, error = self.ask("never")
        self.assertIn("Refused: needs approval.", error)

    def test_the_third_no_on_the_site_starts_it(self):
        root = self.superuser()
        for words in ("One", "Two", "Three"):
            self.assertIsNone(asks_until(self.pilot))
            request = self.filed("admin", words)
            self.answer(request, root, "turn-down")
        self.assertIsNotNone(asks_until(self.pilot))

    def test_the_rules_say_so(self):
        now = rules.described([self.tool], self.pilot)
        self.assertNotIn("now", now)
        self.assertEqual("right_away", now["tools"]["say"]["now"]["mode"])
        turned_down(self.pilot, 1, 2, 3)
        then = rules.described([self.tool], self.pilot)
        self.assertIn("needs approval until", then["now"])
        self.assertEqual(
            ("needs_approval", "the pilot, on the site"),
            (
                then["tools"]["say"]["now"]["mode"],
                then["tools"]["say"]["now"]["approved_by"],
            ),
        )


class OwnThingsTestCase(ChangeCase):
    """Real right-away tools, approved by the pilot on the site."""

    def file(self, tool, **args):
        preview = self.preview(tool, **args)
        data, result = self.result(tool, **args, **self.confirmed(preview))
        self.assertFalse(result["isError"], result)
        return data["request"]

    def approve(self, request):
        page = f"/api/manage/requests/{request}"
        [change] = self.client.get(page, **auth_headers(self.pilot)).json()[
            "changes"
        ]
        return self.client.post(
            f"{page}/approve",
            {"changes": [{"id": change["id"], "now": change["now"]}]},
            content_type="application/json",
            **auth_headers(self.pilot),
        )

    def test_a_comment_is_read_whole_and_a_date_may_move(self):
        turned_down(self.pilot, 1, 2, 3)
        task = self.task()
        about = {"task_id": task.pk}
        comment = self.file(
            "act_on_task", action="comment", text="Moving on Friday", **about
        )
        row = AssistantRequest.objects.get(pk=comment).changes.get()
        self.assertIn("Moving on Friday", row.new)
        later = self.file("act_on_task", action="later", **about)

        tomorrow = timezone.now() + timedelta(days=1)
        with mock.patch("django.utils.timezone.now", return_value=tomorrow):
            for request in (later, comment):
                response = self.approve(request)
                self.assertEqual(200, response.status_code, response.content)
        self.assertEqual("Moving on Friday", TaskComment.objects.get().body)


class SettingTrustTestCase(SettingCase):
    """An action with a switch goes to its own approver."""

    def setUp(self):
        super().setUp()
        AssistantActionMode.objects.create(
            action="freight.route", needs_approval=False
        )

    def test_it_is_sent_though_the_switch_says_right_away(self):
        turned_down(self.pilot, 1, 2, 3)
        draft = self.draft(**self.rate(330))
        self.assertEqual([], self.send(draft["code"])["saved_right_away"])
        self.assertEqual(300, self.route_rate())
        request = AssistantRequest.objects.get(state=State.WAITING)
        self.assertEqual("supply.freighters", request.approver_group)

    def test_one_drafted_before_the_third_no_waits_too(self):
        AssistantActionMode.objects.update(needs_approval=True)
        draft = self.draft(**self.rate(330))
        AssistantActionMode.objects.update(needs_approval=False)
        turned_down(self.pilot, 1, 2, 3)
        self.send(draft["code"])
        self.assertEqual(300, self.route_rate())

    def test_otherwise_it_is_saved_and_counted_as_the_assistants(self):
        self.change("change_freight", **self.rate(330))
        self.assertEqual(330, self.route_rate())
        self.assertEqual(
            "freight.route", AuditEntry.objects.latest("id").assistant_action
        )


class TagsTestCase(TrackingCase):
    def test_a_change_that_cannot_wait_is_refused(self):
        key = self.token(self.superuser())
        tag = FittingTag.values[0]
        args = {"fitting_ids": str(self.rifter.pk), "add": tag}
        root = User.objects.get(username="admin")
        turned_down(root, 1, 2, 3)
        result = self.call_tool(key, "set_fitting_tags", args).json()["result"]
        text = result["content"][0]["text"]
        self.assertTrue(result["isError"])
        self.assertTrue(text.startswith("Refused: trust is earned.\n"), text)
        self.assertIn("3 of this pilot's requests", text)
        self.assertIn("\nNext: tell the pilot to do this one", text)
        fit = EveFitting.objects.get(pk=self.rifter.pk)
        self.assertEqual([], fit.tag_slugs())

        AssistantRequest.objects.all().delete()
        result = self.call_tool(key, "set_fitting_tags", args).json()["result"]
        self.assertFalse(result["isError"], result)
        fit = EveFitting.objects.get(pk=self.rifter.pk)
        self.assertEqual([tag], fit.tag_slugs())


class AutomaticStopTestCase(TrackingCase):
    def setUp(self):
        super().setUp()
        self.root = self.superuser()
        self.fits = [self.fit(f"Fit {number}") for number in range(5)]

    def track(self, *fits):
        self.change(TRACKING, **self.args(track=fits))
        return list(
            AuditEntry.objects.filter(assistant_action=TRACKS).order_by("-id")[
                : len(fits)
            ]
        )

    def undo(self, *entries):
        for entry in entries:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    f"/api/manage/changes/{entry.pk}/undo",
                    **auth_headers(self.root),
                )
            self.assertEqual(200, response.status_code, response.content)

    def switch(self, needs, action=TRACKS):
        return self.client.patch(
            f"/api/manage/assistants/{action}",
            {"needs_approval": needs},
            content_type="application/json",
            **auth_headers(self.root),
        )

    def row(self):
        rows = self.client.get(
            "/api/manage/assistants", **auth_headers(self.root)
        ).json()
        return next((row for row in rows if row["key"] == TRACKS), None)

    def test_the_third_undo_makes_it_need_approval_and_tells_superusers(self):
        entries = self.track(*self.fits[:3])
        self.assertEqual("Claude", entries[0].assistant)
        self.undo(*entries[:2])
        self.assertFalse(AssistantActionMode.objects.exists())
        self.assertIsNone(self.row())

        self.undo(entries[2])
        self.assertEqual(
            {
                "key": TRACKS,
                "label": "Change market tracking: contracts",
                "area": "market",
                "needs_approval": True,
                "approver": "",
                "by_pilot": True,
            },
            self.row(),
        )
        told = NotificationDelivery.objects.filter(
            notification_type="assistants.action_stopped"
        )
        self.assertEqual(
            {self.root.pk}, set(told.values_list("user_id", flat=True))
        )

        preview = self.preview(TRACKING, **self.args(track=[self.fits[3]]))
        self.assertEqual("needs_approval", preview["mode"])
        self.assertIn("undone in a day", preview["why_it_waits"])
        data, result = self.result(
            TRACKING,
            **self.args(track=[self.fits[3]]),
            **self.confirmed(preview),
        )
        self.assertFalse(result["isError"], result)
        self.assertFalse(data["saved"])
        self.assertEqual(set(), self.tracked(EveMarketContractExpectation))

        # The pilot's own button saves it, and it counts as theirs.
        page = f"/api/manage/requests/{data['request']}"
        [change] = self.client.get(page, **auth_headers(self.pilot)).json()[
            "changes"
        ]
        response = self.client.post(
            f"{page}/approve",
            {"changes": [{"id": change["id"], "now": change["now"]}]},
            content_type="application/json",
            **auth_headers(self.pilot),
        )
        self.assertEqual(200, response.status_code, response.content)
        self.assertEqual(
            {self.fits[3].pk}, self.tracked(EveMarketContractExpectation)
        )
        saved = AuditEntry.objects.latest("id")
        self.assertEqual("Claude", saved.assistant)
        self.assertEqual("", saved.assistant_action)

        # The same tool's other list goes on.
        self.change(TRACKING, **self.args("market", track=[self.probe]))

    def test_the_change_log_says_what_stopped_it(self):
        self.undo(*self.track(*self.fits[:3]))
        rows = self.client.get(
            "/api/manage/changes", **auth_headers(self.root)
        ).json()["changes"]
        self.assertEqual("Automatic stop", rows[0]["user_name"])
        self.assertEqual(
            "Assistants, change market tracking: contracts", rows[0]["title"]
        )

    def test_a_superuser_turns_it_back_and_the_count_starts_again(self):
        entries = self.track(*self.fits)
        self.undo(*entries[:3])
        self.assertEqual(200, self.switch(False).status_code)
        self.assertFalse(self.row()["needs_approval"])
        self.undo(*entries[3:])
        self.assertFalse(self.row()["needs_approval"])
        self.undo(*self.track(self.fits[0]))
        self.assertTrue(self.row()["needs_approval"])

    def test_undone_over_more_than_a_day_changes_nothing(self):
        entries = self.track(*self.fits[:3])
        self.undo(*entries[:2])
        AuditEntry.objects.filter(undoes__isnull=False).update(
            created_at=timezone.now() - timedelta(hours=25)
        )
        self.undo(entries[2])
        self.assertFalse(AssistantActionMode.objects.exists())

    def test_changes_made_on_the_site_or_approved_do_not_count(self):
        entries = self.track(*self.fits[:3])
        AuditEntry.objects.update(assistant_action="")
        self.undo(*entries)
        self.assertFalse(AssistantActionMode.objects.exists())

    def test_it_is_stopped_once(self):
        self.undo(*self.track(*self.fits[:3]))
        AuditEntry.objects.filter(undoes__isnull=False).update(
            created_at=timezone.now()
        )
        self.assertFalse(stop_if_undone(TRACKS))
        self.assertEqual(
            1, AuditEntry.objects.filter(screen="assistants").count()
        )

    def test_an_action_with_a_switch_has_it_turned(self):
        AssistantActionMode.objects.create(
            action="freight.route", needs_approval=False
        )
        for number in range(3):
            done = AuditEntry.objects.create(
                user=self.pilot,
                category="other",
                summary=f"Change {number}",
                assistant_action="freight.route",
            )
            AuditEntry.objects.create(
                user=self.root, category="other", summary="Undid", undoes=done
            )
        self.assertTrue(stop_if_undone("freight.route"))
        self.assertTrue(needs_approval("freight.route"))

    def test_an_unknown_action_has_no_switch(self):
        self.assertEqual(404, self.switch(False).status_code)
        self.assertEqual(404, self.switch(True, "one_off.no.such").status_code)


class EveryActionTestCase(TrackingCase):
    def test_every_area_has_its_place_on_the_assistants_screen(self):
        self.assertEqual(set(AgentArea), set(one_offs.ADMIN_AREAS))
        self.assertLessEqual(
            set(one_offs.ADMIN_AREAS.values()),
            {screen.group for screen in SCREENS},
        )

    def test_no_two_actions_share_a_key(self):
        keys = [
            one_offs.key_of(tool, verb)
            for tool in pilot.CHANGE_TOOLS
            for verb in tool.actions
        ]
        self.assertEqual(len(keys), len(set(keys)))

    def test_every_right_away_action_waits_when_the_pilot_must_ask(self):
        turned_down(self.pilot, 1, 2, 3)
        for tool in pilot.CHANGE_TOOLS:
            for verb in tool.actions:
                with self.subTest(tool=tool.name, verb=verb):
                    self.assertTrue(
                        rules.waits_for_approval(tool, verb, self.pilot)
                    )
        self.assertFalse(AgentChange.objects.exists())
