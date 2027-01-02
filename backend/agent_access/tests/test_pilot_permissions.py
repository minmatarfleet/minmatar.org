"""The permission matrix: every pilot tool against every role.

`PERMISSIONS` is the one place that says who may use which tool. The test
signs each role in, and checks that `tools/list` offers exactly the tools
the matrix allows and that calling any other tool is refused. A tool
missing from the matrix fails the build, so nobody can add a tool without
deciding who gets it.
"""

from datetime import timedelta

from django.contrib.auth.models import Group
from django.utils import timezone

from agent_access import pilot
from agent_access.models import (
    AgentAreaSwitch,
    AgentGrant,
    AgentPilotCall,
    AgentPilotSettings,
)
from agent_access.tests.pilot_helpers import PilotTestCase

ADMIN_TOOLS = frozenset(t.name for t in pilot.ADMIN_TOOLS)
CORP_LEADER_TOOLS = frozenset(
    {
        "list_corporation_members",
        "corp_trial_tasks",
        "corp_leave_tasks",
        "corp_application_tasks",
        "corp_activity_review",
        "corp_likely_dual_citizens",
    }
)
EXECUTOR_TOOLS = frozenset({"list_corporations", "list_corporation_members"})
# Read-only industry planning: every member who may use the MCP.
INDUSTRY_TOOLS = frozenset(
    {
        "plan_industry_job",
        "quote_invention",
        "list_industry_facilities",
        "get_system_industry",
        "get_refine_rate",
    }
)
MEMBER_TOOLS = frozenset({"whoami"}) | INDUSTRY_TOOLS
# Doctrines and fittings: whoever may propose or review their changes reads.
DOCTRINE_READ_TOOLS = frozenset(
    {
        "list_doctrines",
        "get_doctrine",
        "list_fittings",
        "get_fitting",
        "list_change_requests",
    }
)
# Whoever may propose changes on the site (Readiness members).
PROPOSER_TOOLS = DOCTRINE_READ_TOOLS | frozenset(
    {
        "set_fitting_tags",
        "propose_fitting",
        "propose_fitting_change",
        "propose_refit",
        "propose_module_substitution",
        "propose_doctrine",
        "propose_doctrine_change",
        "propose_retirement",
        "withdraw_proposal",
    }
)
# Whoever may approve them (Readiness chief).
REVIEWER_TOOLS = DOCTRINE_READ_TOOLS | {
    "review_change_request",
    "set_fitting_tags",
}

# The reading tools (#3850), offered once their area is switched on.
AREA_TOOLS = frozenset(
    {
        "get_rules",
        "list_requests",
        "send_request",
        "withdraw_request",
        "apply_to_tribe",
        "apply_to_corporation",
        "volunteer_as_chief",
        "leave_or_remove_member",
        "answer_fleet",
        "plan_training",
        "change_my_characters",
        "claim_srp",
        "act_on_task",
        "change_my_preferences",
        "list_fleets",
        "get_fleet",
        "list_battle_reports",
        "make_battle_report",
        "analyze_combat_log",
        # Every alliance pilot may schedule a fleet on the site
        # (fleets.create). Pilots who may not: test_fleet_tools.WhoTest.
        "schedule_fleet",
        "set_fleet_ships",
        "sort_fleet_fights",
        "change_fleet_commanders",
        "send_fleet_ping",
        "write_fleet_report",
        "cancel_fleet",
        "get_my_characters",
        "check_readiness",
        "list_doctrines",
        "get_doctrine",
        "get_fitting",
        "check_srp",
        "list_srp_requests",
        "get_tribe",
        "get_corporation",
        "quote_freight",
        "appraise_buyback",
        "list_industry_orders",
        "get_industry_order",
        "get_product",
        "get_market",
        "get_lp",
        "list_structures",
        "list_timers",
        # Every pilot who sees structures and intel on the site.
        "add_timer",
        "report_structure",
        "suggest_location",
        "share_intel",
        # intel.view is the alliance's by default.
        "get_intel",
        # intel.standings is too.
        "get_affiliations",
        "get_campaign",
        # Every pilot of the Alliance.
        "report_campaign_system",
        "start_gang",
        "get_learning",
        "find_a_mentor",
        "book_a_class",
        # Asking to become a mentor is for everyone too.
        "teach_a_class",
        "open_help_ticket",
        # posts.create is the alliance's.
        "write_site_post",
        "get_my_tasks",
        "search_site",
        "take_industry_work",
        "save_build_plan",
        "change_market_order",
        "order_from_buyback",
        "order_lp",
        "ask_a_refiner",
    }
)
GROUP_CHIEF_TOOLS = frozenset(
    {
        "list_group_applicants",
        "decide_tribe_application",
        "invite_to_group",
        "change_group_rank",
        "change_group_requirement",
        "change_group_page",
        "change_group_event",
    }
)
# tribes.structure.manage, and tribes.configure.
STRUCTURE_TOOLS = frozenset({"change_tribe_chief"})
TRIBE_RULES_TOOLS = frozenset({"change_group_rules"})
# Superusers only (test_tribe_tools).
SUPERUSER_TOOLS = frozenset({"set_group_channel"})
RECRUITER_TOOLS = frozenset({"decline_corporation_application"})
TRIAL_TOOLS = frozenset({"promote_trial_member"})
# The corporation's Discord: its CEO and directors.
CORP_DISCORD_TOOLS = frozenset(
    {"get_corporation_discord", "invite_to_corporation_discord"}
)
CORP_CHANGE_TOOLS = (
    CORP_DISCORD_TOOLS
    | RECRUITER_TOOLS
    | TRIAL_TOOLS
    | frozenset(
        {
            "change_pilot_leave",
            "make_alumni",
            "flag_dual_citizen",
            "refresh_corporation",
            "change_corporation_page",
            "change_corporation_requirement",
            "change_corporation_reddit_post",
        }
    )
)
CEO_TOOLS = CORP_CHANGE_TOOLS | {"answer_departures"}
# recruitment.scout is staff's.
SCOUT_TOOLS = frozenset({"track_scout_reply"})
TEAM_LEADER_TOOLS = frozenset({"list_team_tasks", "give_task", "run_project"})
# Whoever opens a settings screen: each section asks the screen's own
# endpoint (test_content_tools).
SETTINGS_TOOLS = frozenset({"find_settings", "get_settings"})
LEARNING_MANAGER_TOOLS = frozenset(
    {
        "change_class",
        "decide_mentor",
        "change_guide",
        "change_certificate",
        "change_certificate_award",
    }
)
# Content staff, survey managers, task admins and superusers.
CONTENT_STAFF_TOOLS = frozenset(
    {
        "change_post_tag",
        "change_creator_item",
        "change_help_category",
        "change_task_rule",
        "change_survey",
        "message_pilots_to_reconnect",
    }
)
SURVEY_TOOLS = frozenset({"get_survey_results"})
# Fleet Commanders, Diplomats and the intel team; Recon has all but
# set_main_alliance and change_coalition (test_affiliation_tools).
AFFILIATION_TOOLS = frozenset(
    {
        "change_standing",
        "save_group_record",
        "set_main_alliance",
        "change_coalition",
    }
)
# Freighters chiefs, and staff who set SRP amounts.
FREIGHT_CHIEF_TOOLS = frozenset({"change_freight"})
SRP_AMOUNT_TOOLS = frozenset({"change_srp_amount"})
# Readiness members (test_character_tools).
SKILLSET_TOOLS = frozenset({"change_skillset"})
# The Market group (test_market_tools).
MARKET_TOOLS = frozenset({"change_market_tracking"})
# The Mining group, the Loyalty Points group and Supply's industry chiefs
# (test_trade_setting_tools).
TRADE_TOOLS = frozenset(
    {
        "change_buyback",
        "change_lp_price",
        "change_product_strategy",
        "change_delivery_location",
    }
)
# Supply's chiefs and the Market group; whoever has an order may cancel it
# (test_order_tools).
ORDER_TOOLS = frozenset({"place_industry_order", "cancel_industry_order"})
# Fleet Commanders (test_fleet_request_tools).
FEED_TOOLS = frozenset({"change_fleet_feed"})

# Freighters chiefs (test_location_tools).
PLACE_TOOLS = frozenset({"decide_location", "change_location"})
# Recon, Fleet Commanders and the intel team (test_intel_tools).
INTEL_TOOLS = frozenset({"work_intel_task", "change_intel_records"})
# Fleet Commanders (test_structure_tools).
TIMER_TOOLS = frozenset({"change_timer"})
# Who runs campaigns (test_campaign_tools).
CAMPAIGN_TOOLS = frozenset(
    {
        "change_campaign_details",
        "change_campaign_plan",
        "write_commander_order",
        "publish_commander_order",
        "change_campaign_people",
        "change_campaign_status",
    }
)

# Role -> what the areas add to PERMISSIONS when every one is on.
AREA_PERMISSIONS = {
    "member": AREA_TOOLS,
    "recruiter": AREA_TOOLS | RECRUITER_TOOLS,
    "people_team": AREA_TOOLS | STRUCTURE_TOOLS,
    "outside_ceo": AREA_TOOLS,
    "director": AREA_TOOLS | TEAM_LEADER_TOOLS | CORP_CHANGE_TOOLS,
    "ceo": AREA_TOOLS | TEAM_LEADER_TOOLS | CEO_TOOLS,
    "executor": AREA_TOOLS | TEAM_LEADER_TOOLS | CEO_TOOLS,
    "readiness_chief": AREA_TOOLS | TEAM_LEADER_TOOLS | GROUP_CHIEF_TOOLS,
    # Has the Doctrines manage screen.
    "readiness_member": AREA_TOOLS
    | TEAM_LEADER_TOOLS
    | SETTINGS_TOOLS
    | SKILLSET_TOOLS,
    "freighters_chief": AREA_TOOLS
    | TEAM_LEADER_TOOLS
    | GROUP_CHIEF_TOOLS
    | FREIGHT_CHIEF_TOOLS
    | SETTINGS_TOOLS
    | PLACE_TOOLS,
    # Can't change a freight price on the site either.
    "freighters_member": AREA_TOOLS,
    "srp_manager": AREA_TOOLS
    | TEAM_LEADER_TOOLS
    | SRP_AMOUNT_TOOLS
    | SETTINGS_TOOLS,
    "superuser": AREA_TOOLS
    | TEAM_LEADER_TOOLS
    | GROUP_CHIEF_TOOLS
    | STRUCTURE_TOOLS
    | TRIBE_RULES_TOOLS
    | CEO_TOOLS
    | SCOUT_TOOLS
    | SURVEY_TOOLS
    | AFFILIATION_TOOLS
    | FREIGHT_CHIEF_TOOLS
    | SRP_AMOUNT_TOOLS
    | SKILLSET_TOOLS
    | MARKET_TOOLS
    | TRADE_TOOLS
    | ORDER_TOOLS
    | SETTINGS_TOOLS
    | LEARNING_MANAGER_TOOLS
    | CONTENT_STAFF_TOOLS
    | FEED_TOOLS
    | PLACE_TOOLS
    | INTEL_TOOLS
    | TIMER_TOOLS
    | CAMPAIGN_TOOLS
    | SUPERUSER_TOOLS,
    "superuser_admin": AREA_TOOLS
    | TEAM_LEADER_TOOLS
    | GROUP_CHIEF_TOOLS
    | STRUCTURE_TOOLS
    | TRIBE_RULES_TOOLS
    | CEO_TOOLS
    | SCOUT_TOOLS
    | SURVEY_TOOLS
    | AFFILIATION_TOOLS
    | FREIGHT_CHIEF_TOOLS
    | SRP_AMOUNT_TOOLS
    | SKILLSET_TOOLS
    | MARKET_TOOLS
    | TRADE_TOOLS
    | ORDER_TOOLS
    | SETTINGS_TOOLS
    | LEARNING_MANAGER_TOOLS
    | CONTENT_STAFF_TOOLS
    | FEED_TOOLS
    | PLACE_TOOLS
    | INTEL_TOOLS
    | TIMER_TOOLS
    | CAMPAIGN_TOOLS
    | SUPERUSER_TOOLS,
}

# Role -> the tools it may use. Roles that can't sign in have no entry: the
# sign-in itself is refused (test_oauth.AuthorizeTest).
PERMISSIONS = {
    "member": MEMBER_TOOLS,
    "recruiter": MEMBER_TOOLS,
    "people_team": MEMBER_TOOLS,
    "outside_ceo": MEMBER_TOOLS,
    "director": MEMBER_TOOLS | CORP_LEADER_TOOLS,
    "ceo": MEMBER_TOOLS | CORP_LEADER_TOOLS,
    "executor": MEMBER_TOOLS | CORP_LEADER_TOOLS | EXECUTOR_TOOLS,
    "readiness_chief": MEMBER_TOOLS | REVIEWER_TOOLS,
    "readiness_member": MEMBER_TOOLS | PROPOSER_TOOLS,
    "freighters_chief": MEMBER_TOOLS,
    "freighters_member": MEMBER_TOOLS,
    "srp_manager": MEMBER_TOOLS,
    "superuser": MEMBER_TOOLS
    | CORP_LEADER_TOOLS
    | EXECUTOR_TOOLS
    | PROPOSER_TOOLS
    | REVIEWER_TOOLS,
    "superuser_admin": MEMBER_TOOLS
    | CORP_LEADER_TOOLS
    | EXECUTOR_TOOLS
    | PROPOSER_TOOLS
    | REVIEWER_TOOLS
    | ADMIN_TOOLS,
}


class PermissionMatrixTest(PilotTestCase):
    def roles(self):
        ceo = self.member("ceo")
        corporation = self.corporation(98000001, ceo=ceo)
        director = self.member("director")
        self.add_director(corporation, director, 9001)
        executor = self.member("executor")
        self.make_executor(self.corporation(98000100, ceo=executor))
        recruiter = self.member("recruiter")
        corporation.recruiters.add(self.character(recruiter, 9002, 98000001))
        people = self.member("people")
        people.groups.add(Group.objects.get_or_create(name="People Team")[0])
        outsider = self.member("outsider")
        self.corporation(98000300, alliance_id=99000001, ceo=outsider)
        readiness_chief = self.member("readiness_chief")
        readiness_member = self.member("readiness_member")
        self.readiness_tribe(chief=readiness_chief, members=[readiness_member])
        freighters_chief = self.member("freighters_chief")
        freighters_member = self.member("freighters_member")
        self.freighters(chief=freighters_chief, members=[freighters_member])
        srp_manager = self.srp_manager()
        return {
            "member": (self.member(), "pilot"),
            "recruiter": (recruiter, "pilot"),
            "people_team": (people, "pilot"),
            "outside_ceo": (outsider, "pilot"),
            "director": (director, "pilot"),
            "ceo": (ceo, "pilot"),
            "executor": (executor, "pilot"),
            "readiness_chief": (readiness_chief, "pilot"),
            "readiness_member": (readiness_member, "pilot"),
            "freighters_chief": (freighters_chief, "pilot"),
            "freighters_member": (freighters_member, "pilot"),
            "srp_manager": (srp_manager, "pilot"),
            "superuser": (self.superuser(), "pilot"),
            "superuser_admin": (self.superuser("admin2"), "pilot admin"),
        }

    def test_every_tool_is_in_the_matrix(self):
        listed = set().union(*PERMISSIONS.values(), *AREA_PERMISSIONS.values())
        self.assertEqual(set(pilot.ALL_TOOLS) - listed, set())

    def test_every_role_is_offered_exactly_its_tools(self):
        for role, (user, scope) in self.roles().items():
            with self.subTest(role=role):
                token = self.sign_in(user, scope=scope)["access_token"]
                self.assertEqual(self.tool_names(token), PERMISSIONS[role])

    def test_switched_on_areas_offer_each_role_exactly_its_tools(self):
        AgentAreaSwitch.objects.update(enabled=True, changes=True)
        for role, (user, scope) in self.roles().items():
            with self.subTest(role=role):
                token = self.sign_in(user, scope=scope)["access_token"]
                expected = PERMISSIONS[role] | AREA_PERMISSIONS[role]
                self.assertEqual(
                    sorted(self.tool_names(token)), sorted(expected)
                )

    def test_every_tool_a_role_lacks_is_refused_when_called(self):
        AgentPilotSettings.objects.filter(pk=1).update(refusals_to_revoke=999)
        AgentAreaSwitch.objects.update(enabled=True, changes=True)
        allowed = {
            role: tools | AREA_PERMISSIONS[role]
            for role, tools in PERMISSIONS.items()
        }
        for role, (user, scope) in self.roles().items():
            token = self.sign_in(user, scope=scope)["access_token"]
            for name in sorted(set(pilot.ALL_TOOLS) - allowed[role]):
                with self.subTest(role=role, tool=name):
                    reply = self.call_tool(token, name).json()
                    self.assertIn("error", reply)
                    self.assertTrue(
                        AgentPilotCall.objects.filter(
                            user=user, tool=name, refused=True
                        ).exists()
                    )

    def test_a_tool_without_a_gate_cannot_be_built(self):
        with self.assertRaises(TypeError):
            pilot.PilotTool(name="x", definition={}, gate=None, run=None)

    def test_authorize_refuses_tools_not_in_the_registry(self):
        user = self.member()
        self.sign_in(user)
        principal = pilot.Principal(AgentGrant.objects.get())
        stranger = pilot.PilotTool(
            name="whoami",
            definition={},
            gate=pilot.everyone,
            run=lambda *a: ({}, ""),
        )
        self.assertFalse(pilot.authorize(principal, stranger))
        self.assertFalse(pilot.authorize(principal, None))


class CallRulesTest(PilotTestCase):
    def test_whoami(self):
        token = self.sign_in(self.member())["access_token"]
        reply = self.call_tool(token, "whoami").json()["result"]
        self.assertFalse(reply["isError"])
        self.assertEqual(reply["structuredContent"]["username"], "pilot")
        self.assertEqual(reply["structuredContent"]["scopes"], ["pilot"])

    def test_extra_arguments_are_refused(self):
        token = self.sign_in(self.member())["access_token"]
        reply = self.call_tool(token, "whoami", {"user": "admin"}).json()
        self.assertIn("Unexpected arguments", reply["error"]["message"])

    def test_argument_mistakes_dont_revoke_the_sign_in(self):
        token = self.sign_in(self.member())["access_token"]
        for _ in range(6):
            self.call_tool(token, "whoami", {"user": "admin"})
        self.assertIsNone(AgentGrant.objects.get().revoked_at)
        self.assertEqual(self.call(token).status_code, 200)

    def test_unknown_and_unoffered_tools_look_the_same(self):
        token = self.sign_in(self.member())["access_token"]
        unknown = self.call_tool(token, "no_such_tool").json()
        unoffered = self.call_tool(token, "send_message").json()
        self.assertEqual(
            unknown["error"]["message"].replace("no_such_tool", "X"),
            unoffered["error"]["message"].replace("send_message", "X"),
        )

    def test_repeated_refusals_revoke_the_sign_in(self):
        token = self.sign_in(self.member())["access_token"]
        for _ in range(5):
            self.call_tool(token, "send_message")
        self.assertIsNotNone(AgentGrant.objects.get().revoked_at)
        self.assertEqual(self.call(token).status_code, 401)

    def test_rate_limit(self):
        AgentPilotSettings.objects.filter(pk=1).update(calls_per_minute=2)
        token = self.sign_in(self.member())["access_token"]
        self.call_tool(token, "whoami")
        self.call_tool(token, "whoami")
        reply = self.call_tool(token, "whoami").json()["result"]
        self.assertTrue(reply["isError"])
        self.assertIn("Rate limit", reply["content"][0]["text"])

    def test_calls_turned_away_by_the_rate_limit_do_not_count(self):
        AgentPilotSettings.objects.filter(pk=1).update(
            calls_per_minute=2, calls_per_day=3
        )
        user = self.member()
        token = self.sign_in(user)["access_token"]

        def whoami():
            result = self.call_tool(token, "whoami").json()["result"]
            return result["content"][0]["text"] if result["isError"] else ""

        def a_minute_passes(calls):
            calls.update(created_at=timezone.now() - timedelta(minutes=2))

        self.assertEqual([whoami(), whoami()], ["", ""])
        for _ in range(4):  # the app retries
            self.assertEqual(whoami(), pilot.MINUTE_LIMIT)
        # The two that ran are a minute old; the retries are not.
        a_minute_passes(AgentPilotCall.objects.filter(user=user, ok=True))
        self.assertEqual(whoami(), "")
        # Three ran today, and that is the day's limit still.
        a_minute_passes(AgentPilotCall.objects.filter(user=user, ok=True))
        self.assertEqual(whoami(), pilot.DAY_LIMIT)

    def test_admin_tool_runs_under_the_sign_in_key(self):
        token = self.sign_in(self.superuser(), scope="pilot admin")[
            "access_token"
        ]
        reply = self.call_tool(token, "list_subreddits").json()["result"]
        self.assertFalse(reply["isError"], reply)
        grant = AgentGrant.objects.get()
        self.assertTrue(
            grant.admin_key.reddit_calls.filter(
                tool="list_subreddits"
            ).exists()
        )
