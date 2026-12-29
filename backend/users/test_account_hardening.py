"""Identity hardening: inactive accounts, bot account, profile privacy, CORS."""

from django.contrib.auth.models import User
from django.db import connection
from django.http import HttpResponse
from django.test import RequestFactory, TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from app.cors import SimpleCorsMiddleware
from authentication import is_service_account
from discord.testing import without_discord_group_sync
from eveonline.models import EveCharacter, EvePlayer
from groups.models import UserCommunityStatus
from users.jwt_auth import encode_jwt
from users.helpers import parse_profile_ids


class InactiveAccountTests(TestCase):
    def test_inactive_user_token_is_refused(self):
        user = User.objects.create(username="gone", is_active=False)
        token = encode_jwt({"user_id": user.id})
        response = self.client.get(
            "/api/users/me", HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        self.assertEqual(response.status_code, 401)

    def test_active_user_token_still_works(self):
        user = User.objects.create(username="here")
        token = encode_jwt({"user_id": user.id})
        response = self.client.get(
            "/api/users/me", HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        self.assertEqual(response.status_code, 200)


class ServiceAccountScopeTests(TestCase):
    @override_settings(SERVICE_ACCOUNT_ALLOW_STAFF=False)
    def test_staff_who_is_not_superuser_is_not_the_bot(self):
        staff = User.objects.create(username="staff", is_staff=True)
        self.assertFalse(is_service_account(staff))

    @override_settings(SERVICE_ACCOUNT_ALLOW_STAFF=True)
    def test_staff_passes_only_when_allowed(self):
        staff = User.objects.create(username="staff2", is_staff=True)
        self.assertTrue(is_service_account(staff))

    def test_superuser_passes_while_shadow_mode_lasts(self):
        admin = User.objects.create(username="root", is_superuser=True)
        self.assertTrue(is_service_account(admin))


class ProfilePrivacyTests(TestCase):
    def setUp(self):
        super().setUp()
        self.target = User.objects.create(username="target", is_superuser=True)
        self.other = User.objects.create(username="other")
        self.admin = User.objects.create(username="admin", is_superuser=True)

    def get(self, path, viewer=None):
        headers = {}
        if viewer is not None:
            headers["HTTP_AUTHORIZATION"] = (
                f"Bearer {encode_jwt({'user_id': viewer.id})}"
            )
        return self.client.get(path, **headers)

    def test_anonymous_sees_no_permissions_or_superuser_flag(self):
        for path in (
            f"/api/users/{self.target.id}/profile",
            "/api/users/?username=target",
        ):
            body = self.get(path).json()
            self.assertEqual(body["username"], "target", path)
            self.assertFalse(body["is_superuser"], path)
            self.assertEqual(body["permissions"], [], path)
            self.assertIsNone(body["discord_user_profile"], path)

    def test_list_endpoint_is_redacted_too(self):
        body = self.get(f"/api/users/profiles?ids={self.target.id}").json()
        self.assertEqual(body[0]["user_id"], self.target.id)
        self.assertFalse(body[0]["is_superuser"])

    def test_another_member_gets_the_same_redacted_view(self):
        body = self.get(
            f"/api/users/{self.target.id}/profile", self.other
        ).json()
        self.assertFalse(body["is_superuser"])

    def test_the_pilot_and_a_superuser_see_everything(self):
        for viewer in (self.target, self.admin):
            body = self.get(
                f"/api/users/{self.target.id}/profile", viewer
            ).json()
            self.assertTrue(body["is_superuser"], viewer.username)

    def test_ids_are_capped_and_junk_ignored(self):
        ids = ",".join(str(i) for i in range(1, 500))
        self.assertEqual(len(parse_profile_ids(ids)), 100)
        self.assertEqual(parse_profile_ids("1,x,2, ,-3,4.5"), [1, 2])
        self.assertEqual(
            self.get("/api/users/profiles?ids=abc,%3Cscript%3E").status_code,
            200,
        )

    def test_main_character_stays_visible_for_the_desktop(self):
        EveCharacter.objects.create(
            character_id=777, character_name="Visible Main", user=self.target
        )
        EvePlayer.objects.create(
            user=self.target,
            primary_character=EveCharacter.objects.get(character_id=777),
        )
        body = self.get(f"/api/users/profiles?ids={self.target.id}").json()
        profile = body[0]["eve_character_profile"]
        self.assertEqual(profile["character_name"], "Visible Main")
        self.assertEqual(profile["scopes"], [])


@override_settings(CORS_ALLOWED_ORIGINS=["https://my.example"])
class CorsPathTests(TestCase):
    def middleware(self):

        return SimpleCorsMiddleware(lambda request: HttpResponse("ok"))

    def call(self, path, method="get"):
        request = getattr(RequestFactory(), method)(
            path, HTTP_ORIGIN="https://my.example"
        )
        return self.middleware()(request)

    def test_api_answers_an_allowed_origin_with_credentials(self):
        response = self.call("/api/users/me")
        self.assertEqual(
            response["Access-Control-Allow-Origin"], "https://my.example"
        )
        self.assertEqual(response["Access-Control-Allow-Credentials"], "true")

    def test_admin_and_sign_in_pages_never_get_cors(self):
        for path in (
            "/admin/",
            "/admin/login/",
            "/oauth2/login/",
            "/sso/callback/",
        ):
            for method in ("get", "options"):
                response = self.call(path, method)
                self.assertNotIn(
                    "Access-Control-Allow-Origin", response, f"{method} {path}"
                )

    def test_unlisted_origin_gets_nothing(self):
        request = RequestFactory().get(
            "/api/users/me", HTTP_ORIGIN="https://evil.example"
        )
        response = self.middleware()(request)
        self.assertNotIn("Access-Control-Allow-Origin", response)


class ProfileListQueryTests(TestCase):
    def test_profiles_come_with_their_community_status(self):
        users = []
        with without_discord_group_sync():
            for number in range(4):
                user = User.objects.create(username=f"pilot{number}")
                UserCommunityStatus.objects.update_or_create(
                    user=user,
                    defaults={"status": UserCommunityStatus.STATUS_TRIAL},
                )
                users.append(user)
        ids = ",".join(str(user.id) for user in users)
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(f"/api/users/profiles?ids={ids}")
        self.assertEqual(len(response.json()), 4)
        one_by_one = [
            q
            for q in captured
            if 'FROM "groups_usercommunitystatus"' in q["sql"]
        ]
        self.assertEqual(one_by_one, [])
