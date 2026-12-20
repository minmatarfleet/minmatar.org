"""The pilot MCP's member tools, the member's own assistants API, the
redirect allowlist and the industry tools."""

import inspect
import json
from unittest import mock

from django.core.exceptions import ValidationError

from agent_access import industry_tools, oauth, pilot
from agent_access.models import (
    AgentGrant,
    AgentPilotCall,
    AgentPilotSettings,
)
from agent_access.tests.pilot_helpers import (
    INDUSTRY_TOOL_NAMES,
    IP,
    LOOPBACK,
    PilotTestCase,
)
from app.errors import ErrorResponse
from app.testing import auth_headers
from industry.endpoints.planner.schemas import (
    RefineRateResponseSchema,
)

CHATGPT = "https://chatgpt.com/connector_platform_oauth_redirect"
CHATGPT_PER_CONNECTOR = "https://chatgpt.com/connector/oauth/abc123"
INDUSTRY_NAMES = set(INDUSTRY_TOOL_NAMES)


class AssistantsCase(PilotTestCase):
    def token(self, user) -> str:
        return self.sign_in(user)["access_token"]

    def api(self, user, method, path, body=None):
        self.client.logout()
        kwargs = dict(auth_headers(user))
        if body is not None:
            kwargs["data"] = json.dumps(body)
            kwargs["content_type"] = "application/json"
        return getattr(self.client, method)(f"/api/assistants{path}", **kwargs)


class PilotSignInTest(AssistantsCase):
    def test_sign_in_lists_member_tools_only(self):
        token = self.token(self.member())
        self.assertEqual(self.tool_names(token), {"whoami", *INDUSTRY_NAMES})

    def test_whoami_shows_only_pilot_scope(self):
        user = self.member()
        self.character(user, 9001)
        out = self.call_tool(self.token(user), "whoami").json()["result"]
        data = out["structuredContent"]
        self.assertEqual(data["scopes"], ["pilot"])
        self.assertEqual(
            [c["character_id"] for c in data["characters"]], [9001]
        )

    def test_admin_tools_are_unreachable_without_the_admin_scope(self):
        """Even a superuser who signs in for pilot tools only."""
        admin = self.superuser()
        token = self.token(admin)
        self.assertEqual(
            self.tool_names(token) & pilot.ADMIN_TOOLS_NAMES, set()
        )
        for name in sorted(pilot.ADMIN_TOOLS_NAMES)[:3]:
            reply = self.call_tool(token, name).json()
            self.assertEqual(reply["error"]["message"], f"Unknown tool {name}")
        self.assertTrue(
            AgentPilotCall.objects.filter(user=admin, refused=True).exists()
        )

    def test_limits_are_per_pilot_across_sign_ins(self):
        AgentPilotSettings.objects.filter(pk=1).update(calls_per_minute=2)
        user = self.member()
        first, second = self.token(user), self.token(user)
        self.call_tool(first, "whoami")
        self.call_tool(second, "whoami")
        reply = self.call_tool(first, "whoami").json()["result"]
        self.assertTrue(reply["isError"])
        self.assertIn("Rate limit", reply["content"][0]["text"])
        # another member is unaffected
        reply = self.call_tool(
            self.token(self.member("other")), "whoami"
        ).json()["result"]
        self.assertFalse(reply["isError"])


class AssistantsApiTest(AssistantsCase):
    def test_anonymous_is_refused(self):
        self.client.logout()
        for method, path in (
            ("get", ""),
            ("delete", "/apps/1"),
            ("get", "/calls"),
        ):
            response = getattr(self.client, method)(f"/api/assistants{path}")
            self.assertEqual(response.status_code, 401, path)

    def test_the_key_endpoints_are_gone(self):
        user = self.member()
        self.assertEqual(
            self.api(user, "post", "/keys", {"name": "x"}).status_code, 404
        )
        self.assertEqual(self.api(user, "delete", "/keys/1").status_code, 404)
        self.assertEqual(
            set(self.api(user, "get", "").json()),
            {"mcp_url", "enabled", "can_use", "apps"},
        )

    def test_a_guest_can_list(self):
        self.assertEqual(self.api(self.guest(), "get", "").status_code, 200)

    def test_disconnect_own_app_and_not_anothers(self):
        mine, other = self.member(), self.member("other")
        self.sign_in(mine)
        grant = AgentGrant.objects.get(user=mine)
        self.assertEqual(
            self.api(other, "delete", f"/apps/{grant.pk}").status_code, 404
        )
        grant.refresh_from_db()
        self.assertIsNone(grant.revoked_at)
        apps = self.api(mine, "get", "").json()["apps"]
        self.assertEqual([a["id"] for a in apps], [grant.pk])
        self.assertEqual(apps[0]["name"], "Claude")
        self.assertEqual(
            self.api(mine, "delete", f"/apps/{grant.pk}").status_code, 204
        )
        grant.refresh_from_db()
        self.assertIsNotNone(grant.revoked_at)
        self.assertEqual(self.api(mine, "get", "").json()["apps"], [])

    def test_others_apps_are_not_listed(self):
        mine, other = self.member(), self.member("other")
        self.sign_in(other)
        self.assertEqual(self.api(mine, "get", "").json()["apps"], [])

    def test_recent_calls_are_only_my_own_and_hide_arguments(self):
        mine, other = self.member(), self.member("other")
        token, other_token = self.token(mine), self.token(other)
        self.call_tool(token, "whoami")
        self.call_tool(other_token, "whoami")
        rows = self.api(mine, "get", "/calls").json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["tool"], "whoami")
        self.assertEqual(rows[0]["via"], "Claude")
        self.assertNotIn("arguments", rows[0])
        self.assertNotIn("ip", rows[0])
        self.assertEqual(
            self.api(mine, "get", "/calls?limit=0").status_code, 200
        )


class RedirectAllowlistTest(PilotTestCase):
    def test_defaults_are_claude_chatgpt_and_loopback(self):
        settings = AgentPilotSettings.get()
        self.assertIn(CHATGPT, settings.redirect_uri_list)
        self.assertIn(
            oauth.CLAUDE_REDIRECT_URIS[0], settings.redirect_uri_list
        )
        self.assertTrue(settings.allow_loopback_redirects)
        for uri in (CHATGPT, LOOPBACK, *oauth.CLAUDE_REDIRECT_URIS):
            self.assertTrue(oauth.allowed_redirect_uri(uri), uri)

    def test_unlisted_callbacks_are_refused_everywhere(self):
        for uri in (
            CHATGPT_PER_CONNECTOR,  # not until an admin lists it
            CHATGPT + "/",
            CHATGPT + "?x=1",
            "https://chatgpt.com.evil.example/connector_platform_oauth_redirect",
            "http://chatgpt.com/connector_platform_oauth_redirect",
            "https://evil.example/cb",
        ):
            with self.subTest(uri=uri):
                self.assertFalse(oauth.allowed_redirect_uri(uri))
                self.assertEqual(self.register([uri]).status_code, 400)

    def test_an_admin_added_exact_callback_works_and_removal_ends_it(self):
        self.assertEqual(
            self.register([CHATGPT_PER_CONNECTOR]).status_code, 400
        )
        settings = AgentPilotSettings.get()
        settings.allowed_redirect_uris += "\n" + CHATGPT_PER_CONNECTOR
        settings.save()
        self.redirect = CHATGPT_PER_CONNECTOR
        user = self.member()
        tokens = self.sign_in(user)
        self.assertIn("whoami", self.tool_names(tokens["access_token"]))
        # removed: the same client is now refused at the authorize step
        settings.allowed_redirect_uris = ""
        settings.save()
        self.client.force_login(user)
        response = self.client.get(
            "/api/agent/oauth/authorize",
            self.authorize_params(tokens["client_id"]),
            HTTP_X_FORWARDED_FOR=IP,
        )
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("Location", response)

    def test_loopback_can_be_switched_off(self):
        AgentPilotSettings.objects.filter(pk=1).update(
            allow_loopback_redirects=False
        )
        self.assertFalse(oauth.allowed_redirect_uri(LOOPBACK))
        self.assertEqual(self.register([LOOPBACK]).status_code, 400)

    def test_the_admin_form_rejects_unsafe_lines(self):
        for line in (
            "http://example.com/cb",
            "https://example.com/*",
            "https://example.com/cb#x",
            "https://example.com/cb?x=1",
            "https://user@example.com/cb",
            "javascript:alert(1)",
            "https://example.com/" + "a" * 500,
        ):
            settings = AgentPilotSettings.get()
            settings.allowed_redirect_uris = line
            with self.subTest(line=line[:40]), self.assertRaises(
                ValidationError
            ):
                settings.clean()

    def test_a_bad_line_saved_around_the_form_is_still_refused(self):
        AgentPilotSettings.objects.filter(pk=1).update(
            allowed_redirect_uris="http://evil.example/cb\nhttps://*.evil.example/x"
        )
        self.assertFalse(oauth.allowed_redirect_uri("http://evil.example/cb"))
        self.assertFalse(
            oauth.allowed_redirect_uri("https://*.evil.example/x")
        )

    def test_other_apps_never_get_admin_tools(self):
        self.redirect = CHATGPT
        admin = self.superuser()
        client_id = self.register([CHATGPT]).json()["client_id"]
        self.client.force_login(admin)
        params = self.authorize_params(client_id, scope="pilot admin")
        page = self.client.get(
            "/api/agent/oauth/authorize", params, HTTP_X_FORWARDED_FOR=IP
        )
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'name="admin"')
        client = oauth.AgentOAuthClient.objects.get(client_id=client_id)
        self.assertFalse(oauth.may_ask_for_admin(client))
        # even posting the admin box gets pilot tools only
        response = self.client.post(
            "/api/agent/oauth/authorize",
            {**params, "decision": "allow", "admin": "1"},
            HTTP_X_FORWARDED_FOR=IP,
        )
        self.assertEqual(response.status_code, 302)

    def test_consent_page_names_the_app_from_its_registration(self):
        user = self.member()
        client_id = self.register().json()["client_id"]
        self.client.force_login(user)
        page = self.client.get(
            "/api/agent/oauth/authorize",
            self.authorize_params(client_id),
            HTTP_X_FORWARDED_FOR=IP,
        )
        # The heading stays generic (the name is the app's own claim);
        # the registered name is shown as what it calls itself.
        self.assertContains(page, "Let an AI assistant act as")
        self.assertContains(page, "it calls itself “Claude”")


class IndustryToolsTest(AssistantsCase):
    def setUp(self):
        super().setUp()
        self.user = self.member()
        self.character(self.user, 7001)
        self.other_character = self.character(self.member("other"), 7002)
        self.raw = self.token(self.user)

    def result(self, name, args):
        reply = self.call_tool(self.raw, name, args).json()
        return reply.get("result"), reply.get("error")

    def test_refine_rate_for_an_own_character_runs(self):
        body = {
            "facility_key": "amamake",
            "refine_rate": 0.5,
            "refine_rate_source": "facility",
            "character_skills": None,
            "ore_yields": [],
        }
        with mock.patch(
            "agent_access.industry_tools.post_refine_rate",
            return_value=body,
        ) as view:
            result, _ = self.result("get_refine_rate", {"character_id": 7001})
        self.assertFalse(result["isError"])
        self.assertEqual(result["structuredContent"]["refine_rate"], 0.5)
        sent = view.call_args.args
        self.assertEqual(sent[0].auth, self.user)
        self.assertEqual(sent[1].character_id, 7001)

    def test_another_members_character_is_refused_like_an_unknown_tool(self):
        for name, args in (
            ("get_refine_rate", {"character_id": 7002}),
            (
                "plan_industry_job",
                {"product_type_id": 587, "character_id": 7002},
            ),
            ("get_refine_rate", {"character_id": 424242}),
        ):
            with mock.patch(
                "agent_access.industry_tools.post_refine_rate"
            ) as refine, mock.patch(
                "agent_access.industry_tools.post_plan"
            ) as plan:
                result, _ = self.result(name, args)
            self.assertTrue(result["isError"], name)
            self.assertEqual(
                result["content"][0]["text"], "Unknown character_id"
            )
            refine.assert_not_called()
            plan.assert_not_called()
        calls = AgentPilotCall.objects.filter(user=self.user, refused=True)
        self.assertEqual(calls.count(), 3)

    def test_refused_characters_count_toward_revoking(self):
        for _ in range(5):
            self.result("get_refine_rate", {"character_id": 7002})
        self.assertEqual(self.call(self.raw).status_code, 401)

    def test_plan_passes_the_site_payload_and_returns_its_result(self):
        with mock.patch(
            "agent_access.industry_tools.post_plan",
            return_value=(400, ErrorResponse(detail="Unknown facility")),
        ) as view:
            result, _ = self.result(
                "plan_industry_job",
                {"product_type_id": 587, "quantity": 3, "science_1": 4},
            )
        self.assertTrue(result["isError"])
        self.assertEqual(result["content"][0]["text"], "Unknown facility")
        payload = view.call_args.args[1]
        self.assertEqual((payload.product_type_id, payload.quantity), (587, 3))
        self.assertEqual(payload.invention_skills.science_1, 4)
        self.assertEqual(payload.facility_key, "amamake")

    def test_quote_facilities_and_system_use_the_site_functions(self):
        with mock.patch(
            "agent_access.industry_tools.get_invention_quote",
            return_value=(404, ErrorResponse(detail="Type 1 is not invented")),
        ) as quote:
            result, _ = self.result("quote_invention", {"type_id": 1})
        self.assertEqual(
            result["content"][0]["text"], "Type 1 is not invented"
        )
        self.assertEqual(quote.call_args.args[1], 1)

        with mock.patch(
            "agent_access.industry_tools.get_facilities", return_value=[]
        ):
            result, _ = self.result("list_industry_facilities", {})
        self.assertEqual(result["structuredContent"], {"facilities": []})

        with mock.patch(
            "agent_access.industry_tools.get_facility",
            return_value=(404, ErrorResponse(detail="Unknown facility 'x'")),
        ):
            result, _ = self.result(
                "list_industry_facilities", {"facility_key": "x"}
            )
        self.assertTrue(result["isError"])

        with mock.patch(
            "agent_access.industry_tools.get_system_industry",
            return_value=(502, ErrorResponse(detail="ESI down")),
        ):
            result, _ = self.result("get_system_industry", {"system_id": 5})
        self.assertEqual(result["content"][0]["text"], "ESI down")

    def test_the_real_planner_functions_answer_through_the_tools(self):
        result, _ = self.result(
            "plan_industry_job",
            {"product_type_id": 587, "facility_key": "nowhere"},
        )
        self.assertTrue(result["isError"])
        self.assertIn("Unknown facility", result["content"][0]["text"])
        result, _ = self.result(
            "list_industry_facilities", {"facility_key": "nowhere"}
        )
        self.assertIn("Unknown facility", result["content"][0]["text"])
        result, _ = self.result("get_refine_rate", {"facility_key": "nowhere"})
        self.assertIn("Unknown facility", result["content"][0]["text"])
        result, _ = self.result("list_industry_facilities", {})
        self.assertFalse(result["isError"])
        self.assertIn("facilities", result["structuredContent"])

    def test_arguments_are_validated_server_side(self):
        for name, args in (
            ("plan_industry_job", {"product_type_id": "587"}),
            ("plan_industry_job", {"product_type_id": True}),
            ("plan_industry_job", {"product_type_id": 587, "quantity": 0}),
            (
                "plan_industry_job",
                {"product_type_id": 587, "quantity": 10**12},
            ),
            ("plan_industry_job", {"product_type_id": 587, "science_1": 6}),
            (
                "plan_industry_job",
                {"product_type_id": 587, "blueprint_source": "x"},
            ),
            (
                "plan_industry_job",
                {"product_type_id": 587, "blueprint_me": float("nan")},
            ),
            (
                "plan_industry_job",
                {"product_type_id": 587, "stock_paste": "x" * 20001},
            ),
            (
                "plan_industry_job",
                {"product_type_id": 587, "exclude_type_ids": [1]},
            ),
            ("plan_industry_job", {}),
            ("get_system_industry", {"system_id": 0}),
            ("get_refine_rate", {"facility_key": 5}),
        ):
            with mock.patch("agent_access.industry_tools.post_plan") as plan:
                reply = self.call_tool(self.raw, name, args).json()
            with self.subTest(name=name, args=str(args)[:60]):
                self.assertIn("error", reply)
                plan.assert_not_called()
        # argument mistakes don't count as probing
        self.assertEqual(self.call(self.raw).status_code, 200)

    def test_numbers_too_large_for_a_float_are_refused_not_a_server_error(
        self,
    ):
        for name, args in (
            ("plan_industry_job", {"product_type_id": 10**400}),
            (
                "plan_industry_job",
                {"product_type_id": 587, "quantity": -(10**400)},
            ),
            (
                "plan_industry_job",
                {"product_type_id": 587, "blueprint_me": 10**400},
            ),
            ("get_system_industry", {"system_id": 10**400}),
        ):
            with self.subTest(name=name, args=str(args)[:60]):
                response = self.call_tool(self.raw, name, args)
                self.assertEqual(response.status_code, 200)
                reply = response.json()
                self.assertTrue("error" in reply or reply["result"]["isError"])

    def test_tools_are_read_only(self):
        """The tool functions import no writer: planner reads only."""
        source = inspect.getsource(industry_tools)
        for word in (
            ".save(",
            ".create(",
            ".delete(",
            ".update(",
            "requests.",
        ):
            self.assertNotIn(word, source)
        for _, _, _, _, handler in industry_tools.TOOL_SPECS:
            self.assertTrue(callable(handler))
        for name in INDUSTRY_NAMES:
            ann = pilot.ALL_TOOLS[name].definition["annotations"]
            self.assertTrue(ann["readOnlyHint"])
            self.assertFalse(ann["destructiveHint"])

    def test_schema_dump_round_trips(self):
        data = RefineRateResponseSchema(
            facility_key="a",
            refine_rate=0.1,
            refine_rate_source="s",
        ).model_dump(mode="json")
        self.assertEqual(data["ore_yields"], [])
