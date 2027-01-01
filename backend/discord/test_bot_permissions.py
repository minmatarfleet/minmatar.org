"""What the bot asks for on a server, and what it says it can do there."""

from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext
from requests import ConnectionError as RequestsConnectionError

from agent_access.models import AgentDiscordPostTarget
from app.test import TestCase
from app.testing import auth_headers, connect_code
from campaigns.models import CampaignDiscordLink
from campaigns.tests.helpers import make_campaign
from discord import bot_permissions as bot
from discord import bot_install, server_review
from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
    DiscordRoleMapping,
)
from eveonline.models import EveCorporation
from tribes.models import (
    Tribe,
    TribeExternalGuild,
    TribeExternalGuildSeat,
    TribeGroup,
)
from tribes.helpers.external_guild import apply_seat

GUILD = 4242
BOT = 77
BOT_ROLE = 900
CLIENT = "discord.bot_permissions.RequestDiscordClient"
ADMIN = 1 << 3
INVITE = 1 << 0
KICK = 1 << 1
VIEW = 1 << 10
POST = (1 << 11) | (1 << 14)
PING = 1 << 17
NAMES = 1 << 27
ROLES = 1 << 28
READ = 1 << 16


def role(role_id, permissions):
    return {"id": str(role_id), "permissions": str(permissions)}


class BotPermissionsFixture(TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        patcher = patch(CLIENT)
        self.discord = patcher.start().for_guild.return_value
        self.addCleanup(patcher.stop)
        self.discord.get_current_user.return_value = {"id": str(BOT)}
        self.discord.get_user.return_value = {"roles": [str(BOT_ROLE)]}
        self.discord.get_guild_channels_raw.return_value = []
        self.holds(0)
        self.guild = DiscordGuild.objects.create(guild_id=GUILD, name="Ours")

    def holds(self, permissions, everyone=0):
        """What the bot's role allows, as Discord would answer."""
        self.discord.get_roles.return_value = [
            role(GUILD, everyone),
            role(BOT_ROLE, permissions),
        ]

    def corporation(self):
        return EveCorporation.objects.create(
            corporation_id=98000001,
            name="Cinder",
            discord_guild=self.guild,
            discord_bot_status="ok",
        )

    def ally_link(self, status="active"):
        campaign = make_campaign()
        campaign.status = status
        campaign.save()
        return CampaignDiscordLink.objects.create(
            campaign=campaign, guild_id=GUILD
        )

    def on(self, access):
        return [row["key"] for row in access["abilities"] if row["on"]]


class WhatALinkAsksForTestCase(BotPermissionsFixture):
    def test_each_use_starts_with_what_the_design_says(self):
        starts = {
            bot.CORPORATION: VIEW | INVITE,
            bot.CAMPAIGN_ALLY: VIEW | POST | PING,
            bot.CAMPAIGN_OURS: VIEW | POST | PING | ROLES | INVITE,
            bot.TRIBE: VIEW | ROLES,
            bot.TRIBE_GROUP: VIEW | ROLES | INVITE,
        }
        for kind, bits in starts.items():
            with self.subTest(kind):
                self.assertEqual(bot.install_bits(None, kind, 1, None), bits)

    def test_nothing_it_does_not_offer_can_be_asked_for(self):
        everything = ",".join([*bot.ABILITIES, "administrator", "8"])
        bits = bot.install_bits(None, bot.TRIBE, 1, everything)
        self.assertEqual(bits, VIEW | ROLES | NAMES)
        for kind in bot.OFFERED:
            self.assertFalse(
                bot.install_bits(None, kind, 1, everything) & ADMIN
            )

    def test_all_switches_off_keeps_only_what_is_always_on(self):
        self.assertEqual(bot.install_bits(None, bot.CORPORATION, 1, ""), VIEW)
        self.assertEqual(
            bot.install_bits(None, bot.CAMPAIGN_ALLY, 1, ""), VIEW | POST
        )

    def test_pings_bring_posts_along(self):
        self.assertEqual(
            bot.install_bits(None, bot.CORPORATION, 1, "ping"),
            VIEW | POST | PING,
        )

    def test_a_link_that_asks_for_administrator_is_a_bug(self):
        with self.assertRaises(ValueError):
            bot.authorize_url(state="s", redirect_uri="r", permissions=ADMIN)

    def test_a_link_keeps_what_the_servers_other_uses_hold(self):
        corporation = self.corporation()
        link = self.ally_link()
        self.holds(VIEW | INVITE | ROLES | KICK | POST | PING)
        bot.refresh(self.guild)
        self.assertEqual(
            bot.install_bits(
                self.guild, bot.CAMPAIGN_ALLY, link.campaign_id, ""
            ),
            VIEW | POST | INVITE | ROLES | KICK,
        )
        # The corporation turning everything off leaves the campaign's.
        self.assertEqual(
            bot.install_bits(
                self.guild, bot.CORPORATION, corporation.corporation_id, ""
            ),
            VIEW | POST | PING,
        )

    def test_adding_it_again_without_picks_keeps_what_it_has(self):
        corporation = self.corporation()
        self.guild.bot_permissions = VIEW | bot.KICK_MEMBERS
        self.guild.save()
        self.assertEqual(
            bot.install_bits(
                self.guild, bot.CORPORATION, corporation.corporation_id, None
            ),
            VIEW | bot.KICK_MEMBERS,
        )

    def test_pings_go_off_where_the_other_use_never_pings(self):
        corporation = self.corporation()
        link = self.ally_link()
        self.holds(VIEW | INVITE | POST | PING)
        access = bot.access_out(
            bot.CAMPAIGN_ALLY, link.campaign_id, self.guild
        )
        rows = {row["key"]: row for row in access["abilities"]}
        self.assertTrue(rows["ping"]["on"])
        self.assertFalse(rows["ping"]["elsewhere"])
        # The campaign pings there: the corporation's list says so.
        access = bot.access_out(
            bot.CORPORATION, corporation.corporation_id, self.guild
        )
        rows = {row["key"]: row for row in access["abilities"]}
        self.assertTrue(rows["ping"]["elsewhere"])
        self.assertFalse(rows["invite"]["elsewhere"])
        self.assertFalse(rows["view"]["elsewhere"])

    def test_reducing_an_administrator_keeps_what_others_are_set_up_for(self):
        self.corporation()
        self.guild.member_action = DiscordGuild.MEMBER_ACTION_REMOVE
        self.guild.save()
        DiscordRoleMapping.objects.create(
            guild=self.guild, state="member", role_id=5
        )
        link = self.ally_link()
        self.holds(ADMIN)
        bot.refresh(self.guild)
        self.assertEqual(
            bot.install_bits(
                self.guild, bot.CAMPAIGN_ALLY, link.campaign_id, ""
            ),
            VIEW | POST | INVITE | ROLES | NAMES | KICK,
        )

    def test_a_link_keeps_what_alliance_alerts_need(self):
        channel = DiscordChannel.objects.create(
            guild=self.guild, channel_id=77, name="alerts"
        )
        DiscordChannelForwardingRule.objects.create(
            channel=channel, event="capital_ping", owner="alliance"
        )
        self.assertEqual(
            bot.install_bits(self.guild, bot.CORPORATION, 5, "invite"),
            VIEW | INVITE | POST | PING,
        )

    def test_a_link_keeps_what_our_assistant_needs(self):
        AgentDiscordPostTarget.objects.create(
            guild_id=str(GUILD), channel_id="77"
        )
        self.assertEqual(
            bot.install_bits(self.guild, bot.CORPORATION, 5, "invite"),
            VIEW | INVITE | POST | READ,
        )

    def test_a_link_keeps_the_posts_of_a_groups_alerts(self):
        group = TribeGroup.objects.create(
            tribe=Tribe.objects.create(name="Supply", slug="supply"),
            name="Haulers",
        )
        TribeExternalGuild.objects.create(
            tribe_group=group,
            guild=self.guild,
            member_role_id=5,
            alert_channel_id=77,
        )
        self.guild.bot_permissions = VIEW | ROLES | POST
        self.guild.save()
        self.assertEqual(
            bot.install_bits(self.guild, bot.CORPORATION, 5, "invite"),
            VIEW | INVITE | ROLES | POST | PING,
        )

    def test_a_finished_campaign_needs_nothing(self):
        self.ally_link(status="completed")
        self.assertEqual(bot.guild_uses(self.guild), [])


class WhatTheBotCanDoTestCase(BotPermissionsFixture):
    def test_the_list_is_read_from_discord_not_the_stored_copy(self):
        corporation = self.corporation()
        self.guild.bot_permissions = VIEW | KICK
        self.guild.save()
        self.holds(VIEW | INVITE | POST)
        access = bot.access_out(
            bot.CORPORATION, corporation.corporation_id, self.guild
        )
        self.assertEqual(self.on(access), ["view", "invite", "post"])
        self.assertTrue(access["known"])

    def test_what_everyone_may_do_is_not_the_bots_choice(self):
        corporation = self.corporation()
        self.holds(VIEW, everyone=POST | INVITE | PING)
        access = bot.access_out(
            bot.CORPORATION, corporation.corporation_id, self.guild
        )
        self.assertEqual(self.on(access), ["view"])

    def test_discord_down_shows_the_stored_list(self):
        corporation = self.corporation()
        self.guild.bot_permissions = VIEW | ROLES
        self.guild.save()
        self.discord.get_roles.side_effect = RequestsConnectionError()
        access = bot.access_out(
            bot.CORPORATION, corporation.corporation_id, self.guild
        )
        self.assertEqual(self.on(access), ["view", "roles"])
        # The page says this may be out of date, also while it polls.
        self.assertFalse(access["known"])
        again = bot.access_out(
            bot.CORPORATION, corporation.corporation_id, self.guild
        )
        self.assertFalse(again["known"])
        self.assertEqual(self.discord.get_roles.call_count, 1)

    def test_discord_down_after_an_install_stops_nothing(self):
        self.guild.bot_permissions = VIEW
        self.guild.save()
        self.discord.get_roles.side_effect = RequestsConnectionError()
        bot_install.read_back(GUILD)
        self.guild.refresh_from_db()
        self.assertIsNone(self.guild.bot_permissions)
        self.assertFalse(bot.lacks(self.guild, bot.INVITE))

    def test_an_administrator_server_is_asked_once_too(self):
        corporation = self.corporation()
        self.holds(ADMIN)
        for _ in range(3):
            access = bot.access_out(
                bot.CORPORATION, corporation.corporation_id, self.guild
            )
        self.assertTrue(access["administrator"])
        self.assertTrue(access["known"])
        self.assertEqual(self.discord.get_roles.call_count, 1)

    def test_discord_down_with_nothing_stored_says_it_does_not_know(self):
        corporation = self.corporation()
        self.discord.get_roles.side_effect = RequestsConnectionError()
        access = bot.access_out(
            bot.CORPORATION, corporation.corporation_id, self.guild
        )
        self.assertFalse(access["known"])

    def test_a_page_that_polls_asks_discord_once(self):
        corporation = self.corporation()
        for _ in range(3):
            bot.access_out(
                bot.CORPORATION, corporation.corporation_id, self.guild
            )
        self.assertEqual(self.discord.get_roles.call_count, 1)

    def test_an_administrator_shows_what_it_would_keep_and_lose(self):
        link = self.ally_link()
        for channel_id, name in ((11, "open"), (12, "private"), (13, "other")):
            channel = DiscordChannel.objects.create(
                channel_id=channel_id,
                guild=self.guild,
                name=name,
                channel_type="text",
            )
            if channel_id != 13:
                DiscordChannelForwardingRule.objects.create(
                    channel=channel,
                    event="fleet_schedule",
                    owner="campaign_ally",
                    campaign_link=link,
                )
        hidden = [
            {"id": str(GUILD), "type": 0, "allow": "0", "deny": str(VIEW)}
        ]
        self.discord.get_guild_channels_raw.return_value = [
            {"id": "11", "name": "open", "permission_overwrites": []},
            {"id": "12", "name": "private", "permission_overwrites": hidden},
            {"id": "13", "name": "other", "permission_overwrites": hidden},
        ]
        self.holds(ADMIN)
        access = bot.access_out(
            bot.CAMPAIGN_ALLY, link.campaign_id, self.guild
        )
        self.assertTrue(access["administrator"])
        self.assertEqual(self.on(access), ["view", "post", "ping"])
        # #other is private too, but nothing posts there.
        self.assertEqual(
            access["lost_channels"], [{"id": "12", "name": "private"}]
        )


@override_settings(DISCORD_GUILD_ID=GUILD + 1)
class AdminServersTestCase(BotPermissionsFixture):
    """Admin > Discord servers."""

    def setUp(self):
        super().setUp()
        self.client = Client()
        self.root = User.objects.create(username="root", is_superuser=True)
        self.main = DiscordGuild.objects.create(
            guild_id=GUILD + 1, name="Main", is_primary=True
        )

    def get(self, path="", user=None):
        return self.client.get(
            f"/api/manage/discord-servers{path}",
            **auth_headers(user or self.root),
        )

    def reason(self, permissions, guild=None):
        guild = guild or self.guild
        guild.bot_permissions = permissions
        guild.bot_is_administrator = bool((permissions or 0) & ADMIN)
        guild.save()
        rows = {row["id"]: row for row in self.get().json()}
        return rows[str(guild.guild_id)]["reason"]

    def test_only_superusers(self):
        pilot = User.objects.create(username="pilot")
        self.assertEqual(self.get(user=pilot).status_code, 403)
        self.assertEqual(self.get(f"/{GUILD}", pilot).status_code, 403)

    def test_a_server_the_bot_left_is_not_found(self):
        self.assertEqual(self.get("/999").status_code, 404)
        self.assertEqual(self.get("/abc").status_code, 404)

    def test_the_list_says_why_it_can_do_more_than_it_needs(self):
        self.assertEqual(self.reason(ADMIN), "administrator")
        self.assertEqual(self.reason(None), "unknown")
        self.assertEqual(self.reason(VIEW), "unused")
        self.corporation()
        self.assertEqual(self.reason(VIEW | INVITE), "")
        self.assertEqual(self.reason(VIEW | INVITE | KICK), "kicks")
        self.assertEqual(self.reason(VIEW | ROLES), "gives_roles")
        # Ban Members: nothing on the site offers it.
        self.assertEqual(self.reason(VIEW | 1 << 2), "other")

    def test_what_it_never_uses_is_named_to_turn_off(self):
        self.corporation()
        for permission, name, key in (
            (KICK, "Kick Members", "kick"),
            (ROLES, "Manage Roles", "roles"),
        ):
            self.holds(VIEW | INVITE | permission)
            found = self.get(f"/{GUILD}").json()
            self.assertEqual(found["extra"], [name])
            self.assertNotIn(key, [group["key"] for group in found["groups"]])

    def test_anything_else_it_holds_is_named_too(self):
        self.corporation()
        self.holds(VIEW | INVITE | 1 << 29 | 1 << 60)
        found = self.get(f"/{GUILD}").json()
        self.assertEqual(found["reason"], "other")
        self.assertEqual(
            found["extra"], ["Manage Webhooks", "Other permissions"]
        )

    def test_a_tribes_new_server_is_fine_before_a_role_is_picked(self):
        Tribe.objects.create(
            name="Supply", slug="supply", discord_guild=self.guild
        )
        self.assertEqual(self.reason(VIEW | ROLES), "")

    def test_the_list_takes_as_many_queries_for_more_servers(self):
        self.corporation()
        self.ally_link()

        def queries():
            with CaptureQueriesContext(connection) as found:
                server_review.servers()
            return len(found)

        queries()
        before = queries()
        for number in range(5):
            guild = DiscordGuild.objects.create(
                guild_id=GUILD + 10 + number, name=f"S{number}"
            )
            CampaignDiscordLink.objects.create(
                campaign=CampaignDiscordLink.objects.first().campaign,
                guild_id=guild.guild_id,
            )
        self.assertEqual(queries(), before)

    def test_what_is_used_is_not_more_than_it_needs(self):
        self.corporation()
        self.guild.member_action = DiscordGuild.MEMBER_ACTION_REMOVE
        self.assertEqual(self.reason(VIEW | INVITE | KICK), "")

    def test_the_main_server_lists_what_to_turn_on(self):
        self.holds(ADMIN)
        found = self.get(f"/{GUILD + 1}").json()
        self.assertTrue(found["is_main"])
        self.assertEqual(found["reason"], "administrator")
        self.assertEqual(
            [group["key"] for group in found["groups"]],
            [
                "main_post",
                "main_threads",
                "main_roles",
                "main_invite",
                "main_events",
                "main_channels",
            ],
        )
        self.assertEqual([group["off"] for group in found["groups"]], [[]] * 6)

    def test_checking_again_names_what_is_still_off(self):
        needed = 0
        for names in server_review.MAIN_GROUPS.values():
            for bit, name in server_review.PERMISSION_NAMES.items():
                if name in names:
                    needed |= bit
        pins = 1 << 51
        self.holds(needed & ~pins | KICK)
        found = self.get(f"/{GUILD + 1}").json()
        off = [name for group in found["groups"] for name in group["off"]]
        self.assertEqual(off, ["Pin Messages"])
        self.assertEqual(found["extra"], ["Kick Members"])
        self.assertEqual(found["reason"], "other")
        self.holds(needed)
        self.assertEqual(self.get(f"/{GUILD + 1}").json()["reason"], "")

    def test_discord_down_says_so(self):
        self.discord.get_roles.side_effect = RequestsConnectionError()
        found = self.get(f"/{GUILD}").json()
        self.assertFalse(found["answered"])
        self.assertEqual(found["reason"], "unknown")


@override_settings(DISCORD_GUILD_ID=1, DISCORD_CLIENT_ID="bot-client")
class CampaignInstallTestCase(BotPermissionsFixture):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.admin = User.objects.create(username="root", is_superuser=True)
        self.campaign = make_campaign()
        self.campaign.status = "active"
        self.campaign.save()
        self.base = "/api/campaigns"

    def connect(self, **params):
        response = self.client.get(
            f"{self.base}/{self.campaign.slug}/discord/bot/connect",
            {"code": connect_code(self.client, self.admin), **params},
        )
        if response.status_code != 302:
            return response, {}
        return response, parse_qs(urlsplit(response["Location"]).query)

    def back(self, guild_id, exchange_id=None):
        state = self.client.session["campaign_discord_bot"]["state"]
        with patch(
            "campaigns.endpoints.get_discord_bot_callback.DiscordClient"
        ) as client:
            exchange = client.return_value.exchange_bot_code
            exchange.return_value = {
                "id": str(exchange_id or guild_id),
                "name": "S",
            }
            response = self.client.get(
                f"{self.base}/discord/bot/callback",
                {"code": "abc", "state": state, "guild_id": str(guild_id)},
            )
        return response, exchange

    def test_the_link_asks_for_what_was_picked(self):
        _, query = self.connect(purpose="ours", allow="ping,read")
        self.assertEqual(
            query["permissions"], [str(VIEW | POST | PING | READ)]
        )
        self.assertNotIn("guild_id", query)

    def test_a_change_stays_on_its_server(self):
        CampaignDiscordLink.objects.create(
            campaign=self.campaign, guild_id=GUILD
        )
        _, query = self.connect(purpose="link", allow="", server=str(GUILD))
        self.assertEqual(query["guild_id"], [str(GUILD)])
        self.assertEqual(query["disable_guild_select"], ["true"])
        self.assertEqual(query["permissions"], [str(VIEW | POST)])

    def test_a_server_the_campaign_does_not_use_is_refused(self):
        for server in (str(GUILD), "1", "x"):
            response, _ = self.connect(purpose="link", server=server)
            self.assertEqual(response.status_code, 403, server)

    def test_a_change_that_lands_on_another_server_is_refused(self):
        CampaignDiscordLink.objects.create(
            campaign=self.campaign, guild_id=GUILD
        )
        self.connect(purpose="link", allow="", server=str(GUILD))
        response, exchange = self.back(GUILD + 5)
        self.assertIn("discord_bot_error=oauth_error", response["Location"])
        exchange.assert_not_called()

    def test_a_manager_reducing_an_allys_server_does_not_take_it_over(self):
        ally = User.objects.create(username="ally")
        link = CampaignDiscordLink.objects.create(
            campaign=self.campaign, guild_id=GUILD, linked_by=ally
        )
        self.connect(purpose="link", allow="ping", server=str(GUILD))
        response, exchange = self.back(GUILD)
        exchange.assert_called_once()
        self.assertIn("discord_bot=connected", response["Location"])
        link.refresh_from_db()
        self.assertEqual(link.linked_by, ally)

    def test_only_the_server_the_campaign_runs_from_is_ours(self):
        url = f"{self.base}/{self.campaign.slug}/discord/bot/access"
        params = {"purpose": "ours", "server": str(GUILD)}
        headers = auth_headers(self.admin)
        self.assertEqual(
            self.client.get(url, params, **headers).status_code, 403
        )
        self.campaign.coordination_guild_id = GUILD
        self.campaign.save()
        self.holds(VIEW)
        self.assertEqual(
            self.client.get(url, params, **headers).status_code, 200
        )

    def test_ours_needs_the_coordination_feature(self):
        creator = User.objects.create(username="creator")
        with patch(
            "campaigns.services.disclosure.is_manager", return_value=True
        ):
            response = self.client.get(
                f"{self.base}/{self.campaign.slug}/discord/bot/access",
                {"purpose": "ours"},
                **auth_headers(creator),
            )
        self.assertEqual(response.status_code, 403)

    def test_our_main_server_is_refused_before_its_role_is_reset(self):
        self.connect(purpose="ours")
        response, exchange = self.back(1)
        self.assertIn(
            "discord_bot_error=alliance_server", response["Location"]
        )
        exchange.assert_not_called()

    def test_a_server_in_use_is_asked_again_with_what_it_needs(self):
        self.corporation()
        self.holds(VIEW | INVITE | ROLES)
        self.connect(purpose="link", allow="")
        response, exchange = self.back(GUILD)
        exchange.assert_not_called()
        query = parse_qs(urlsplit(response["Location"]).query)
        self.assertEqual(
            query["permissions"], [str(VIEW | POST | INVITE | ROLES)]
        )
        self.assertEqual(query["guild_id"], [str(GUILD)])
        # Round two links it, and doesn't go round again.
        response, exchange = self.back(GUILD)
        exchange.assert_called_once()
        self.assertIn("discord_bot=connected", response["Location"])
        self.assertTrue(
            CampaignDiscordLink.objects.filter(guild_id=GUILD).exists()
        )

    def test_the_role_is_read_back_after_the_install(self):
        self.holds(VIEW | POST)
        self.connect(purpose="link", allow="ping")
        self.back(GUILD)
        self.guild.refresh_from_db()
        # Pings were unticked on Discord's page.
        self.assertEqual(self.guild.bot_permissions, VIEW | POST)

    def test_access_lists_the_server_or_the_start(self):
        url = f"{self.base}/{self.campaign.slug}/discord/bot/access"
        body = self.client.get(
            url, {"purpose": "ours"}, **auth_headers(self.admin)
        ).json()
        self.assertEqual(
            self.on(body), ["view", "post", "ping", "roles", "invite"]
        )
        CampaignDiscordLink.objects.create(
            campaign=self.campaign, guild_id=GUILD
        )
        self.holds(VIEW | POST)
        body = self.client.get(
            url,
            {"purpose": "link", "server": str(GUILD)},
            **auth_headers(self.admin),
        ).json()
        self.assertEqual(self.on(body), ["view", "post"])
        stranger = User.objects.create(username="stranger")
        self.assertEqual(
            self.client.get(
                url, {"purpose": "link"}, **auth_headers(stranger)
            ).status_code,
            403,
        )


class AdministratorListTestCase(BotPermissionsFixture):
    def test_one_call_says_where_the_bot_is_an_administrator(self):
        with patch(CLIENT) as client:
            ask = client.for_guild.return_value.get_bot_guilds_raw
            ask.return_value = [
                {"id": "1", "permissions": str(ADMIN | VIEW)},
                {"id": "2", "permissions": str(VIEW)},
            ]
            self.assertEqual(bot.administrator_on(), {1})
            self.assertEqual(bot.administrator_on(), {1})
            self.assertEqual(ask.call_count, 1)

    def test_discord_down_uses_what_was_stored(self):
        self.guild.bot_is_administrator = True
        self.guild.save()
        with patch(CLIENT) as client:
            client.for_guild.return_value.get_bot_guilds_raw.side_effect = (
                RequestsConnectionError()
            )
            self.assertEqual(bot.administrator_on(), {GUILD})


@override_settings(
    DISCORD_GUILD_ID=1,
    DISCORD_CLIENT_ID="bot-client",
    DISCORD_TRIBE_BOT_REDIRECT_URL="https://api.example/tribe",
)
class GroupServerTestCase(BotPermissionsFixture):
    def setUp(self):
        super().setUp()
        self.client = Client()
        self.admin = User.objects.create(username="root", is_superuser=True)
        self.tribe = Tribe.objects.create(name="Supply", slug="supply")
        self.group = TribeGroup.objects.create(tribe=self.tribe, name="Miners")
        self.url = f"/api/tribes/groups/{self.group.pk}/external-guild"

    def connect(self, user, allow="roles,invite"):
        return self.client.get(
            f"{self.url}/bot/connect",
            {"code": connect_code(self.client, user), "allow": allow},
        )

    def back(self, guild_id):
        with patch(
            "tribes.endpoints.tribe_discord.get_tribe_discord_bot_callback"
            ".DiscordClient"
        ) as client:
            exchange = client.return_value.exchange_bot_code
            exchange.return_value = {"id": str(guild_id), "name": "Miners"}
            response = self.client.get(
                "/api/tribes/discord/bot/callback",
                {
                    "code": "abc",
                    "state": self.client.session["tribe_discord_bot"]["state"],
                    "guild_id": str(guild_id),
                },
            )
        return response, exchange

    def test_the_people_team_adds_the_bot_to_a_second_server(self):
        response = self.connect(self.admin)
        query = parse_qs(urlsplit(response["Location"]).query)
        self.assertEqual(query["permissions"], [str(VIEW | ROLES | INVITE)])
        self.assertEqual(query["redirect_uri"], ["https://api.example/tribe"])
        response, _ = self.back(5151)
        self.assertIn(
            f"/alliance/tribes/{self.tribe.pk}/{self.group.pk}/"
            "?section=external_guild&discord_bot=connected#settings",
            response["Location"],
        )
        body = self.client.get(self.url, **auth_headers(self.admin)).json()
        self.assertIn("5151", [row["id"] for row in body["guilds"]])

    def test_a_pilot_cannot(self):
        pilot = User.objects.create(username="pilot")
        self.assertEqual(self.connect(pilot).status_code, 403)

    def test_a_corporations_server_is_refused(self):
        self.corporation()
        self.connect(self.admin)
        response, exchange = self.back(GUILD)
        self.assertIn("discord_bot_error=guild_taken", response["Location"])
        exchange.assert_not_called()

    def _seat(self, permissions):
        self.guild.bot_permissions = permissions
        self.guild.save()
        binding = TribeExternalGuild.objects.create(
            tribe_group=self.group, guild=self.guild, member_role_id=9
        )
        seat = TribeExternalGuildSeat.objects.create(
            binding=binding,
            discord_user_id=123,
            invited=True,
            status=TribeExternalGuildSeat.STATUS_PRESENT,
        )
        client = MagicMock()
        with patch(
            "tribes.helpers.external_guild.client_for_binding",
            return_value=client,
        ):
            apply_seat(seat, entitled=False)
        return client

    def test_someone_who_leaves_only_loses_the_role_without_kick(self):
        client = self._seat(VIEW | ROLES | INVITE)
        client.kick_guild_member.assert_not_called()
        client.remove_user_role.assert_called_once_with(123, 9)

    def test_someone_who_leaves_is_removed_with_kick(self):
        client = self._seat(VIEW | ROLES | INVITE | KICK)
        client.kick_guild_member.assert_called_once_with(123)
