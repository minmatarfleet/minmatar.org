"""Sign out everywhere: every token issued until then stops working."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import IntegrityError
from django.test import RequestFactory
from django.utils import timezone

from app.test import TestCase
from subscriptions.models import UserSubscription
from users.jwt_auth import encode_jwt
from users.models import UserSignOut
from voice.identity import VoiceAuth

ME = "/api/users/me/gates"


def token_issued(user, when) -> str:
    return encode_jwt({"user_id": user.pk, "iat": when})


class SignOutEverywhereTests(TestCase):
    def get(self, token):
        return self.client.get(ME, HTTP_AUTHORIZATION=f"Bearer {token}")

    def sign_out(self, token):
        return self.client.post(
            "/api/users/sign-out-everywhere",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

    def test_every_earlier_token_stops_working(self):
        hour_ago = token_issued(self.user, timezone.now() - timedelta(hours=1))
        current = token_issued(
            self.user, timezone.now() - timedelta(seconds=5)
        )
        self.assertEqual(self.get(hour_ago).status_code, 200)

        self.assertEqual(self.sign_out(current).status_code, 204)

        self.assertEqual(self.get(hour_ago).status_code, 401)
        self.assertEqual(self.get(current).status_code, 401)

    def test_signing_in_again_works(self):
        UserSignOut.objects.create(
            user=self.user,
            tokens_valid_after=timezone.now() - timedelta(minutes=1),
        )
        fresh = token_issued(self.user, timezone.now())
        self.assertEqual(self.get(fresh).status_code, 200)

    def test_a_token_without_an_issue_time_ends_too(self):
        no_iat = encode_jwt({"user_id": self.user.pk})
        self.assertEqual(self.get(no_iat).status_code, 200)
        UserSignOut.objects.create(
            user=self.user, tokens_valid_after=timezone.now()
        )
        self.assertEqual(self.get(no_iat).status_code, 401)

    def test_other_pilots_stay_signed_in(self):
        other = User.objects.create(username="other")
        theirs = token_issued(other, timezone.now() - timedelta(hours=1))
        self.sign_out(self.token)
        self.assertEqual(self.get(theirs).status_code, 200)

    def test_signing_out_again_moves_the_cutoff(self):
        UserSignOut.objects.create(
            user=self.user,
            tokens_valid_after=timezone.now() - timedelta(days=1),
        )
        current = token_issued(self.user, timezone.now() - timedelta(hours=1))
        self.assertEqual(self.sign_out(current).status_code, 204)
        self.assertEqual(self.get(current).status_code, 401)
        self.assertEqual(UserSignOut.objects.count(), 1)

    def test_signing_out_needs_a_valid_token(self):
        self.assertEqual(
            self.client.post("/api/users/sign-out-everywhere").status_code,
            401,
        )

    def test_voice_refuses_a_token_from_before(self):
        old = token_issued(self.user, timezone.now() - timedelta(hours=1))
        request = RequestFactory().get("/")
        self.assertEqual(VoiceAuth().authenticate(request, old), self.user)
        self.sign_out(old)
        self.assertIsNone(
            VoiceAuth().authenticate(RequestFactory().get("/"), old)
        )

    def test_push_notifications_stop_on_every_browser(self):
        UserSubscription.objects.create(user=self.user, subscription="{}")
        UserSubscription.objects.create(user=self.user, subscription="{}")
        self.sign_out(self.token)
        self.assertFalse(
            UserSubscription.objects.filter(user=self.user).exists()
        )

    def test_connected_ai_apps_are_disconnected(self):
        with patch(
            "users.endpoints.post_sign_out_everywhere.revoke_all_for_user"
        ) as revoke:
            self.sign_out(self.token)
        revoke.assert_called_once_with(self.user, "signed out everywhere")

    def test_django_sessions_end_for_a_discord_pilot(self):
        # Discord sign-in creates pilots with User.objects.create(): an
        # empty password, which Django counts as usable.
        pilot = User.objects.create(username="discord-pilot")
        self.assertEqual(pilot.password, "")
        before = pilot.get_session_auth_hash()
        self.sign_out(encode_jwt({"user_id": pilot.pk, "iat": timezone.now()}))
        pilot.refresh_from_db()
        self.assertNotEqual(pilot.get_session_auth_hash(), before)
        self.assertFalse(pilot.has_usable_password())

    def test_django_sessions_end_for_an_unusable_password(self):
        self.user.set_unusable_password()
        self.user.save()
        before = self.user.get_session_auth_hash()
        self.sign_out(self.token)
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.get_session_auth_hash(), before)
        self.assertFalse(self.user.has_usable_password())

    def test_a_real_password_is_left_alone(self):
        self.user.set_password("not-a-real-one-123")
        self.user.save()
        with self.assertLogs(
            "users.endpoints.post_sign_out_everywhere", "WARNING"
        ):
            self.sign_out(self.token)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("not-a-real-one-123"))

    def test_the_mobile_session_check_refuses_a_signed_out_token(self):
        token = encode_jwt(
            {
                "user_id": self.user.pk,
                "character_id": 1234,
                "iat": timezone.now() - timedelta(minutes=1),
            }
        )
        session = "/api/users/session"
        auth = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
        self.assertEqual(self.client.get(session, **auth).status_code, 200)
        self.sign_out(self.token)
        self.assertEqual(self.client.get(session, **auth).status_code, 401)

    def test_a_double_submit_still_signs_out(self):
        UserSignOut.objects.create(
            user=self.user,
            tokens_valid_after=timezone.now() - timedelta(days=1),
        )
        current = token_issued(self.user, timezone.now() - timedelta(hours=1))
        with patch.object(
            UserSignOut.objects,
            "update_or_create",
            side_effect=IntegrityError,
        ):
            self.assertEqual(self.sign_out(current).status_code, 204)
        self.assertEqual(self.get(current).status_code, 401)
