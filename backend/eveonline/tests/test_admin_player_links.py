"""A player's admin page links to every list about them (#3014)."""

from django.contrib import admin
from django.contrib.auth.models import User

from app.test import TestCase
from eveonline.models import EvePlayer


class PlayerRelatedLinksTest(TestCase):
    def test_links_filter_each_list_by_the_user(self):
        user = User.objects.create(username="pilot")
        player = EvePlayer.objects.create(user=user, nickname="pilot")
        html = str(admin.site.get_model_admin(EvePlayer).related(player))
        for path in (
            "/admin/eveonline/evecharacter/",
            "/admin/discord/discorduser/",
            "/admin/groups/usercommunitystatus/",
            "/admin/tribes/tribegroupmembership/",
            "/admin/audit/auditentry/",
        ):
            self.assertIn(f"{path}?user__id__exact={user.id}", html)

    def test_a_player_without_a_user_has_no_links(self):
        player = EvePlayer(nickname="ghost")
        self.assertEqual(
            "—", admin.site.get_model_admin(EvePlayer).related(player)
        )

    def test_the_lists_accept_the_user_filter(self):
        root = User.objects.create(
            username="root", is_superuser=True, is_staff=True
        )
        self.client.force_login(root)
        user = User.objects.create(username="pilot")
        for path in (
            "/admin/eveonline/evecharacter/",
            "/admin/discord/discorduser/",
            "/admin/groups/usercommunitystatus/",
            "/admin/groups/usercommunitystatushistory/",
            "/admin/tribes/tribegroupmembership/",
            "/admin/audit/auditentry/",
        ):
            with self.subTest(path):
                response = self.client.get(f"{path}?user__id__exact={user.id}")
                self.assertEqual(200, response.status_code)
