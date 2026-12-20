"""Text pilots write can't ping @everyone, and admin login stays on site."""

from unittest.mock import Mock, patch

from django.test import RequestFactory, SimpleTestCase, override_settings

from discord.client import (
    TEXT_ALLOWED_MENTIONS,
    DiscordClient,
    mention_only_roles,
)
from discord.views import discord_login, discord_login_redirect, safe_next_url


class PlainTextMentionsTestCase(SimpleTestCase):
    def _client(self):
        client = DiscordClient()
        client.post = Mock()
        return client

    def test_plain_text_message_cannot_ping_everyone(self):
        client = self._client()
        client.create_message(123, message="@everyone look at my post")

        payload = client.post.call_args.kwargs["json"]
        self.assertEqual("@everyone look at my post", payload["content"])
        self.assertEqual({"parse": ["users"]}, TEXT_ALLOWED_MENTIONS)
        self.assertEqual(TEXT_ALLOWED_MENTIONS, payload["allowed_mentions"])

    def test_text_cannot_ping_a_role(self):
        client = self._client()
        client.create_message(123, message="<@&99> <@5> hello")

        sent = client.post.call_args.kwargs["json"]
        self.assertNotIn("roles", sent["allowed_mentions"]["parse"])
        self.assertNotIn("everyone", sent["allowed_mentions"]["parse"])
        self.assertNotIn("roles", sent["allowed_mentions"])

    def test_payload_without_allowed_mentions_gets_the_safe_default(self):
        client = self._client()
        payload = {"content": "@everyone <@&99>"}
        client.create_message(123, payload=payload)

        sent = client.post.call_args.kwargs["json"]
        self.assertEqual(TEXT_ALLOWED_MENTIONS, sent["allowed_mentions"])
        self.assertNotIn("allowed_mentions", payload)  # caller's dict intact

    def test_edit_payload_without_allowed_mentions_gets_the_default(self):
        client = DiscordClient()
        client.patch = Mock()
        client.update_message(123, 456, payload={"content": "@here"})

        sent = client.patch.call_args.kwargs["json"]
        self.assertEqual(TEXT_ALLOWED_MENTIONS, sent["allowed_mentions"])

    def test_a_deliberate_role_ping_names_the_role(self):
        self.assertEqual(
            {"parse": ["users"], "roles": ["7", "9"]},
            mention_only_roles(9, 7, None),
        )
        self.assertEqual(
            {"parse": ["users"], "roles": []}, mention_only_roles()
        )

    def test_payload_keeps_its_own_allowed_mentions(self):
        client = self._client()
        payload = {
            "content": "@everyone",
            "allowed_mentions": {"parse": ["everyone"]},
        }
        client.create_message(123, payload=payload)

        sent = client.post.call_args.kwargs["json"]
        self.assertEqual({"parse": ["everyone"]}, sent["allowed_mentions"])

    def test_forum_thread_starter_cannot_ping_everyone_by_default(self):
        client = self._client()
        client.create_forum_thread(123, "Title", "@here hello")

        message = client.post.call_args.kwargs["json"]["message"]
        self.assertEqual(TEXT_ALLOWED_MENTIONS, message["allowed_mentions"])

    def test_forum_thread_takes_an_explicit_allowlist(self):
        client = self._client()
        allowed = {"parse": [], "users": ["1"], "roles": []}
        client.create_forum_thread(
            123, "Title", "hi", allowed_mentions=allowed
        )

        message = client.post.call_args.kwargs["json"]["message"]
        self.assertEqual(allowed, message["allowed_mentions"])

    def test_edited_plain_text_message_cannot_ping_everyone(self):
        client = DiscordClient()
        client.patch = Mock()
        client.update_message(123, 456, message="@everyone edited")

        payload = client.patch.call_args.kwargs["json"]
        self.assertEqual(TEXT_ALLOWED_MENTIONS, payload["allowed_mentions"])

    def test_forum_thread_empty_allowlist_pings_nobody(self):
        client = self._client()
        client.create_forum_thread(123, "Title", "hi", allowed_mentions={})

        message = client.post.call_args.kwargs["json"]["message"]
        self.assertEqual({}, message["allowed_mentions"])


class DiscordSecretNotLoggedTestCase(SimpleTestCase):
    @override_settings(DISCORD_CLIENT_SECRET="very-secret-value")
    def test_token_exchange_logs_no_secret_or_token(self):
        token_response = Mock(status_code=200)
        token_response.json.return_value = {"access_token": "user-token-value"}
        profile_response = Mock(status_code=200)
        profile_response.json.return_value = {"id": "1"}
        with (
            patch("discord.client._assert_discord_http_allowed"),
            patch("discord.client.requests.post", return_value=token_response),
            patch(
                "discord.client.requests.get", return_value=profile_response
            ),
            patch("discord.client.logger") as logger_mock,
        ):
            user, token = DiscordClient().exchange_code("code", "https://x/cb")

        self.assertEqual(({"id": "1"}, "user-token-value"), (user, token))
        for call in logger_mock.method_calls:
            self.assertNotIn("very-secret-value", repr(call))
            self.assertNotIn("user-token-value", repr(call))


@override_settings(ALLOWED_HOSTS=["api.minmatar.org"])
class AdminLoginNextTestCase(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def _request(self, path="/admin/login/", **params):
        request = self.factory.get(
            path, params, HTTP_HOST="api.minmatar.org", secure=True
        )
        request.session = {}
        return request

    def test_safe_next_url(self):
        request = self._request()
        self.assertEqual(
            "/admin/fleets/", safe_next_url(request, "/admin/fleets/")
        )
        self.assertEqual(
            "https://api.minmatar.org/admin/",
            safe_next_url(request, "https://api.minmatar.org/admin/"),
        )
        for url in (
            "https://evil.example/",
            "//evil.example/",
            "javascript:alert(1)",
            "http://api.minmatar.org/admin/",
            "",
            None,
        ):
            self.assertIsNone(safe_next_url(request, url), url)

    def test_login_does_not_store_off_site_next(self):
        request = self._request(next="https://evil.example/phish")
        with patch("discord.views.fake_login_user_id", return_value=None):
            response = discord_login(request)

        self.assertEqual(302, response.status_code)
        self.assertIsNone(request.session["next"])

    def test_login_keeps_on_site_next(self):
        request = self._request(next="/admin/fleets/")
        with patch("discord.views.fake_login_user_id", return_value=None):
            discord_login(request)

        self.assertEqual("/admin/fleets/", request.session["next"])

    def test_callback_ignores_off_site_next_in_session(self):
        request = self._request(
            path="/oauth2/login/redirect", code="c", state="st"
        )
        request.session["next"] = "https://evil.example/phish"
        request.session["oauth_state:backend_login"] = "st"
        with (
            patch("discord.views.discord") as discord_mock,
            patch("discord.views.make_user_objects"),
            patch("discord.views.login"),
        ):
            discord_mock.complete_oauth_login.return_value = {"id": 1}
            response = discord_login_redirect(request)

        self.assertEqual("/admin", response.url)
