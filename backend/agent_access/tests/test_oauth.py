"""Pilot sign-in (OAuth 2.1 for MCP): discovery, registration, the consent
flow, tokens, and everything that must refuse."""

from datetime import timedelta
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import Group
from django.test import Client
from django.utils import timezone

from agent_access import oauth, pilot
from agent_access.keys import assign_new_key, create_key, hash_key
from agent_access.models import (
    AgentAuthCode,
    AgentGrant,
    AgentKey,
    AgentOAuthClient,
    AgentPilotSettings,
    AgentToken,
)
from agent_access.tests.pilot_helpers import (
    INDUSTRY_TOOL_NAMES,
    IP,
    LOOPBACK,
    MCP,
    OTHER_IP,
    REDIRECT,
    PilotTestCase,
    challenge,
)
from groups.helpers.feature_access import can_use_feature, clear_feature_cache
from groups.models import PilotFeature


class DiscoveryTest(PilotTestCase):
    def test_no_token_gets_401_naming_the_metadata(self):
        response = self.client.post(
            MCP, data="{}", content_type="application/json"
        )
        self.assertEqual(response.status_code, 401)
        self.assertIn(
            f'resource_metadata="{oauth.resource_metadata_url()}"',
            response["WWW-Authenticate"],
        )
        self.assertNotIn("invalid_token", response["WWW-Authenticate"])

    def test_clients_are_only_told_to_ask_for_pilot(self):
        """MCP clients ask for the challenge's scope, or else every scope
        the metadata lists: neither may be admin."""
        response = self.client.post(
            MCP, data="{}", content_type="application/json"
        )
        self.assertIn('scope="pilot"', response["WWW-Authenticate"])
        for path in (
            "/.well-known/oauth-protected-resource/api/agent/mcp",
            "/.well-known/oauth-authorization-server",
        ):
            with self.subTest(path=path):
                document = self.client.get(path).json()
                self.assertEqual(document["scopes_supported"], ["pilot"])

    def test_bad_token_gets_401_invalid_token(self):
        response = self.call("mfp_not-a-real-token")
        self.assertEqual(response.status_code, 401)
        self.assertIn('error="invalid_token"', response["WWW-Authenticate"])

    def test_service_key_is_not_a_pilot_token(self):
        _, raw = create_key("service")
        self.assertEqual(self.call(raw).status_code, 401)

    def test_old_endpoints_still_hide_behind_404(self):
        response = self.client.post(
            "/api/agent/discord/mcp",
            data="{}",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)

    def test_metadata_documents(self):
        resource = self.client.get(
            "/.well-known/oauth-protected-resource/api/agent/mcp"
        ).json()
        self.assertEqual(resource["resource"], oauth.resource())
        self.assertEqual(resource["authorization_servers"], [oauth.issuer()])
        server = self.client.get(
            "/.well-known/oauth-authorization-server"
        ).json()
        self.assertEqual(server["code_challenge_methods_supported"], ["S256"])
        self.assertEqual(server["response_types_supported"], ["code"])
        self.assertEqual(
            server["token_endpoint_auth_methods_supported"], ["none"]
        )
        self.assertNotIn("implicit", server["grant_types_supported"])

    def test_switched_off_endpoint_refuses_everything(self):
        AgentPilotSettings.objects.filter(pk=1).update(enabled=False)
        self.assertEqual(self.call("mfp_x").status_code, 503)
        self.assertEqual(self.register().status_code, 503)


class RegistrationTest(PilotTestCase):
    def test_claude_and_loopback_redirects_register(self):
        response = self.register(
            [
                REDIRECT,
                "http://localhost:33418/callback",
                "http://127.0.0.1:9/cb",
            ]
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["token_endpoint_auth_method"], "none")

    def test_other_redirects_are_refused(self):
        for uri in (
            "https://claude.ai.evil.example/api/mcp/auth_callback",
            "https://claude.ai/api/mcp/auth_callback/../x",
            "https://evil.example/cb",
            "http://localhost.evil.example/cb",
            "http://user@localhost/cb",
            "https://localhost/cb",
            "javascript:alert(1)",
            "http://localhost/cb#frag",
            "http://localhost/cb?next=1",
        ):
            with self.subTest(uri=uri):
                self.assertEqual(self.register([uri]).status_code, 400)

    def test_confidential_clients_are_refused(self):
        response = self.client.post(
            "/api/agent/oauth/register",
            data='{"redirect_uris": ["%s"], "token_endpoint_auth_method": '
            '"client_secret_basic"}' % REDIRECT,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_registration_is_rate_limited_per_address(self):
        with mock.patch.object(oauth, "REGISTER_PER_HOUR", 2):
            self.assertEqual(self.register(ip="192.0.2.1").status_code, 201)
            self.assertEqual(self.register(ip="192.0.2.1").status_code, 201)
            self.assertEqual(self.register(ip="192.0.2.1").status_code, 429)


class AuthorizeTest(PilotTestCase):
    # Claude Code, the only connector that can be given admin tools.
    redirect = LOOPBACK

    def setUp(self):
        super().setUp()
        self.client_id = self.register().json()["client_id"]

    def authorize(self, **overrides):
        client_id = overrides.pop("client_id", self.client_id)
        return self.client.get(
            "/api/agent/oauth/authorize",
            self.authorize_params(client_id, **overrides),
            HTTP_X_FORWARDED_FOR=IP,
        )

    def test_without_a_session_goes_to_discord_login_and_back(self):
        response = self.authorize()
        self.assertEqual(response.status_code, 302)
        location = urlsplit(response["Location"])
        self.assertEqual(location.path, "/oauth2/login/")
        next_url = parse_qs(location.query)["next"][0]
        self.assertTrue(next_url.startswith("/api/agent/oauth/authorize?"))
        # The query survives the round trip intact.
        back = parse_qs(urlsplit(next_url).query)
        self.assertEqual(back["client_id"], [self.client_id])
        self.assertEqual(back["state"], ["xyz"])
        self.assertEqual(back["code_challenge"], [challenge()])

    def test_consent_page_names_the_redirect_host_and_cannot_be_framed(self):
        self.client.force_login(self.member())
        response = self.authorize()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "127.0.0.1:33418")
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertIn(
            "frame-ancestors 'none'", response["Content-Security-Policy"]
        )

    def test_unknown_client_or_redirect_is_shown_not_redirected(self):
        self.client.force_login(self.member())
        for overrides in (
            {"client_id": "nope"},
            {"redirect_uri": "https://evil.example/cb"},
            {"redirect_uri": "http://localhost:1234/cb"},  # not registered
        ):
            with self.subTest(**overrides):
                response = self.authorize(**overrides)
                self.assertEqual(response.status_code, 400)
                self.assertFalse(response.has_header("Location"))

    def test_bad_requests_go_back_to_the_client_with_an_error(self):
        self.client.force_login(self.member())
        for overrides in (
            {"code_challenge_method": "plain"},
            {"code_challenge_method": None},
            {"code_challenge": "short"},
            {"resource": "https://evil.example/mcp"},
            {"resource": None},
            {"response_type": "token"},
            {"scope": "pilot everything"},
            {"state": None},
        ):
            with self.subTest(**overrides):
                response = self.authorize(**overrides)
                self.assertEqual(response.status_code, 302)
                query = parse_qs(urlsplit(response["Location"]).query)
                self.assertIn("error", query)
                self.assertNotIn("code", query)

    def test_pilots_without_the_feature_are_refused(self):
        member = self.member("onleave")
        self.set_status(member, "on_leave")
        for user in (self.guest(), member):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.authorize()
                query = parse_qs(urlsplit(response["Location"]).query)
                self.assertEqual(query["error"], ["access_denied"])

    def test_inactive_account_is_refused(self):
        user = self.member()
        self.client.force_login(user)
        user.is_active = False
        user.save()
        response = self.authorize()
        self.assertNotEqual(response.status_code, 200)

    def test_deny_sends_access_denied(self):
        self.client.force_login(self.member())
        response = self.client.post(
            "/api/agent/oauth/authorize",
            {**self.authorize_params(self.client_id), "decision": "deny"},
        )
        query = parse_qs(urlsplit(response["Location"]).query)
        self.assertEqual(query["error"], ["access_denied"])
        self.assertFalse(AgentAuthCode.objects.exists())

    def assert_signs_in_without_admin(self, response):
        """The pilot gets the plain consent page, and Allow issues a code
        for pilot tools only."""
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'name="admin"')
        params = self.authorize_params(self.client_id, scope="pilot admin")
        allowed = self.client.post(
            "/api/agent/oauth/authorize",
            {**params, "decision": "allow", "admin": "1"},
        )
        code = parse_qs(urlsplit(allowed["Location"]).query)["code"][0]
        stored = AgentAuthCode.objects.get(code_hash=hash_key(code))
        self.assertEqual(stored.scope, "pilot")

    def test_admin_scope_is_dropped_for_members(self):
        """Clients may ask everyone for admin: members sign in with pilot
        tools instead of being refused."""
        self.client.force_login(self.member())
        response = self.authorize(scope="pilot admin")
        self.assert_signs_in_without_admin(response)

    def age_session_login(self, minutes):
        session = self.client.session
        session[oauth.SESSION_LOGIN_AT] = (
            timezone.now() - timedelta(minutes=minutes)
        ).timestamp()
        session.save()

    def test_admin_scope_needs_a_fresh_login_of_this_session(self):
        admin = self.superuser()
        self.client.force_login(admin)
        self.age_session_login(6)
        # The account logging in somewhere else doesn't make this old
        # session fresh (a stolen session must not ride on it).
        type(admin).objects.filter(pk=admin.pk).update(
            last_login=timezone.now()
        )
        response = self.authorize(scope="pilot admin")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith("/oauth2/login/"))
        # No logout on a GET: a cross-site link can't sign anyone out.
        self.assertIn("_auth_user_id", self.client.session)

    def test_stale_admin_allow_click_comes_back_to_the_consent_page(self):
        """Allow clicked after the 5 minutes: the login must return to this
        request, not to an empty one ("Unknown client")."""
        self.client.force_login(self.superuser())
        self.age_session_login(6)
        params = self.authorize_params(self.client_id, scope="pilot admin")
        response = self.client.post(
            "/api/agent/oauth/authorize",
            {**params, "decision": "allow", "admin": "1"},
        )
        self.assertEqual(response.status_code, 302)
        login = urlsplit(response["Location"])
        self.assertEqual(login.path, "/oauth2/login/")
        next_url = parse_qs(login.query)["next"][0]
        back = parse_qs(urlsplit(next_url).query)
        self.assertEqual(back["client_id"], [self.client_id])
        self.assertEqual(back["scope"], ["pilot admin"])
        self.assertNotIn("decision", back)

    def test_superuser_chooses_admin_on_the_consent_page(self):
        """A client asking for pilot only (what it's told to) still lets a
        superuser tick admin; leaving it unticked signs in without admin."""
        self.client.force_login(self.superuser())
        page = self.authorize(scope="pilot")
        self.assertContains(page, 'name="admin"')
        params = self.authorize_params(self.client_id, scope="pilot")
        for ticked, scope in ((False, "pilot"), (True, "pilot admin")):
            with self.subTest(ticked=ticked):
                data = {**params, "decision": "allow"}
                if ticked:
                    data["admin"] = "1"
                allowed = self.client.post("/api/agent/oauth/authorize", data)
                code = parse_qs(urlsplit(allowed["Location"]).query)["code"][0]
                stored = AgentAuthCode.objects.get(code_hash=hash_key(code))
                self.assertEqual(stored.scope, scope)

    def test_admin_in_the_link_is_not_ticked_and_unticking_drops_it(self):
        """The box starts unticked whatever the link asks for, and a hidden
        scope from the link never grants admin when the box is left out."""
        self.client.force_login(self.superuser())
        page = self.authorize(scope="pilot admin")
        self.assertContains(page, 'name="admin"')
        self.assertNotContains(page, "checked")
        self.assertNotContains(page, 'value="pilot admin"')
        params = self.authorize_params(self.client_id, scope="pilot admin")
        allowed = self.client.post(
            "/api/agent/oauth/authorize", {**params, "decision": "allow"}
        )
        code = parse_qs(urlsplit(allowed["Location"]).query)["code"][0]
        stored = AgentAuthCode.objects.get(code_hash=hash_key(code))
        self.assertEqual(stored.scope, "pilot")

    def test_fresh_session_gets_the_admin_consent_page(self):
        self.client.force_login(self.superuser())
        self.assertEqual(self.authorize(scope="pilot admin").status_code, 200)

    def test_admin_scope_dropped_for_a_wired_non_superuser(self):
        """Wiring agent.mcp.admin to a group in the admin, or changing its
        scope, never gives a non-superuser admin tools."""
        user = self.member()
        group = Group.objects.create(name="Sneaky")
        user.groups.add(group)
        feature = PilotFeature.objects.get(code=oauth.ADMIN_FEATURE)
        feature.auth_groups.set([group])
        clear_feature_cache()
        self.assertTrue(can_use_feature(user, oauth.ADMIN_FEATURE))
        self.client.force_login(user)
        self.assertFalse(oauth.may_use_admin(user))
        self.assert_signs_in_without_admin(self.authorize(scope="pilot admin"))

    def test_admin_scope_refused_for_an_old_connector(self):
        AgentOAuthClient.objects.filter(client_id=self.client_id).update(
            created_at=timezone.now() - timedelta(minutes=11)
        )
        self.client.force_login(self.superuser())
        response = self.authorize(scope="pilot admin")
        query = parse_qs(urlsplit(response["Location"]).query)
        self.assertEqual(query["error"], ["access_denied"])

    def test_consent_post_passes_csrf_over_https(self):
        """The page's referrer policy must let the browser send the Referer
        Django's CSRF check needs over HTTPS."""
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.member())
        params = self.authorize_params(self.client_id)
        page = browser.get("/api/agent/oauth/authorize", params, secure=True)
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, "no-referrer")
        token = page.context["csrf_token"]
        response = browser.post(
            "/api/agent/oauth/authorize",
            {**params, "decision": "allow", "csrfmiddlewaretoken": str(token)},
            secure=True,
            HTTP_REFERER="https://testserver/api/agent/oauth/authorize",
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("code=", response["Location"])

    def test_admin_scope_dropped_while_switched_off(self):
        AgentPilotSettings.objects.filter(pk=1).update(admin_enabled=False)
        self.client.force_login(self.superuser())
        self.assert_signs_in_without_admin(self.authorize(scope="pilot admin"))


class ClaudeAiAdminTest(PilotTestCase):
    """A superuser gets admin tools from claude.ai as from Claude Code, so
    cloud sessions have every tool. Admin still needs a fresh Discord login
    and a connector added just now (`AuthorizeTest`)."""

    def setUp(self):
        super().setUp()
        self.client_id = self.register([REDIRECT]).json()["client_id"]

    def test_loopback_callbacks_are_the_pilots_own_machine(self):
        for uri in (
            LOOPBACK,
            "http://localhost:8123/callback",
            "http://[::1]:8123/callback",
            "http://LOCALHOST:8123/callback",
            "http://127.0.0.1/callback",
        ):
            with self.subTest(uri=uri):
                self.assertTrue(oauth.is_loopback_redirect(uri))
        for uri in (
            REDIRECT,
            "https://claude.com/api/mcp/auth_callback",
            "https://127.0.0.1:8123/callback",
            "http://127.0.0.1.example.com/callback",
            "http://user@127.0.0.1:8123/callback",
            "http://127.0.0.1:8123/callback?to=claude.ai",
            "http://127.0.0.1:8123/callback#claude.ai",
            None,
        ):
            with self.subTest(uri=uri):
                self.assertFalse(oauth.is_loopback_redirect(uri))

    def sign_in_on_claude_ai(self, user):
        params = self.authorize_params(
            self.client_id, scope="pilot", redirect_uri=REDIRECT
        )
        self.client.force_login(user)
        page = self.client.get("/api/agent/oauth/authorize", params)
        allowed = self.client.post(
            "/api/agent/oauth/authorize",
            {**params, "decision": "allow", "admin": "1"},
        )
        code = parse_qs(urlsplit(allowed["Location"]).query)["code"][0]
        self.client.logout()
        tokens = self.exchange(self.client_id, code, redirect_uri=REDIRECT)
        return page, tokens

    def test_claude_ai_sign_in_offers_and_grants_admin(self):
        page, tokens = self.sign_in_on_claude_ai(self.superuser())
        self.assertContains(page, "claude.ai")
        self.assertContains(page, 'name="admin"')
        self.assertEqual(tokens.status_code, 200, tokens.content)
        grant = AgentGrant.objects.get()
        self.assertTrue(grant.is_admin)
        self.assertTrue(AgentKey.objects.filter(grant=grant).exists())
        admin_tools = {t.name for t in pilot.ADMIN_TOOLS}
        names = self.tool_names(tokens.json()["access_token"])
        self.assertLessEqual(admin_tools, names)
        self.assertIn("send_message", names)

    def test_claude_ai_admin_sign_in_may_change_address(self):
        """claude.ai's servers make the calls, from changing addresses."""
        _, tokens = self.sign_in_on_claude_ai(self.superuser())
        token = tokens.json()["access_token"]
        self.assertTrue(AgentGrant.objects.get().is_admin)
        self.assertEqual(self.call(token, ip=OTHER_IP).status_code, 200)
        self.assertIsNone(AgentGrant.objects.get().revoked_at)

    def test_member_on_claude_ai_still_gets_no_admin(self):
        page, _ = self.sign_in_on_claude_ai(self.member())
        self.assertNotContains(page, 'name="admin"')
        self.assertEqual(AgentGrant.objects.get().scope, "pilot")
        self.assertFalse(AgentKey.objects.filter(grant__isnull=False).exists())


class TokenTest(PilotTestCase):
    def test_full_sign_in_and_a_call(self):
        tokens = self.sign_in(self.member())
        self.assertTrue(tokens["access_token"].startswith("mfp_"))
        self.assertEqual(tokens["expires_in"], 15 * 60)
        self.assertEqual(
            self.tool_names(tokens["access_token"]),
            {"whoami", *INDUSTRY_TOOL_NAMES},
        )
        self.notify.assert_called_once()
        self.assertEqual(self.notify.call_args.args[1], "agent.sign_in")

    def test_tokens_are_stored_only_as_hashes(self):
        tokens = self.sign_in(self.member())
        stored = list(AgentToken.objects.values_list("token_hash", flat=True))
        self.assertNotIn(tokens["access_token"], stored)
        self.assertNotIn(tokens["refresh_token"], stored)
        self.assertIn(hash_key(tokens["access_token"]), stored)

    def test_code_works_once_and_reuse_revokes_the_grant(self):
        client_id, code = self.get_code(self.member())
        self.assertEqual(self.exchange(client_id, code).status_code, 200)
        again = self.exchange(client_id, code)
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.json()["error"], "invalid_grant")
        self.assertIsNotNone(AgentGrant.objects.get().revoked_at)

    def test_expired_code_is_refused(self):
        client_id, code = self.get_code(self.member())
        AgentAuthCode.objects.update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        self.assertEqual(self.exchange(client_id, code).status_code, 400)

    def test_wrong_verifier_redirect_resource_or_client_is_refused(self):
        user = self.member()
        cases = (
            {"code_verifier": "w" * 50},
            {"code_verifier": None},
            {"redirect_uri": "http://localhost:1/cb"},
            {"resource": "https://evil.example/mcp"},
        )
        for overrides in cases:
            with self.subTest(**overrides):
                client_id, code = self.get_code(user)
                response = self.exchange(client_id, code, **overrides)
                self.assertEqual(response.status_code, 400)
                self.assertNotIn("access_token", response.json())
        other = self.register().json()["client_id"]
        client_id, code = self.get_code(user)
        self.assertEqual(self.exchange(other, code).status_code, 400)

    def test_refresh_rotates_and_reuse_revokes(self):
        tokens = self.sign_in(self.member())
        data = {
            "grant_type": "refresh_token",
            "client_id": tokens["client_id"],
            "refresh_token": tokens["refresh_token"],
        }
        first = self.client.post(
            "/api/agent/oauth/token", data, HTTP_X_FORWARDED_FOR=IP
        )
        self.assertEqual(first.status_code, 200)
        self.assertNotEqual(
            first.json()["refresh_token"], tokens["refresh_token"]
        )
        # The old refresh token again: someone copied it. End the sign-in.
        again = self.client.post(
            "/api/agent/oauth/token", data, HTTP_X_FORWARDED_FOR=IP
        )
        self.assertEqual(again.status_code, 400)
        self.assertIsNotNone(AgentGrant.objects.get().revoked_at)
        self.assertEqual(
            self.call(first.json()["access_token"]).status_code, 401
        )

    def test_refresh_spent_meanwhile_ends_the_sign_in(self):
        tokens = self.sign_in(self.member())

        def spend(*_args):
            # Another request uses the token after this one has read it.
            AgentToken.objects.filter(kind=AgentToken.REFRESH).update(
                used_at=timezone.now()
            )
            return ""

        with mock.patch("agent_access.oauth.grant_problem", side_effect=spend):
            response = self.client.post(
                "/api/agent/oauth/token",
                {
                    "grant_type": "refresh_token",
                    "client_id": tokens["client_id"],
                    "refresh_token": tokens["refresh_token"],
                },
                HTTP_X_FORWARDED_FOR=IP,
            )
        self.assertEqual(response.status_code, 400)
        self.assertIsNotNone(AgentGrant.objects.get().revoked_at)

    def test_expired_access_token_is_refused(self):
        tokens = self.sign_in(self.member())
        AgentToken.objects.filter(kind=AgentToken.ACCESS).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        self.assertEqual(self.call(tokens["access_token"]).status_code, 401)

    def test_revoke_ends_the_grant(self):
        tokens = self.sign_in(self.member())
        self.client.post(
            "/api/agent/oauth/revoke", {"token": tokens["refresh_token"]}
        )
        self.assertEqual(self.call(tokens["access_token"]).status_code, 401)

    def test_origin_header_is_refused_after_authentication(self):
        tokens = self.sign_in(self.member())
        response = self.call(
            tokens["access_token"], HTTP_ORIGIN="https://evil.example"
        )
        self.assertEqual(response.status_code, 403)


class RightsChangeTest(PilotTestCase):
    """Rights come from the account as it is now, on every call."""

    def test_going_on_leave_ends_the_sign_in(self):
        user = self.member()
        tokens = self.sign_in(user)
        self.set_status(user, "on_leave")
        self.assertEqual(self.call(tokens["access_token"]).status_code, 401)
        self.assertIn(
            "no longer allowed", AgentGrant.objects.get().revoke_reason
        )

    def test_deactivated_account_ends_the_sign_in(self):
        user = self.member()
        tokens = self.sign_in(user)
        user.is_active = False
        user.save()
        self.assertEqual(self.call(tokens["access_token"]).status_code, 401)

    def test_refresh_refused_after_losing_the_feature(self):
        user = self.member()
        tokens = self.sign_in(user)
        self.set_status(user, "alumni")
        response = self.client.post(
            "/api/agent/oauth/token",
            {
                "grant_type": "refresh_token",
                "client_id": tokens["client_id"],
                "refresh_token": tokens["refresh_token"],
            },
            HTTP_X_FORWARDED_FOR=IP,
        )
        self.assertEqual(response.status_code, 400)


class AdminSignInTest(PilotTestCase):
    def test_admin_grant_gets_admin_tools_and_its_own_key(self):
        tokens = self.sign_in(self.superuser(), scope="pilot admin")
        names = self.tool_names(tokens["access_token"])
        self.assertIn("send_message", names)
        self.assertIn("esi_get", names)
        self.assertIn("list_new", names)
        grant = AgentGrant.objects.get()
        # As long as any sign-in, ending when the sign-in does.
        self.assertGreater(
            grant.expires_at, timezone.now() + timedelta(days=29)
        )
        self.assertLessEqual(
            grant.expires_at, timezone.now() + timedelta(days=30)
        )
        key = AgentKey.objects.get(grant=grant)
        self.assertTrue(key.esi_all_characters)

    def test_admin_key_cannot_be_used_on_the_service_endpoints(self):
        self.sign_in(self.superuser(), scope="pilot admin")
        key = AgentKey.objects.get(grant__isnull=False)
        # Even if its secret were known, a sign-in's key is refused there.
        raw = assign_new_key(key)
        key.save()
        response = self.client.post(
            "/api/agent/discord/mcp",
            data="{}",
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {raw}",
        )
        self.assertEqual(response.status_code, 404)

    def test_superuser_without_admin_scope_gets_no_admin_tools(self):
        tokens = self.sign_in(self.superuser())
        admin_tools = {t.name for t in pilot.ADMIN_TOOLS}
        names = self.tool_names(tokens["access_token"])
        self.assertEqual(names & admin_tools, set())
        self.assertFalse(AgentKey.objects.filter(grant__isnull=False).exists())

    def test_admin_token_from_another_address_is_revoked(self):
        tokens = self.sign_in(self.superuser(), scope="pilot admin")
        response = self.call(tokens["access_token"], ip=OTHER_IP)
        self.assertEqual(response.status_code, 401)
        grant = AgentGrant.objects.get()
        self.assertIsNotNone(grant.revoked_at)
        self.assertIsNotNone(AgentKey.objects.get(grant=grant).revoked_at)

    def test_member_token_may_move_between_addresses(self):
        tokens = self.sign_in(self.member())
        self.assertEqual(
            self.call(tokens["access_token"], ip=OTHER_IP).status_code, 200
        )

    def test_switching_admin_off_ends_admin_grants(self):
        tokens = self.sign_in(self.superuser(), scope="pilot admin")
        AgentPilotSettings.objects.filter(pk=1).update(admin_enabled=False)
        self.assertEqual(self.call(tokens["access_token"]).status_code, 401)

    def test_deleting_a_sign_in_deletes_its_admin_key(self):
        self.sign_in(self.superuser(), scope="pilot admin")
        AgentGrant.objects.all().delete()
        self.assertFalse(AgentKey.objects.exists())

    def test_superuser_losing_superuser_ends_the_admin_sign_in(self):
        admin = self.superuser()
        tokens = self.sign_in(admin, scope="pilot admin")
        admin.is_superuser = False
        admin.save()
        self.assertEqual(self.call(tokens["access_token"]).status_code, 401)

    def test_revoke_admin_grants_helper(self):
        self.sign_in(self.superuser(), scope="pilot admin")
        self.sign_in(self.member())
        self.assertEqual(oauth.revoke_admin_grants("test"), 1)
        self.assertEqual(
            AgentGrant.objects.filter(revoked_at__isnull=True).count(), 1
        )

    def test_admin_grant_ends_after_a_day(self):
        tokens = self.sign_in(self.superuser(), scope="pilot admin")
        AgentGrant.objects.update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        self.assertEqual(self.call(tokens["access_token"]).status_code, 401)


class CleanUpTest(PilotTestCase):
    def test_clean_up_removes_dead_rows(self):
        self.sign_in(self.member())
        AgentOAuthClient.objects.create(client_id="abandoned")
        AgentOAuthClient.objects.filter(client_id="abandoned").update(
            created_at=timezone.now() - timedelta(days=2)
        )
        AgentToken.objects.update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        result = oauth.clean_up()
        self.assertEqual(AgentToken.objects.count(), 0)
        self.assertFalse(
            AgentOAuthClient.objects.filter(client_id="abandoned").exists()
        )
        self.assertEqual(AgentOAuthClient.objects.count(), 1)
        self.assertEqual(result["tokens"], 2)
