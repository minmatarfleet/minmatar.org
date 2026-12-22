"""Sign out everywhere: every token issued until then stops working."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from app.test import TestCase
from users.jwt_auth import encode_jwt
from users.models import UserSignOut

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
