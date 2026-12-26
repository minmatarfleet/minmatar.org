"""Who can read a corporation channel that receives alliance fleets
(#3556, section 6)."""

from unittest.mock import MagicMock, patch

from django.contrib.auth.models import Group, User
from django.db import connection
from django.test.utils import CaptureQueriesContext

from app.test import TestCase
from discord.channel_exposure import check_guild
from discord.forwarding.boards import refresh_board
from discord.tasks import enforce_guild_member_policy
from discord.models import (
    DiscordBoard,
    DiscordChannel,
    DiscordChannelExposure,
    DiscordChannelForwardingRule,
    DiscordGuild,
    DiscordUser,
)
from discord.forwarding.matching import Event, Owner
from discord.testing import without_discord_group_sync
from eveonline.models import EveAlliance, EveCorporation
from groups.models import AffiliationType
from notifications.models import NotificationDelivery

GUILD = 4200
CHANNEL = 8800
VIEW = 1 << 10
OWNER_ID = 1
MEMBER_ID = 2
OUTSIDER_ID = 3
BOT_ID = 4


def member(discord_id, roles=(), bot=False):
    return {
        "user": {
            "id": str(discord_id),
            "username": f"u{discord_id}",
            "bot": bot,
        },
        "roles": [str(r) for r in roles],
    }


class ChannelExposureTest(TestCase):
    def setUp(self):
        super().setUp()
        self.guild = DiscordGuild.objects.create(guild_id=GUILD, name="Corp")
        corporation = EveCorporation.objects.create(
            corporation_id=98000001,
            name="Corp",
            alliance=EveAlliance.objects.create(
                alliance_id=99011978, name="FL33T"
            ),
            discord_guild=self.guild,
        )
        channel = DiscordChannel.objects.create(
            channel_id=CHANNEL,
            guild=self.guild,
            name="pings",
            channel_type="text",
        )
        self.rule = DiscordChannelForwardingRule.register(
            channel=channel,
            event="fleet_ping",
            owner=Owner.CORPORATION,
            corporation=corporation,
        )
        with without_discord_group_sync():
            group, _ = Group.objects.get_or_create(name="Alliance")
            AffiliationType.objects.get_or_create(
                name="Alliance", defaults={"group": group, "priority": 900}
            )
            pilot = User.objects.create(username="pilot")
            pilot.groups.add(group)
        DiscordUser.objects.create(
            id=MEMBER_ID, discord_tag="pilot", user=pilot
        )
        User.objects.create(username="root", is_superuser=True)
        self.members = [
            member(OWNER_ID),
            member(MEMBER_ID),
            member(OUTSIDER_ID),
            member(BOT_ID, bot=True),
        ]
        self.overwrites = []

    def run_check(self, *, server_fails=False, notify_for_real=False):
        client = MagicMock()
        client.get_guild_channels_raw.return_value = [
            {
                "id": str(CHANNEL),
                "name": "pings",
                "permission_overwrites": self.overwrites,
            }
        ]
        roles = [{"id": str(GUILD), "permissions": str(VIEW)}]
        server = None if server_fails else ({}, roles, OWNER_ID, self.members)
        with patch(
            "discord.channel_exposure.DiscordClient.for_guild",
            return_value=client,
        ), patch("discord.channel_exposure.read_server", return_value=server):
            if notify_for_real:
                check_guild(self.guild)
                return None
            with patch("discord.channel_exposure.notify_users") as notify:
                check_guild(self.guild)
        return notify

    def open_rows(self):
        return set(
            DiscordChannelExposure.objects.filter(
                resolved_at__isnull=True
            ).values_list("discord_id", "reason")
        )

    def test_an_unlinked_viewer_is_flagged_and_reported_once(self):
        notify = self.run_check()

        # The owner sees everything, linked or not; bots are skipped.
        self.assertEqual(
            self.open_rows(),
            {(OWNER_ID, "not_linked"), (OUTSIDER_ID, "not_linked")},
        )
        notify.assert_called_once()
        self.assertEqual(
            [p["username"] for p in notify.call_args.args[2]["people"]],
            ["u1", "u3"],
        )

        self.run_check().assert_not_called()

    def test_hiding_the_channel_resolves_and_says_so(self):
        self.run_check()
        self.overwrites = [
            {"id": str(GUILD), "type": 0, "allow": "0", "deny": str(VIEW)}
        ]

        notify = self.run_check()

        self.assertEqual(self.open_rows(), {(OWNER_ID, "not_linked")})
        self.assertEqual(
            [p["username"] for p in notify.call_args.args[2]["resolved"]],
            ["u3"],
        )

    def test_a_linked_account_outside_the_alliance_is_flagged(self):
        DiscordUser.objects.create(
            id=OUTSIDER_ID,
            discord_tag="o",
            user=User.objects.create(username="outsider"),
        )

        self.run_check()

        self.assertIn((OUTSIDER_ID, "not_alliance"), self.open_rows())

    def test_a_failed_read_changes_nothing(self):
        self.run_check()

        self.run_check(server_fails=True).assert_not_called()

        self.assertEqual(len(self.open_rows()), 2)
        self.guild.refresh_from_db()
        self.assertTrue(self.guild.exposure_check_failed)

    def test_posting_pauses_only_when_the_corporation_asked(self):
        self.run_check()
        self.rule.refresh_from_db()
        self.assertIsNone(self.rule.paused_at)

        self.guild.pause_exposed_channels = True
        self.guild.save()
        self.run_check()
        self.rule.refresh_from_db()
        self.assertIsNotNone(self.rule.paused_at)

        self.members = [member(MEMBER_ID)]
        self.run_check()
        self.rule.refresh_from_db()
        self.assertIsNone(self.rule.paused_at)

    def test_the_pause_takes_the_schedule_message_down(self):
        schedule = DiscordChannelForwardingRule.register(
            channel=self.rule.channel,
            event=Event.FLEET_SCHEDULE,
            owner=Owner.CORPORATION,
            corporation=self.rule.corporation,
        )
        DiscordBoard.objects.create(
            channel_id=CHANNEL, event=Event.FLEET_SCHEDULE, message_id=7001
        )
        self.guild.pause_exposed_channels = True
        self.guild.save()

        with patch("discord.forwarding.queue.on_commit_enqueue") as enqueue:
            self.run_check()

        self.assertIn(
            (CHANNEL, Event.FLEET_SCHEDULE.value),
            [call.args[1] for call in enqueue.call_args_list],
        )
        schedule.refresh_from_db()
        self.assertEqual("exposed", schedule.paused_reason)
        client = MagicMock()
        refresh_board(CHANNEL, Event.FLEET_SCHEDULE, client)
        client.delete_message.assert_called_once_with(CHANNEL, 7001)

    def test_a_corporation_outside_the_alliance_is_not_checked(self):
        EveCorporation.objects.update(alliance=None)

        self.run_check().assert_not_called()

        self.assertEqual(self.open_rows(), set())

    def test_leaving_the_alliance_releases_a_pause(self):
        self.guild.pause_exposed_channels = True
        self.guild.save()
        self.run_check()
        self.rule.refresh_from_db()
        self.assertIsNotNone(self.rule.paused_at)

        EveCorporation.objects.update(alliance=None)
        self.run_check()

        self.rule.refresh_from_db()
        self.assertIsNone(self.rule.paused_at)

    def test_every_superuser_gets_their_own_message(self):
        User.objects.create(username="root2", is_superuser=True)

        with patch("notifications.service._enqueue_delivery"):
            self.run_check(notify_for_real=True)

        self.assertEqual(
            NotificationDelivery.objects.filter(
                notification_type="discord.channel_exposure", channel="discord"
            )
            .values("user")
            .distinct()
            .count(),
            2,
        )

    def test_a_viewer_who_comes_back_is_reported_again(self):
        self.run_check()
        self.overwrites = [
            {"id": str(GUILD), "type": 0, "allow": "0", "deny": str(VIEW)}
        ]
        self.run_check()
        self.overwrites = []

        notify = self.run_check()

        # The server owner sees it throughout; only u3 came back.
        self.assertEqual(
            [p["username"] for p in notify.call_args.args[2]["people"]],
            ["u3"],
        )

    def test_the_hourly_check_writes_nothing_when_nothing_changed(self):
        self.members += [member(100 + n) for n in range(30)]
        self.run_check()

        with CaptureQueriesContext(connection) as again:
            self.run_check()
        self.members += [member(200 + n) for n in range(30)]
        with CaptureQueriesContext(connection) as more:
            self.run_check()

        writes = [
            q
            for q in again.captured_queries
            if "discord_discordchannelexposure" in q["sql"]
            and q["sql"].startswith(("INSERT", "UPDATE"))
        ]
        # Only the one statement that resolves rows of unchecked channels.
        self.assertLessEqual(len(writes), 1)
        self.assertFalse([w for w in writes if w["sql"].startswith("INSERT")])
        # Thirty more viewers cost no extra query.
        self.assertLessEqual(len(more), len(again) + 3)

    def test_the_exposure_check_runs_even_when_the_member_pass_fails(self):
        with patch(
            "discord.guild_access.enforce_member_policies",
            side_effect=RuntimeError("one server broke"),
        ), patch("discord.channel_exposure.check_channel_exposure") as check:
            with self.assertRaises(RuntimeError):
                enforce_guild_member_policy(None)
        check.assert_called_once()

    def test_a_pause_turned_off_during_the_read_is_not_set_again(self):
        self.guild.pause_exposed_channels = True
        self.guild.save()
        stale = DiscordGuild.objects.get(pk=self.guild.pk)
        DiscordGuild.objects.filter(pk=self.guild.pk).update(
            pause_exposed_channels=False
        )
        self.guild = stale

        self.run_check()

        self.rule.refresh_from_db()
        self.assertIsNone(self.rule.paused_at)
