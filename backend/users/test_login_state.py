from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from users.oauth_state import valid_client_state

PROFILE = {
    "id": 1000501,
    "username": "state_user",
    "discriminator": "0",
    "avatar": "abc",
}


@override_settings(FAKE_LOGIN_USER_ID=None)
class SiteLoginStateTests(TestCase):
    def setUp(self):
        super().setUp()
        self.redirect_url = "https://my.minmatar.org/auth/login"

    def begin(self, **extra):
        response = self.client.get(
            "/api/users/login", {"redirect_url": self.redirect_url, **extra}
        )
        query = parse_qs(urlsplit(response.url).query)
        return query["state"][0]

    def callback(self, state=None):
        params = "code=1" + (f"&state={state}" if state else "")
        with patch("users.router.discord") as discord_mock:
            discord_mock.complete_oauth_login.return_value = PROFILE
            response = self.client.get(f"/api/users/callback?{params}")
        return response, discord_mock

    def test_discord_gets_a_random_state_per_sign_in(self):
        self.assertNotEqual(self.begin(), self.begin())

    def test_matching_state_signs_in(self):
        response, _ = self.callback(self.begin())
        self.assertIn("/auth/login?token=", response.url)

    def test_code_without_state_is_refused_before_any_exchange(self):
        self.begin()
        response, discord_mock = self.callback()
        self.assertIn("error=LOGIN_STATE", response.url)
        self.assertNotIn("token=", response.url)
        discord_mock.complete_oauth_login.assert_not_called()

    def test_code_with_another_browsers_state_is_refused(self):
        self.begin()
        response, discord_mock = self.callback("state-from-another-browser")
        self.assertIn("error=LOGIN_STATE", response.url)
        discord_mock.complete_oauth_login.assert_not_called()

    def test_code_with_no_sign_in_started_is_refused(self):
        response, _ = self.callback("anything-at-all-1234")
        self.assertIn("error=LOGIN_STATE", response.url)

    def test_a_state_works_once(self):
        state = self.begin()
        self.callback(state)
        response, _ = self.callback(state)
        self.assertIn("error=LOGIN_STATE", response.url)

    def test_client_state_comes_back_next_to_the_token(self):
        client_state = "a" * 32
        state = self.begin(state=client_state)
        response, _ = self.callback(state)
        self.assertTrue(response.url.endswith(f"&state={client_state}"))

    def test_no_client_state_means_none_is_added(self):
        response, _ = self.callback(self.begin())
        self.assertNotIn("&state=", response.url)

    def test_bad_client_state_is_dropped(self):
        state = self.begin(state="x y&token=1")
        response, _ = self.callback(state)
        self.assertNotIn("&state=", response.url)

    def test_client_state_is_not_reused_by_a_later_sign_in(self):
        self.begin(state="b" * 32)
        response, _ = self.callback(self.begin())
        self.assertNotIn("&state=", response.url)

    def test_valid_client_state_shape(self):
        self.assertEqual(valid_client_state("a" * 16), "a" * 16)
        self.assertIsNone(valid_client_state("short"))
        self.assertIsNone(valid_client_state("a" * 129))
        self.assertIsNone(valid_client_state(None))


@override_settings(FAKE_LOGIN_USER_ID=None)
class BackendLoginStateTests(TestCase):
    def test_admin_login_checks_state(self):
        response = self.client.get("/oauth2/login/")
        state = parse_qs(urlsplit(response.url).query)["state"][0]
        with patch("discord.views.discord") as discord_mock:
            discord_mock.complete_oauth_login.return_value = PROFILE
            mismatched = self.client.get(
                "/oauth2/login/redirect", {"code": "1", "state": "nope"}
            )
            self.assertIn("error=LOGIN_STATE", mismatched.url)
            discord_mock.complete_oauth_login.assert_not_called()
            self.client.get("/oauth2/login/")
            fresh = parse_qs(
                urlsplit(self.client.get("/oauth2/login/").url).query
            )["state"][0]
            self.assertNotEqual(state, fresh)
            ok = self.client.get(
                "/oauth2/login/redirect", {"code": "1", "state": fresh}
            )
        self.assertEqual(ok.status_code, 302)
        self.assertNotIn("error=", ok.url)
        self.assertIn("_auth_user_id", self.client.session)


class FakeLoginStateTests(TestCase):
    """Local development signs in without Discord and still returns the state."""

    def test_fake_login_hands_the_state_back(self):

        user = User.objects.create(username="fake-dev")
        with override_settings(DEBUG=True, FAKE_LOGIN_USER_ID=str(user.id)):
            response = self.client.get(
                "/api/users/login",
                {
                    "redirect_url": "https://my.minmatar.org/auth/login",
                    "state": "c" * 32,
                },
            )
        self.assertIn("/auth/login?token=", response.url)
        self.assertTrue(response.url.endswith("&state=" + "c" * 32))
