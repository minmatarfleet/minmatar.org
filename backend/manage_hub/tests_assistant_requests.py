"""Changes asked for through an assistant: who approves, and what is saved."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import DataError, connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from agent_access.site_calls import SiteRefused, call
from app.testing import auth_headers
from audit.models import AuditEntry
from buyback.models import EveBuybackSettings
from eveonline.models import EveLocation
from freight.models import EveFreightRoute
from groups.features.registry import FEATURE_DEFINITIONS
from groups.helpers.feature_access import clear_feature_cache
from groups.models import PilotFeature
from industry.models import IndustryLoyaltyPoint
from manage_hub import assistants_router, router
from manage_hub.assistant_actions import (
    ACTIONS,
    ActionRefused,
    body_of,
    needs_approval,
)
from manage_hub.assistant_requests import (
    SCREEN_NAMES,
    Ask,
    change_settings,
    expire_overdue,
)
from manage_hub.models import AssistantActionMode, AssistantRequest
from manage_hub.screens import SCREENS
from manage_hub.summary import QueueSummary
from manage_hub.tests import ManageApiTestCase
from notifications.models import NotificationDelivery
from taskboard.models import TaskRuleSetting, TeamKind
from taskboard.rules import collect_assistant_requests
from taskboard.teams import Membership
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
)

WAITS = "assistants.request_waits"
ANSWERED = "assistants.request_answered"


class AssistantRequestTestCase(ManageApiTestCase):
    def setUp(self):
        super().setUp()
        tribe = Tribe.objects.create(name="Supply")
        self.freighters = TribeGroup.objects.create(
            tribe=tribe, name="Freighters", code="supply.freighters"
        )
        TribeGroup.objects.create(
            tribe=tribe, name="Mining", code="supply.mining"
        )
        # A chief who may do everything the freight page does.
        self.chief = User.objects.create_superuser("chief", "c@x", "pw")
        self.seat = TribeGroupChief.objects.create(
            tribe_group=self.freighters, user=self.chief
        )
        self.pilot = User.objects.create_user("pilot")
        names = ("Jita", "Rens", "Hek")
        places = [
            EveLocation.objects.create(
                location_id=number,
                location_name=f"{name} IV",
                short_name=name,
                solar_system_id=number,
                solar_system_name=name,
                freight_active=True,
            )
            for number, name in enumerate(names, 1)
        ]
        self.rens, self.hek = (
            EveFreightRoute.objects.create(
                origin_location=places[0],
                destination_location=place,
                isk_per_m3=300,
            )
            for place in places[1:]
        )

    def ask(self, *asks, user=None):
        with self.captureOnCommitCallbacks(execute=True):
            return change_settings(
                user or self.pilot,
                "Claude",
                list(asks)
                or [
                    Ask("freight.route", self.rens.pk, {"isk_per_m3": 350}),
                    Ask("freight.route", self.hek.pk, {"isk_per_m3": 350}),
                ],
            )

    def request(self, *asks):
        return self.ask(*asks).requests[0]

    def post(self, path, body=None, user=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                f"/api/manage/requests/{path}",
                body or {},
                content_type="application/json",
                **auth_headers(user or self.chief),
            )

    def approve(self, request, user=None, leave_out=(), shown=None):
        body = shown or self.get(f"/requests/{request.pk}", self.chief).json()
        return self.post(
            f"{request.pk}/approve",
            {
                "changes": [
                    {"id": row["id"], "now": row["now"]}
                    for row in body["changes"]
                    if row["title"] not in leave_out
                ]
            },
            user,
        )

    def rates(self):
        return list(
            EveFreightRoute.objects.order_by("pk").values_list(
                "isk_per_m3", flat=True
            )
        )

    def told(self, key):
        return sorted(
            set(
                NotificationDelivery.objects.filter(
                    notification_type=key
                ).values_list("user__username", flat=True)
            )
        )

    # --- Asking

    def test_nothing_changes_until_it_is_approved(self):
        request = self.request()
        self.assertEqual([300, 300], self.rates())
        self.assertEqual(["chief"], self.told(WAITS))
        body = self.get(f"/requests/{request.pk}", self.chief).json()
        self.assertEqual("waiting", body["state"])
        self.assertTrue(body["can_answer"])
        self.assertEqual(
            [("Jita → Rens", 300, 350), ("Jita → Hek", 300, 350)],
            [(r["title"], r["now"], r["new"]) for r in body["changes"]],
        )
        response = self.approve(request)
        self.assertEqual(200, response.status_code, response.content)
        self.assertEqual("approved", response.json()["state"])
        self.assertEqual([350, 350], self.rates())
        self.assertEqual(["pilot"], self.told(ANSWERED))

    def test_two_areas_are_two_requests_with_their_own_approvers(self):
        EveBuybackSettings.load()
        asked = self.ask(
            Ask("freight.route", self.rens.pk, {"isk_per_m3": 350}),
            Ask("buyback.rates", 1, {"surplus_jita_buy": 0.5}),
        )
        self.assertEqual(
            {"freight_routes", "buyback"},
            {request.screen for request in asked.requests},
        )
        # Mining has no chief: superusers decide.
        TribeGroupChief.objects.create(
            tribe_group=TribeGroup.objects.get(code="supply.mining"),
            user=User.objects.create_user("miner"),
        )
        rows = self.get("/requests", self.chief).json()
        self.assertEqual(["freight_routes"], [row["screen"] for row in rows])

    def test_a_change_is_called_what_its_screen_calls_it(self):
        EveBuybackSettings.load()
        [request] = self.ask(
            Ask("buyback.rates", 1, {"surplus_jita_buy": 0.5})
        ).requests
        self.assertEqual(
            "Surplus, share of Jita buy", request.changes.get().title
        )
        [request] = self.ask(
            Ask("freight.route", self.rens.pk, {"min_fee_millions": 9})
        ).requests
        self.assertEqual(
            "Jita → Rens, minimum fee", request.changes.get().title
        )

    def test_doctrine_requests_are_one_row_that_leads_to_their_page(self):
        doctrines = QueueSummary(
            "doctrine_changes", "doctrines", 2, timezone.now(), "Rifters"
        )
        with patch(
            "manage_hub.assistants_router.doctrine_changes",
            return_value=doctrines,
        ):
            [row] = self.get("/requests", self.root).json()
        self.assertEqual(
            (None, "doctrines", 2, "", None),
            tuple(
                row[key]
                for key in ("id", "screen", "count", "title", "asked_by")
            ),
        )

    def test_with_no_chief_it_goes_to_superusers(self):
        self.seat.delete()
        request = self.request()
        self.assertEqual(["chief", "root"], self.told(WAITS))
        self.assertEqual(200, self.approve(request, self.root).status_code)

    def test_a_right_away_action_is_saved_as_the_pilot(self):
        AssistantActionMode.objects.create(
            action="freight.route", needs_approval=False
        )
        asked = self.ask(user=self.chief)
        self.assertEqual((2, 0), (len(asked.saved), len(asked.requests)))
        [row, _] = self.get("/changes", self.root).json()["changes"]
        self.assertEqual(
            ("chief", "Claude", ""),
            (row["user_name"], row["assistant"], row["approved_by"]),
        )

    def test_right_away_does_no_more_than_the_site_lets_the_pilot(self):
        AssistantActionMode.objects.create(
            action="freight.route", needs_approval=False
        )
        with self.assertRaises(ActionRefused):
            self.ask()
        self.assertEqual([300, 300], self.rates())

    def test_a_value_the_site_would_refuse_is_refused_at_once(self):
        for values in (
            {"isk_per_m3": -1},
            {"updated_by": 1},
            {"isk_per_m3": 300},
            {"isk_per_m3": "300"},
            {"isk_per_m3": None},
        ):
            with self.subTest(values), self.assertRaises(ActionRefused):
                self.ask(Ask("freight.route", self.rens.pk, values))
        with self.assertRaises(ActionRefused):
            self.ask(Ask("freight.route", 999, {"isk_per_m3": 1}))
        with self.assertRaises(ActionRefused):
            self.ask(Ask("made.up", 1, {"a": 1}))
        self.assertFalse(AssistantRequest.objects.exists())

    def test_what_could_never_be_approved_is_refused_when_asked(self):
        currency = IndustryLoyaltyPoint.objects.first()
        currency.volume_discounts.all().delete()
        currency.default_isk_per_lp, currency.sell_isk_per_lp = 800, 900
        currency.save()
        rule = TaskRuleSetting.objects.create(rule="approve_reddit_posts")
        entries = AuditEntry.objects.count()
        for ask, reason in (
            (
                Ask("lp.prices", currency.pk, {"sell_isk_per_lp": 700}),
                "less than we pay",
            ),
            (Ask("tasks.rule", rule.pk, {"stop_after_days": 400}), "365"),
        ):
            with self.subTest(ask.action):
                with self.assertRaisesRegex(ActionRefused, reason):
                    self.ask(ask)
        # Trying one out leaves nothing behind.
        self.ask(Ask("lp.prices", currency.pk, {"sell_isk_per_lp": 950}))
        currency.refresh_from_db()
        self.assertEqual(900, currency.sell_isk_per_lp)
        self.assertEqual(entries, AuditEntry.objects.count())

    def test_a_number_sent_as_text_is_kept_as_a_number(self):
        request = self.request(
            Ask("freight.route", self.rens.pk, {"isk_per_m3": "350"})
        )
        self.assertEqual(350, request.changes.get().new)
        self.assertEqual(200, self.approve(request).status_code)
        self.assertEqual([350, 300], self.rates())

    def test_a_pilot_who_cannot_open_the_screen_sees_only_what_they_asked(
        self,
    ):
        request = self.request()
        row = self.get(f"/requests/{request.pk}", self.pilot).json()[
            "changes"
        ][0]
        self.assertEqual(
            (True, None, None, 350),
            (row["hidden"], row["now"], row["asked_from"], row["new"]),
        )
        row = self.get(f"/requests/{request.pk}", self.chief).json()[
            "changes"
        ][0]
        self.assertEqual((False, 300), (row["hidden"], row["now"]))

    # --- Approving

    def test_each_groups_chief_can_approve_without_being_a_superuser(self):
        self.seat.delete()
        currency = IndustryLoyaltyPoint.objects.first()
        currency.volume_discounts.all().delete()
        currency.default_isk_per_lp, currency.sell_isk_per_lp = 800, 900
        currency.save()
        buyback = EveBuybackSettings.load()
        TribeGroup.objects.create(
            tribe=self.freighters.tribe,
            name="Loyalty Points",
            code="supply.loyalty-points",
        )
        for code, feature, ask in (
            (
                "supply.freighters",
                "freight.manage",
                Ask("freight.route", self.rens.pk, {"isk_per_m3": 350}),
            ),
            (
                "supply.mining",
                "buyback.manage",
                Ask("buyback.rates", buyback.pk, {"demand_jita_buy": 0.71}),
            ),
            (
                "supply.loyalty-points",
                "industry.loyalty.settings",
                Ask("lp.prices", currency.pk, {"sell_isk_per_lp": 950}),
            ),
        ):
            with self.subTest(code):
                chief = User.objects.create_user(code)
                group = TribeGroup.objects.get(code=code)
                TribeGroupChief.objects.create(tribe_group=group, user=chief)
                TribeGroupMembership.objects.create(
                    tribe_group=group,
                    user=chief,
                    status=TribeGroupMembership.STATUS_ACTIVE,
                )
                clear_feature_cache()
                with self.assertRaises(ActionRefused):
                    # Before the group is given the screen, it can't approve.
                    self.ask(ask)
                PilotFeature.objects.create(
                    code=feature,
                    label=feature,
                    scope=FEATURE_DEFINITIONS[feature].scope,
                ).tribe_groups.add(group)
                clear_feature_cache()
                request = self.request(ask)
                shown = self.get(f"/requests/{request.pk}", chief).json()
                response = self.approve(request, chief, shown=shown)
                self.assertEqual(200, response.status_code, response.content)

    def test_what_is_unticked_is_left_out_and_the_pilot_is_told(self):
        request = self.request()
        response = self.approve(request, leave_out=("Jita → Hek",))
        self.assertEqual(
            ["saved", "left_out"],
            [row["outcome"] for row in response.json()["changes"]],
        )
        self.assertEqual([350, 300], self.rates())
        message = NotificationDelivery.objects.filter(
            notification_type=ANSWERED
        ).first()
        self.assertIn("left out Jita → Hek", message.payload["body"])

    def test_a_value_already_set_by_hand_can_still_be_approved(self):
        request = self.request()
        EveFreightRoute.objects.update(isk_per_m3=350)
        with patch(
            "manage_hub.assistant_requests.save", side_effect=AssertionError
        ):
            response = self.approve(request)
        self.assertEqual(200, response.status_code, response.content)
        self.assertEqual("approved", response.json()["state"])

    def test_a_value_the_database_cannot_hold_is_refused(self):
        with patch("manage_hub.assistant_actions.call", side_effect=DataError):
            with self.assertRaisesMessage(ActionRefused, "can't store"):
                self.ask()

    def test_a_value_that_moved_since_the_page_was_opened_is_refused(self):
        request = self.request()
        shown = self.get(f"/requests/{request.pk}", self.chief).json()
        EveFreightRoute.objects.filter(pk=self.hek.pk).update(isk_per_m3=310)
        response = self.approve(request, shown=shown)
        self.assertEqual(409, response.status_code)
        self.assertIn("Jita → Hek changed", response.json()["detail"])
        self.assertEqual([300, 310], self.rates())
        # The page now shows the new value, and approving that works.
        again = self.get(f"/requests/{request.pk}", self.chief).json()
        self.assertEqual(310, again["changes"][1]["now"])
        self.assertEqual(300, again["changes"][1]["asked_from"])
        self.assertEqual(200, self.approve(request).status_code)
        self.assertEqual([350, 350], self.rates())

    def test_approving_twice_applies_it_once(self):
        request = self.request()
        shown = self.get(f"/requests/{request.pk}", self.chief).json()
        self.approve(request)
        response = self.approve(request, shown=shown)
        self.assertEqual(409, response.status_code)
        self.assertIn("already approved", response.json()["detail"])
        self.assertEqual(
            2, len(self.get("/changes", self.root).json()["changes"])
        )

    def test_when_one_cannot_be_saved_none_are(self):
        request = self.request()
        real = call

        def refuse_hek(user, function, **values):
            if values["route_id"] == self.hek.pk:
                raise SiteRefused("Not that one.")
            return real(user, function, **values)

        with patch("manage_hub.assistant_actions.call", refuse_hek):
            response = self.approve(request)
        self.assertEqual(409, response.status_code)
        self.assertIn("Jita → Hek can't be saved", response.json()["detail"])
        self.assertEqual([300, 300], self.rates())
        request.refresh_from_db()
        self.assertEqual("waiting", request.state)

    def test_a_removed_route_is_shown_as_gone(self):
        request = self.request()
        self.hek.delete()
        rows = self.get(f"/requests/{request.pk}", self.chief).json()
        self.assertEqual(
            [True, False], [row["exists"] for row in rows["changes"]]
        )
        self.assertEqual(409, self.approve(request).status_code)
        response = self.approve(request, leave_out=("Jita → Hek",))
        self.assertEqual(200, response.status_code)

    def test_only_the_approvers_can_open_or_answer_it(self):
        request = self.request()
        stranger = User.objects.create_user("stranger")
        shown = self.get(f"/requests/{request.pk}", self.chief).json()
        for user in (stranger, self.pilot, self.root):
            with self.subTest(user.username):
                self.assertEqual(
                    404, self.approve(request, user, shown=shown).status_code
                )
                self.assertEqual(
                    404,
                    self.post(
                        f"{request.pk}/turn-down", user=user
                    ).status_code,
                )
                self.assertEqual([], self.get("/requests", user).json())
        self.assertEqual(
            404, self.get(f"/requests/{request.pk}", stranger).status_code
        )
        # Stepped down since the link was sent.
        self.seat.user = stranger
        self.seat.save()
        self.assertEqual(
            404, self.approve(request, self.chief, shown=shown).status_code
        )
        self.assertEqual([300, 300], self.rates())

    def test_no_tool_can_answer_or_change_a_mode(self):
        request = self.request()
        for function, values in (
            (
                router.post_undo_change,
                {"change_id": 1},
            ),
            (
                assistants_router.post_approve_request,
                {
                    "request_id": request.pk,
                    "payload": assistants_router.ApproveBody(changes=[]),
                },
            ),
            (
                assistants_router.post_turn_down_request,
                {"request_id": request.pk},
            ),
            (
                assistants_router.patch_assistant_action,
                {
                    "action": "freight.route",
                    "payload": assistants_router.ActionModeBody(
                        needs_approval=False
                    ),
                },
            ),
        ):
            with self.assertRaisesMessage(SiteRefused, "Only a person"):
                call(self.chief, function, **values)

    def test_changes_name_both_people(self):
        self.approve(self.request())
        [row, _] = self.get("/changes", self.root).json()["changes"]
        self.assertEqual(
            ("pilot", "Claude", "chief"),
            (row["user_name"], row["assistant"], row["approved_by"]),
        )
        self.assertTrue(row["can_undo"])

    # --- Other ends

    def test_turned_down_withdrawn_and_expired_change_nothing(self):
        request = self.request()
        self.assertEqual(200, self.post(f"{request.pk}/turn-down").status_code)
        self.assertEqual(["pilot"], self.told(ANSWERED))

        request = self.request()
        self.assertEqual(
            404,
            self.post(f"{request.pk}/withdraw", user=self.chief).status_code,
        )
        response = self.post(f"{request.pk}/withdraw", user=self.pilot)
        self.assertEqual("withdrawn", response.json()["state"])
        self.assertEqual(409, self.approve(request).status_code)

        request = self.request()
        AssistantRequest.objects.filter(pk=request.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        # Even before the hourly task has closed it.
        self.assertEqual([], self.get("/requests", self.chief).json())
        self.assertEqual(409, self.approve(request).status_code)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(1, expire_overdue())
        self.assertEqual(0, expire_overdue())
        request.refresh_from_db()
        self.assertEqual("expired", request.state)
        self.assertEqual([300, 300], self.rates())

    def test_a_waiting_request_is_a_task_for_the_chiefs(self):
        request = self.request()
        [item] = collect_assistant_requests()
        self.assertEqual(TeamKind.TRIBE_GROUP, item.team_kind)
        self.assertEqual(self.freighters.pk, item.team_id)
        self.assertEqual("Approve 2 Freight changes", item.title)
        # Nobody else is offered a task they couldn't open.
        self.assertEqual(
            [True, False, False],
            [
                Membership(user).can_act(
                    item.team_kind, item.team_id, item.team_role
                )
                for user in (self.chief, self.root, self.pilot)
            ],
        )
        self.seat.delete()
        [item] = collect_assistant_requests()
        self.assertEqual(
            (TeamKind.STAFF, "assistants"), (item.team_kind, item.team_role)
        )
        self.approve(request, self.root)
        self.assertEqual([], collect_assistant_requests())

    def test_more_requests_take_no_more_queries(self):
        def queries():
            with CaptureQueriesContext(connection) as captured:
                self.get("/requests", self.chief)
            return len(captured)

        self.request()
        few = queries()
        for rate in range(1, 5):
            self.request(
                Ask("freight.route", self.rens.pk, {"isk_per_m3": rate})
            )
        self.assertEqual(few, queries())


class ActionModesTestCase(ManageApiTestCase):
    def switch(self, action, needs, user=None):
        return self.client.patch(
            f"/api/manage/assistants/{action}",
            {"needs_approval": needs},
            content_type="application/json",
            **auth_headers(user or self.root),
        )

    def test_only_superusers_see_and_turn_the_switches(self):
        pilot = User.objects.create_user("pilot")
        self.assertEqual(403, self.get("/assistants", pilot).status_code)
        self.assertEqual(
            403, self.switch("freight.route", False, pilot).status_code
        )
        rows = self.get("/assistants", self.root).json()
        self.assertEqual(list(ACTIONS), [row["key"] for row in rows])

    def test_a_switch_is_kept_listed_and_can_be_undone(self):
        self.assertTrue(needs_approval("freight.route"))
        self.assertEqual(200, self.switch("freight.route", False).status_code)
        self.assertFalse(needs_approval("freight.route"))
        [row] = self.get("/changes", self.root).json()["changes"]
        self.assertEqual("assistants", row["screen"])
        self.client.post(
            f"/api/manage/changes/{row['id']}/undo", **auth_headers(self.root)
        )
        self.assertTrue(needs_approval("freight.route"))

    def test_an_action_nobody_knows_needs_approval(self):
        self.assertTrue(needs_approval("made.up"))
        self.assertEqual(404, self.switch("made.up", False).status_code)

    def test_every_action_names_real_things(self):
        screens = {screen.key: screen.group for screen in SCREENS}
        for action in ACTIONS.values():
            with self.subTest(action.key):
                self.assertEqual(action.area, screens[action.screen])
                self.assertIn(action.screen, SCREEN_NAMES)
                self.assertLessEqual(
                    set(action.fields), set(action.model_setting.fields)
                )
                self.assertIsNotNone(body_of(action, _samples(action)))


def _samples(action):
    """A value each field's own type takes."""
    # Every field here is a number, a share of one, or a switch, but one.
    return {
        name: "produced" if name == "strategy" else 1 for name in action.fields
    }
