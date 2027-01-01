"""Role holders who aren't on the coordination Discord get a join link:
in the DM when they're added, from "Invite to Discord", and when they sign
in late. "Re-invite" sends the DM again to someone already on it."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase
from django.utils import timezone
from requests.exceptions import HTTPError

from campaigns.models import CampaignRoleMember, CampaignStatus
from campaigns.services import role_invites
from campaigns.services import roles as role_service
from campaigns.tests.helpers import auth_headers, grant, make_campaign
from discord.models import DiscordGuild, DiscordUser
from eveonline.models import EveCharacter, EvePlayer
from notifications.types.campaigns import render_coordinator_invited

BASE = "/api/campaigns"
SERVER = 555
JOIN = "https://discord.gg/abc123"


def _not_found():
    response = MagicMock(status_code=404)
    return HTTPError(response=response)


class RoleInviteTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        now = timezone.now()
        self.campaign = make_campaign(
            slug="operation-anvil",
            short_code="ANV",
            name="Operation Anvil",
            kind="strategic",
            status=CampaignStatus.SCHEDULED,
            start_at=now + timedelta(days=7),
            end_at=now + timedelta(days=60),
            undisclosed=True,
        )
        self.campaign.coordination_guild_id = SERVER
        self.campaign.save(update_fields=["coordination_guild_id"])
        self.manager = User.objects.create(username="director")
        grant(self.manager, "view_campaign", "change_campaign")
        self.pilot = User.objects.create(username="pilot")
        character = EveCharacter.objects.create(
            character_id=4001, character_name="Pilot Main", user=self.pilot
        )
        EvePlayer.objects.create(user=self.pilot, primary_character=character)
        DiscordUser.objects.create(
            id=111, discord_tag="pilot", user=self.pilot
        )
        self.recon = role_service.ensure_roles(self.campaign)[3]
        self.assertEqual(self.recon.kind, "recon")

    def _site_row(self, character_id=4001, name="Pilot Main", user=None):
        return CampaignRoleMember.objects.create(
            role=self.recon,
            source=CampaignRoleMember.Source.SITE,
            character_id=character_id,
            character_name=name,
            user=user,
            added_by=self.manager,
        )

    def _invite(self, member, user=None):
        return self.client.post(
            f"{BASE}/{self.campaign.slug}/roles/recon/members/"
            f"{member.id}/invite",
            **auth_headers(user or self.manager),
        )

    # Adding -----------------------------------------------------------

    def test_added_holder_off_the_server_gets_a_join_link(self):
        with patch.object(
            role_invites, "is_on_server", return_value=False
        ), patch.object(role_invites, "join_url", return_value=JOIN), patch(
            "notifications.service.notify_user"
        ) as notify, patch(
            "campaigns.services.coordinators.lookup",
            return_value={
                "character_id": 4001,
                "character_name": "Pilot Main",
                "corporation_name": "",
                "alliance_name": "",
            },
        ):
            member = role_service.add_character(
                self.campaign, "recon", "Pilot Main", self.manager
            )
        notify.assert_called_once()
        self.assertEqual(notify.call_args.args[2]["join_url"], JOIN)
        member.refresh_from_db()
        self.assertIsNotNone(member.invited_at)

    def test_added_holder_on_the_server_gets_no_link(self):
        member = self._site_row(user=self.pilot)
        with patch.object(
            role_invites, "is_on_server", return_value=True
        ), patch.object(role_invites, "join_url") as join, patch(
            "notifications.service.notify_user"
        ) as notify:
            role_service.notify(member)
        join.assert_not_called()
        self.assertEqual(notify.call_args.args[2]["join_url"], "")

    # Invite to Discord / Re-invite -----------------------------------

    def test_invite_to_discord_sends_a_fresh_link(self):
        member = self._site_row(user=self.pilot)
        member.invited_at = timezone.now() - timedelta(days=2)
        member.save(update_fields=["invited_at"])
        with patch.object(
            role_invites, "is_on_server", return_value=False
        ), patch.object(role_invites, "join_url", return_value=JOIN), patch(
            "notifications.service.notify_user"
        ) as notify:
            response = self._invite(member)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(notify.call_args.args[2]["join_url"], JOIN)
        # Not the add-time key, so a second invite isn't swallowed.
        self.assertRegex(
            notify.call_args.kwargs["idempotency_key"], r":\d{12}$"
        )
        member.refresh_from_db()
        self.assertGreater(
            member.invited_at, timezone.now() - timedelta(minutes=1)
        )

    def test_reinvite_someone_on_the_server_sends_the_dm_without_a_link(self):
        member = CampaignRoleMember.objects.create(
            role=self.recon,
            source=CampaignRoleMember.Source.DISCORD,
            discord_user_id=111,
            character_id=4001,
            character_name="Pilot Main",
            user=self.pilot,
        )
        with patch.object(role_invites, "is_on_server") as check, patch.object(
            role_invites, "join_url"
        ) as join, patch("notifications.service.notify_user") as notify:
            response = self._invite(member)
        self.assertEqual(response.status_code, 200, response.content)
        check.assert_not_called()
        join.assert_not_called()
        self.assertEqual(notify.call_args.args[2]["join_url"], "")

    def test_nobody_to_message_is_refused(self):
        member = self._site_row(character_id=9999, name="Stranger")
        with patch("notifications.service.notify_user") as notify:
            response = self._invite(member)
        self.assertEqual(response.status_code, 400)
        self.assertIn("sign in", response.json()["detail"])
        notify.assert_not_called()

    def test_no_invite_from_discord_is_refused_and_nothing_sent(self):
        member = self._site_row(user=self.pilot)
        with patch.object(
            role_invites, "is_on_server", return_value=False
        ), patch.object(role_invites, "join_url", return_value=None), patch(
            "notifications.service.notify_user"
        ) as notify:
            response = self._invite(member)
        self.assertEqual(response.status_code, 400)
        notify.assert_not_called()

    def test_only_role_editors_may_invite(self):
        member = self._site_row(user=self.pilot)
        grant(self.pilot, "view_campaign")
        CampaignRoleMember.objects.create(
            role=self.recon,
            source=CampaignRoleMember.Source.DISCORD,
            discord_user_id=111,
            user=self.pilot,
        )
        response = self._invite(member, user=self.pilot)
        self.assertEqual(response.status_code, 403)

    # Signing in late -------------------------------------------------

    def test_owner_who_signs_in_later_gets_the_invite(self):
        member = self._site_row(character_id=4002, name="Late Alt")
        with patch.object(
            role_invites, "is_on_server", return_value=False
        ), patch.object(role_invites, "join_url", return_value=JOIN), patch(
            "notifications.service.notify_user"
        ) as notify:
            EveCharacter.objects.create(
                character_id=4002, character_name="Late Alt", user=self.pilot
            )
            # A later save of the same character doesn't DM again.
            EveCharacter.objects.get(character_id=4002).save()
        notify.assert_called_once()
        self.assertEqual(notify.call_args.args[0], self.pilot)
        member.refresh_from_db()
        self.assertEqual(member.user, self.pilot)
        self.assertIsNotNone(member.invited_at)

    # The roster ------------------------------------------------------

    def test_roster_says_who_is_on_the_server_and_who_can_be_messaged(self):
        self._site_row(user=self.pilot)
        self._site_row(character_id=9999, name="Stranger")
        CampaignRoleMember.objects.create(
            role=self.recon,
            source=CampaignRoleMember.Source.DISCORD,
            discord_user_id=222,
            discord_name="Scout",
        )
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/roles", **auth_headers(self.manager)
        )
        recon = next(
            r for r in response.json()["roles"] if r["kind"] == "recon"
        )
        rows = {
            (m["character_name"] or m["discord_name"]): m
            for m in recon["members"]
        }
        self.assertFalse(rows["Pilot Main"]["on_server"])
        self.assertTrue(rows["Pilot Main"]["can_invite"])
        self.assertFalse(rows["Stranger"]["can_invite"])
        self.assertTrue(rows["Scout"]["on_server"])

    def test_cached_server_members_count_as_on_the_server(self):
        self._site_row(user=self.pilot)
        cache.set(
            f"campaigns:role-suggestions:{self.campaign.id}",
            [{"discord_user_id": 111}],
        )
        response = self.client.get(
            f"{BASE}/{self.campaign.slug}/roles", **auth_headers(self.manager)
        )
        recon = next(
            r for r in response.json()["roles"] if r["kind"] == "recon"
        )
        self.assertTrue(recon["members"][0]["on_server"])


class JoinUrlTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.campaign = make_campaign(slug="anvil", short_code="ANV")
        self.campaign.coordination_guild_id = SERVER
        self.campaign.save(update_fields=["coordination_guild_id"])

    def _client(self):
        client = MagicMock()
        client.get_guild.return_value = {"system_channel_id": "20"}
        client.get_guild_channels_raw.return_value = [
            {"id": "10", "type": 0, "position": 0},
            {"id": "20", "type": 0, "position": 1},
        ]
        return client

    def test_makes_one_link_in_the_system_channel_and_reuses_it(self):
        client = self._client()
        client.create_channel_invite.return_value = {"code": "abc123"}
        with patch("discord.client.DiscordClient", return_value=client):
            first = role_invites.join_url(self.campaign)
            second = role_invites.join_url(self.campaign)
        self.assertEqual(first, JOIN)
        self.assertEqual(second, JOIN)
        client.create_channel_invite.assert_called_once()
        self.assertEqual(client.create_channel_invite.call_args.args[0], "20")

    def test_tries_the_next_channel_and_gives_up_with_none(self):
        client = self._client()
        client.create_channel_invite.side_effect = HTTPError(
            response=MagicMock(status_code=403)
        )
        with patch("discord.client.DiscordClient", return_value=client):
            self.assertIsNone(role_invites.join_url(self.campaign))
        self.assertEqual(client.create_channel_invite.call_count, 2)

    def test_on_server_reads_discord_and_404_is_off_it(self):
        client = MagicMock()
        with patch("discord.client.DiscordClient", return_value=client):
            self.assertTrue(role_invites.is_on_server(self.campaign, 111))
            client.get_user.side_effect = _not_found()
            self.assertFalse(role_invites.is_on_server(self.campaign, 111))
            self.assertFalse(role_invites.is_on_server(self.campaign, None))

    def test_invites_turned_off_make_none(self):
        DiscordGuild.objects.create(
            guild_id=SERVER, name="Ours", bot_permissions=1 << 10
        )
        with patch("discord.client.DiscordClient") as client:
            self.assertIsNone(role_invites.join_url(self.campaign))
        client.assert_not_called()


class InviteDmTestCase(TestCase):
    def test_role_dm_with_a_link_has_a_join_button(self):
        out = render_coordinator_invited(
            {
                "campaign_name": "Anvil",
                "character_name": "Pilot",
                "url": "https://my.minmatar.org/campaigns/anvil/",
                "role": "recon",
                "join_url": JOIN,
            }
        )
        buttons = out["discord_components"][0]["components"]
        self.assertEqual(
            [b["label"] for b in buttons],
            ["Open the campaign", "Join the coordination Discord"],
        )
        self.assertEqual(buttons[1]["url"], JOIN)

    def test_it_role_is_named(self):
        out = render_coordinator_invited(
            {"campaign_name": "Anvil", "character_name": "P", "role": "it"}
        )
        self.assertEqual(out["title"], "You’re IT for Anvil")
        self.assertEqual(out["discord_components"], [])
