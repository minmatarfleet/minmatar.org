"""The alliance's own creator accounts, linked by superusers in the admin."""

from datetime import datetime, timezone as dt_timezone
from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.db.models import Value

from app.test import TestCase
from creators.models import (
    CreatorAccount,
    CreatorItem,
    CreatorItemKind,
    CreatorProvider,
)
from creators.moderation import _account_schema
from creators.official import (
    OFFICIAL_USERNAME,
    link_official_reddit,
    official_user,
)
from creators.post_import import ImportCandidate, apply_imports

CHANGELIST = "/admin/creators/creatoraccount/"


class OfficialUserTestCase(TestCase):
    def test_service_user_cannot_log_in(self):
        user = official_user()
        self.assertEqual(user.username, OFFICIAL_USERNAME)
        self.assertFalse(user.is_active)
        self.assertFalse(user.has_usable_password())
        self.assertEqual(official_user().pk, user.pk)


class OfficialRedditTestCase(TestCase):
    def test_links_minmatarfleet_by_default(self):
        account = link_official_reddit()
        self.assertEqual(account.user.username, OFFICIAL_USERNAME)
        self.assertEqual(account.provider, CreatorProvider.REDDIT)
        self.assertEqual(account.platform_user_id, "minmatarfleet")
        self.assertEqual(account.platform_username, "MinmatarFleet")

    def test_relinking_replaces_the_official_reddit_account(self):
        link_official_reddit("MinmatarFleet")
        account = link_official_reddit("u/OtherAllianceName")
        self.assertEqual(account.platform_username, "OtherAllianceName")
        self.assertEqual(
            CreatorAccount.objects.filter(user=official_user()).count(), 1
        )

    def test_takes_over_a_member_link_and_keeps_its_posts(self):
        member = User.objects.create_user("member")
        held = CreatorAccount.objects.create(
            user=member,
            provider=CreatorProvider.REDDIT,
            platform_user_id="minmatarfleet",
            platform_username="MinmatarFleet",
        )
        CreatorItem.objects.create(
            account=held,
            provider=CreatorProvider.REDDIT,
            external_id="abc",
            kind=CreatorItemKind.REDDIT_POST,
            title="Recruiting",
        )

        account = link_official_reddit()

        self.assertEqual(account.pk, held.pk)
        self.assertEqual(account.user.username, OFFICIAL_USERNAME)
        self.assertFalse(CreatorAccount.objects.filter(user=member).exists())
        self.assertEqual(account.items.count(), 1)

    def test_imported_posts_are_authored_by_the_service_user(self):
        link_official_reddit()
        created = apply_imports(
            [
                ImportCandidate(
                    provider=CreatorProvider.REDDIT,
                    external_id="abc",
                    title="Fleet Dispatch",
                    url="https://www.reddit.com/r/eve/comments/abc/x/",
                    published_at=datetime(2026, 11, 1, tzinfo=dt_timezone.utc),
                    suggested_tag="Dispatches",
                    content="Body",
                    seo_description="Body",
                    author_username=OFFICIAL_USERNAME,
                )
            ]
        )
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0].user.username, OFFICIAL_USERNAME)

        posts = self.client.get("/api/blog/posts").json()
        self.assertEqual(posts[0]["author_character_name"], "Minmatar Fleet")


class OfficialAdminTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser("root", password="x")
        self.client.force_login(self.admin)

    def test_changelist_shows_the_official_accounts_panel(self):
        link_official_reddit()
        response = self.client.get(CHANGELIST)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Minmatar Fleet accounts")
        self.assertContains(response, "MinmatarFleet")

    def test_staff_who_are_not_superusers_cannot_link(self):
        staff = User.objects.create_user("staff", password="x", is_staff=True)
        staff.user_permissions.add(
            *Permission.objects.filter(content_type__app_label="creators")
        )
        self.client.force_login(staff)
        response = self.client.post(f"{CHANGELIST}official/reddit/link/")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(CreatorAccount.objects.exists())
        self.assertNotContains(
            self.client.get(CHANGELIST), "Minmatar Fleet accounts"
        )

    def test_link_reddit_from_admin(self):
        response = self.client.post(
            f"{CHANGELIST}official/reddit/link/",
            {"username": "MinmatarFleet"},
        )
        self.assertRedirects(
            response, CHANGELIST, fetch_redirect_response=False
        )
        account = CreatorAccount.objects.get(provider=CreatorProvider.REDDIT)
        self.assertEqual(account.user.username, OFFICIAL_USERNAME)

    def test_link_requires_post(self):
        response = self.client.get(f"{CHANGELIST}official/reddit/link/")
        self.assertEqual(response.status_code, 405)

    def test_oauth_link_connects_for_the_service_user(self):
        response = self.client.post(f"{CHANGELIST}official/twitch/link/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("id.twitch.tv/oauth2/authorize", response["Location"])
        session = self.client.session
        self.assertEqual(session["creators_oauth_user_id"], official_user().pk)
        self.assertEqual(
            session["creators_oauth_redirect_url"],
            f"{CHANGELIST}official/linked/",
        )

    @patch("creators.router.upsert_account_from_oauth")
    def test_callback_links_the_service_user_and_returns_to_admin(
        self, upsert
    ):
        self.client.post(f"{CHANGELIST}official/twitch/link/")
        state = self.client.session["creators_oauth_state"]

        response = self.client.get(
            "/api/creators/twitch/callback", {"code": "c", "state": state}
        )

        upsert.assert_called_once_with(
            official_user(), CreatorProvider.TWITCH, "c"
        )
        self.assertEqual(
            response["Location"],
            f"{CHANGELIST}official/linked/?connected=twitch",
        )
        landed = self.client.get(response["Location"])
        self.assertRedirects(landed, CHANGELIST, fetch_redirect_response=False)

    def test_unknown_provider_is_refused(self):
        response = self.client.post(f"{CHANGELIST}official/myspace/link/")
        self.assertEqual(response.status_code, 403)


class OfficialModerationTestCase(TestCase):
    def test_moderators_see_minmatar_fleet_as_the_owner(self):
        account = link_official_reddit()
        account = CreatorAccount.objects.annotate(
            item_count=Value(0),
            hidden_count=Value(0),
            featured_count=Value(0),
        ).get(pk=account.pk)
        self.assertEqual(
            _account_schema(account).character_name, "Minmatar Fleet"
        )
