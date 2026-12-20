"""Personal access keys, the member's own assistants API, the redirect
allowlist and the industry tools of the pilot MCP."""

import inspect
import json
import logging
from unittest import mock

from django.core.exceptions import ValidationError
from django.utils import timezone

from agent_access import industry_tools, member_keys, oauth, pilot
from agent_access.models import (
    AgentGrant,
    AgentMemberKey,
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


class KeyCase(PilotTestCase):
    def new_key(self, user, name="Gemini", **extra):
        key, raw = member_keys.create_key(user, name, extra.get("days"))
        return key, raw

    def api(self, user, method, path, body=None):
        self.client.logout()
        kwargs = dict(auth_headers(user))
        if body is not None:
            kwargs["data"] = json.dumps(body)
            kwargs["content_type"] = "application/json"
        return getattr(self.client, method)(f"/api/assistants{path}", **kwargs)


class MemberKeyMcpTest(KeyCase):
    def test_key_signs_in_and_lists_member_tools_only(self):
        user = self.member()
        _, raw = self.new_key(user)
        self.assertTrue(raw.startswith("mfk_"))
        self.assertEqual(self.tool_names(raw), {"whoami", *INDUSTRY_NAMES})

    def test_only_the_hash_is_stored(self):
        key, raw = self.new_key(self.member())
        self.assertNotIn(raw, (key.key_hash, key.key_prefix))
        self.assertEqual(len(key.key_prefix), 8)
        self.assertNotIn(
            raw, json.dumps(list(AgentMemberKey.objects.values()), default=str)
        )

    def test_whoami_shows_only_pilot_scope(self):
        user = self.member()
        self.character(user, 9001)
        _, raw = self.new_key(user)
        out = self.call_tool(raw, "whoami").json()["result"]
        data = out["structuredContent"]
        self.assertEqual(data["scopes"], ["pilot"])
        self.assertEqual(
            [c["character_id"] for c in data["characters"]], [9001]
        )

    def test_revoked_and_expired_keys_are_refused(self):
        user = self.member()
        key, raw = self.new_key(user)
        member_keys.revoke_key(key, "test")
        self.assertEqual(self.call(raw).status_code, 401)
        key2, raw2 = self.new_key(user, "two")
        AgentMemberKey.objects.filter(pk=key2.pk).update(
            expires_at=timezone.now() - timezone.timedelta(seconds=1)
        )
        self.assertEqual(self.call(raw2).status_code, 401)

    def test_unknown_key_is_refused(self):
        self.assertEqual(self.call("mfk_" + "x" * 43).status_code, 401)
        self.assertEqual(self.call("mfk_").status_code, 401)

    def test_account_without_the_feature_or_inactive_is_refused(self):
        user = self.member()
        _, raw = self.new_key(user)
        self.set_status(user, "on_leave")
        self.assertEqual(self.call(raw).status_code, 401)

        other = self.member("other")
        _, raw2 = self.new_key(other)
        other.is_active = False
        other.save()
        self.assertEqual(self.call(raw2).status_code, 401)

    def test_switched_off_refuses_keys(self):
        _, raw = self.new_key(self.member())
        AgentPilotSettings.objects.filter(pk=1).update(enabled=False)
        self.assertEqual(self.call(raw).status_code, 503)

    def test_admin_tools_are_unreachable_from_a_key(self):
        """Even a superuser's key is a pilot principal."""
        admin = self.superuser()
        _, raw = self.new_key(admin)
        names = self.tool_names(raw)
        self.assertEqual(names & pilot.ADMIN_TOOLS_NAMES, set())
        for name in sorted(pilot.ADMIN_TOOLS_NAMES)[:3]:
            reply = self.call_tool(raw, name).json()
            self.assertIn("error", reply)
            self.assertEqual(reply["error"]["message"], f"Unknown tool {name}")
        self.assertTrue(
            AgentPilotCall.objects.filter(
                member_key__user=admin, refused=True
            ).exists()
        )

    def test_a_key_is_not_an_admin_key_on_the_service_endpoints(self):
        _, raw = self.new_key(self.member())
        for path in ("discord", "esi", "reddit", "media"):
            response = self.client.post(
                f"/api/agent/{path}/mcp",
                data="{}",
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {raw}",
            )
            self.assertEqual(response.status_code, 404)

    def test_key_never_appears_in_logs(self):
        with self.assertLogs(level=logging.DEBUG) as logs:
            logging.getLogger("agent_access").info("start")
            user = self.member()
            _, raw = self.new_key(user)
            self.call_tool(raw, "whoami")
            self.call("mfk_" + "z" * 43)
            self.call_tool(raw, "nothing_here")
            member_keys.revoke_all_for_user(user, "test")
        text = "\n".join(logs.output)
        self.assertNotIn(raw, text)
        self.assertNotIn(raw[4:], text)
        self.assertNotIn("z" * 43, text)

    def test_key_is_never_in_the_audit_rows(self):
        user = self.member()
        _, raw = self.new_key(user)
        self.call_tool(raw, "whoami")
        rows = json.dumps(list(AgentPilotCall.objects.values()), default=str)
        self.assertNotIn(raw, rows)
        call = AgentPilotCall.objects.get()
        self.assertIsNone(call.grant)
        self.assertEqual(call.user, user)

    def test_refusals_revoke_the_key(self):
        user = self.member()
        key, raw = self.new_key(user)
        for _ in range(5):
            self.call_tool(raw, "send_message")
        key.refresh_from_db()
        self.assertIsNotNone(key.revoked_at)
        self.assertEqual(self.call(raw).status_code, 401)

    def test_limits_are_per_pilot_and_per_key(self):
        AgentPilotSettings.objects.filter(pk=1).update(calls_per_minute=2)
        user = self.member()
        _, raw1 = self.new_key(user, "one")
        _, raw2 = self.new_key(user, "two")
        self.call_tool(raw1, "whoami")
        self.call_tool(raw2, "whoami")
        reply = self.call_tool(raw1, "whoami").json()["result"]
        self.assertTrue(reply["isError"])
        self.assertIn("Rate limit", reply["content"][0]["text"])
        # another member is unaffected
        _, raw3 = self.new_key(self.member("other"))
        reply = self.call_tool(raw3, "whoami").json()["result"]
        self.assertFalse(reply["isError"])

    def test_browser_requests_are_refused(self):
        _, raw = self.new_key(self.member())
        response = self.call(raw, HTTP_ORIGIN="https://evil.example")
        self.assertEqual(response.status_code, 403)


INDUSTRY_NAMES = set(INDUSTRY_TOOL_NAMES)


class MemberKeyModelTest(KeyCase):
    def test_at_most_five_active_keys(self):
        user = self.member()
        for i in range(5):
            self.new_key(user, f"k{i}")
        with self.assertRaises(member_keys.MemberKeyError):
            self.new_key(user, "sixth")
        # revoking frees a slot; another member has their own five
        member_keys.revoke_key(AgentMemberKey.objects.first(), "x")
        self.new_key(user, "sixth")
        self.new_key(self.member("other"), "k")

    def test_name_and_expiry_are_validated(self):
        user = self.member()
        for name in ("", "   ", "x" * 61):
            with self.assertRaises(member_keys.MemberKeyError):
                member_keys.create_key(user, name, None)
        with self.assertRaises(member_keys.MemberKeyError):
            member_keys.create_key(user, "ok", 7)
        key, _ = member_keys.create_key(user, "ok", 90)
        self.assertIsNotNone(key.expires_at)

    def test_a_guest_cannot_create_a_key(self):
        with self.assertRaises(member_keys.MemberKeyError):
            member_keys.create_key(self.guest(), "ok", None)


class AssistantsApiTest(KeyCase):
    def test_anonymous_is_refused(self):
        self.client.logout()
        for method, path in (
            ("get", ""),
            ("post", "/keys"),
            ("delete", "/keys/1"),
            ("delete", "/apps/1"),
            ("get", "/calls"),
        ):
            response = getattr(self.client, method)(f"/api/assistants{path}")
            self.assertEqual(response.status_code, 401, path)

    def test_create_shows_the_key_once_then_lists_it_without(self):
        user = self.member()
        response = self.api(user, "post", "/keys", {"name": "Gem"})
        self.assertEqual(response.status_code, 201, response.content)
        raw = response.json()["key"]
        self.assertTrue(raw.startswith("mfk_"))
        listing = self.api(user, "get", "")
        self.assertNotIn(raw, listing.content.decode())
        self.assertEqual(len(listing.json()["keys"]), 1)
        self.assertEqual(self.tool_names(raw), {"whoami", *INDUSTRY_NAMES})

    def test_create_validates_input(self):
        user = self.member()
        for body in (
            {"name": ""},
            {"name": "x" * 61},
            {"name": "ok", "expires_in_days": 7},
            {},
        ):
            response = self.api(user, "post", "/keys", body)
            self.assertIn(response.status_code, (400, 422), body)
        for i in range(5):
            self.assertEqual(
                self.api(user, "post", "/keys", {"name": f"k{i}"}).status_code,
                201,
            )
        self.assertEqual(
            self.api(user, "post", "/keys", {"name": "six"}).status_code, 400
        )

    def test_guest_cannot_create_but_can_list(self):
        guest = self.guest()
        self.assertEqual(
            self.api(guest, "post", "/keys", {"name": "x"}).status_code, 403
        )
        self.assertEqual(self.api(guest, "get", "").status_code, 200)

    def test_member_revokes_own_key_and_not_anothers(self):
        mine, other = self.member(), self.member("other")
        key, raw = self.new_key(mine)
        theirs, their_raw = self.new_key(other, "theirs")
        denied = self.api(other, "delete", f"/keys/{key.pk}")
        self.assertEqual(denied.status_code, 404)
        self.assertEqual(self.call(raw).status_code, 200)
        self.assertEqual(
            self.api(mine, "delete", f"/keys/{key.pk}").status_code, 200
        )
        self.assertEqual(self.call(raw).status_code, 401)
        self.assertEqual(self.call(their_raw).status_code, 200)
        theirs.refresh_from_db()
        self.assertIsNone(theirs.revoked_at)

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
            self.api(mine, "delete", f"/apps/{grant.pk}").status_code, 200
        )
        grant.refresh_from_db()
        self.assertIsNotNone(grant.revoked_at)
        self.assertEqual(self.api(mine, "get", "").json()["apps"], [])

    def test_others_apps_and_keys_are_not_listed(self):
        mine, other = self.member(), self.member("other")
        self.sign_in(other)
        self.new_key(other)
        data = self.api(mine, "get", "").json()
        self.assertEqual((data["apps"], data["keys"]), ([], []))

    def test_recent_calls_are_only_my_own_and_hide_arguments(self):
        mine, other = self.member(), self.member("other")
        _, raw = self.new_key(mine, "Laptop")
        _, raw_other = self.new_key(other, "Theirs")
        self.call_tool(raw, "whoami")
        self.call_tool(raw_other, "whoami")
        rows = self.api(mine, "get", "/calls").json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["tool"], "whoami")
        self.assertEqual(rows[0]["via"], "Key: Laptop")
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
        self.assertContains(page, "Let Claude act as")
        self.assertNotContains(page, "Let an AI assistant")


class IndustryToolsTest(KeyCase):
    def setUp(self):
        super().setUp()
        self.user = self.member()
        self.character(self.user, 7001)
        self.other_character = self.character(self.member("other"), 7002)
        _, self.raw = self.new_key(self.user)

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
