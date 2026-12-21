"""One-time connect codes: no session token in connect URLs, and a code
starts a connect only in the browser it was minted for."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client

from app.test import TestCase
from app.testing import auth_headers
from users import connect_codes

NONCE = "n" * 40
CONNECT = "/api/reddit/connect"
RETURN = "https://my.minmatar.org/alliance/corporations/"


class ConnectCodeTests(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.client = Client()

    def mint(self, user=None, nonce=NONCE):
        response = self.client.post(
            "/api/users/connect-codes",
            data={"nonce": nonce},
            content_type="application/json",
            **auth_headers(user or self.user),
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["expires_in"], 120)
        return response.json()["code"]

    def consume(self, code, nonce=NONCE):
        request = self.client.get("/").wsgi_request
        request.COOKIES[connect_codes.nonce_cookie()] = nonce
        return connect_codes.consume(request, code)

    def test_a_code_names_its_pilot_once(self):
        code = self.mint()
        self.assertEqual(self.consume(code), self.user)
        self.assertIsNone(self.consume(code))

    def test_another_browser_cannot_use_the_code(self):
        """A link carrying someone else's code links nothing: the victim's
        browser lacks the nonce cookie the code was minted with."""
        code = self.mint()
        self.assertIsNone(self.consume(code, nonce="x" * 40))

    def test_no_nonce_cookie_starts_nothing(self):
        code = self.mint()
        self.assertIsNone(self.consume(code, nonce=""))

    def test_a_code_lives_two_minutes(self):
        with patch.object(
            connect_codes.cache, "set", wraps=connect_codes.cache.set
        ) as cache_set:
            code = self.mint()
        self.assertEqual(cache_set.call_args.args[2], 120)
        cache.delete(connect_codes.KEY_PREFIX + code)  # what expiry does
        self.assertIsNone(self.consume(code))

    def test_a_deactivated_pilot_gets_nothing(self):
        code = self.mint()
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertIsNone(self.consume(code))

    def test_minting_needs_a_signed_in_pilot(self):
        response = self.client.post(
            "/api/users/connect-codes",
            data={"nonce": NONCE},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)

    def test_a_short_nonce_is_refused(self):
        response = self.client.post(
            "/api/users/connect-codes",
            data={"nonce": "short"},
            content_type="application/json",
            **auth_headers(self.user),
        )
        self.assertEqual(response.status_code, 422)

    def test_a_session_token_in_the_url_no_longer_starts_a_connect(self):
        response = self.client.get(
            CONNECT,
            {"redirect_url": RETURN, "token": self.token},
        )
        self.assertEqual(response.status_code, 401)

    def test_a_cache_outage_fails_the_connect_only(self):
        with patch.object(
            connect_codes.cache, "get", side_effect=ConnectionError
        ):
            self.assertIsNone(self.consume("anything"))

    def test_two_requests_racing_with_one_code_start_one_connect(self):
        code = self.mint()
        with patch.object(connect_codes.cache, "delete", return_value=False):
            self.assertIsNone(self.consume(code))

    def test_a_cache_outage_when_minting_says_try_again(self):
        with patch.object(
            connect_codes.cache, "set", side_effect=ConnectionError
        ):
            response = self.client.post(
                "/api/users/connect-codes",
                data={"nonce": NONCE},
                content_type="application/json",
                **auth_headers(self.user),
            )
        self.assertEqual(response.status_code, 503)

    def test_production_reads_only_the_secure_prefixed_cookie(self):
        """A plain-HTTP page can't set a __Secure- cookie, so an unprefixed
        connect_nonce planted on minmatar.org doesn't count."""
        code = self.mint()
        request = self.client.get("/").wsgi_request
        request.COOKIES["connect_nonce"] = NONCE
        with self.settings(DEBUG=False):
            self.assertIsNone(connect_codes.consume(request, code))

    def test_local_development_uses_the_plain_cookie(self):
        with self.settings(DEBUG=True):
            self.assertEqual(connect_codes.nonce_cookie(), "connect_nonce")
