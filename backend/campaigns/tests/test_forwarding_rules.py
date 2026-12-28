"""Forwarding rules follow the campaign settings, and every schedule
trigger refreshes the registered channels (#3556)."""

from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.utils import timezone

from app.test import TestCase
from campaigns.models import Campaign
from campaigns.services.discord_posts import queue_board_refresh
from campaigns.services.forwarding_rules import (
    campaign_channels,
    set_campaign_channels,
)
from campaigns.tasks import refresh_campaign_boards
from campaigns.tests.helpers import make_link
from discord import tasks as discord_tasks
from discord.channels import admin_picker_guilds
from discord.forwarding import boards
from discord.forwarding.matching import Event, Owner
from discord.forwarding.queue import queue_schedule_boards
from discord.models import (
    DiscordBoard,
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
)
from tribes.models import Tribe, TribeExternalGuild, TribeGroup


class ForwardingRuleSyncTest(TestCase):
    def setUp(self):
        super().setUp()
        now = timezone.now()
        self.campaign = Campaign.objects.create(
            slug="reg",
            short_code="REG",
            name="Reg",
            status="active",
            start_at=now,
            end_at=now + timedelta(days=7),
        )

    def _channels(self, owner):
        return set(
            DiscordChannelForwardingRule.objects.filter(
                owner=owner
            ).values_list("event", "channel__channel_id")
        )

    def test_a_picked_channel_is_a_rule(self):
        self.campaign.coordination_guild_id = 900_355_650
        self.campaign.save()
        set_campaign_channels(self.campaign, {"schedule": 11, "fleets": 12})
        self.assertEqual(
            self._channels("campaign_coordination"),
            {("fleet_schedule", 11), ("fleet_ping", 12)},
        )

        set_campaign_channels(self.campaign, {"schedule": 13, "fleets": None})
        self.assertEqual(
            self._channels("campaign_coordination"), {("fleet_schedule", 13)}
        )

    def test_a_busy_board_does_not_stop_the_periodic_refresh(self):
        set_campaign_channels(self.campaign, {"schedule": 17, "timers": 18})

        with patch(
            "discord.forwarding.boards.refresh_board",
            return_value=boards.BUSY,
        ), patch.object(discord_tasks.refresh_board, "apply_async") as queued:
            with self.captureOnCommitCallbacks(execute=True):
                refresh_campaign_boards()

        self.assertEqual(
            {call.kwargs["args"][0] for call in queued.call_args_list},
            {17, 18},
        )

    def test_channels_on_our_own_server(self):
        # Settings stores no server id for the alliance server.
        set_campaign_channels(self.campaign, {"schedule": 14})
        self.assertEqual(
            self._channels("campaign_coordination"), {("fleet_schedule", 14)}
        )
        row = DiscordChannelForwardingRule.objects.get()
        self.assertEqual(row.channel.guild.guild_id, settings.DISCORD_GUILD_ID)

    def test_a_linked_servers_rules_go_with_its_link(self):
        link = make_link(
            campaign=self.campaign,
            guild_id=900_355_651,
            guild_name="Ally",
            channels={"schedule": 21},
        )
        self.assertEqual(
            self._channels("campaign_ally"), {("fleet_schedule", 21)}
        )
        link.delete()
        self.assertEqual(self._channels("campaign_ally"), set())

    def test_ally_channels_stay_out_of_the_alliance_pickers(self):
        make_link(
            campaign=self.campaign,
            guild_id=900_355_652,
            channels={"schedule": 22},
        )
        self.assertFalse(
            admin_picker_guilds().filter(guild_id=900_355_652).exists()
        )

    def test_an_intel_channel_gets_a_rule_per_kind(self):
        set_campaign_channels(self.campaign, {"intel": 41})
        self.assertEqual(
            self._channels("campaign_coordination"),
            {("structure_intel", 41), ("timer_intel", 41)},
        )

    def test_schedule_triggers_refresh_every_registered_channel(self):
        self.campaign.coordination_guild_id = 900_355_653
        self.campaign.save()
        set_campaign_channels(self.campaign, {"schedule": 31})
        # A channel no longer registered still has a message to remove.
        DiscordBoard.objects.create(channel_id=32, event=Event.FLEET_SCHEDULE)

        with patch.object(
            discord_tasks.refresh_board, "apply_async"
        ) as queued:
            with self.captureOnCommitCallbacks(execute=True):
                queue_schedule_boards()
        self.assertEqual(
            {call.kwargs["args"][0] for call in queued.call_args_list},
            {31, 32},
        )

    def test_a_tribe_server_with_a_campaign_channel_stays_in_the_pickers(self):
        guild = DiscordGuild.objects.create(guild_id=900_355_653, name="F")
        tribe = Tribe.objects.create(name="Fish", slug="fish")
        group = TribeGroup.objects.create(tribe=tribe, name="Fishermen")
        TribeExternalGuild.objects.create(
            tribe_group=group, guild=guild, member_role_id=1
        )
        self.campaign.coordination_guild_id = guild.guild_id
        self.campaign.save()
        set_campaign_channels(self.campaign, {"schedule": 23})
        self.assertTrue(admin_picker_guilds().filter(pk=guild.pk).exists())

    def test_a_board_refresh_queues_the_channel_boards_directly(self):
        set_campaign_channels(self.campaign, {"schedule": 46})
        with patch("discord.tasks.refresh_board.apply_async") as queued:
            with self.captureOnCommitCallbacks(execute=True):
                queue_board_refresh(self.campaign.pk, "schedule")
        self.assertEqual(
            queued.call_args.kwargs["args"], (46, "fleet_schedule")
        )

    def test_moving_one_channel_leaves_the_others_and_their_pause(self):
        set_campaign_channels(self.campaign, {"schedule": 51, "fleets": 52})
        DiscordChannelForwardingRule.objects.filter(event="fleet_ping").update(
            paused_at=timezone.now()
        )
        set_campaign_channels(self.campaign, {"schedule": 53, "fleets": 52})
        self.assertEqual(
            campaign_channels(self.campaign), {"schedule": 53, "fleets": 52}
        )
        self.assertIsNotNone(
            DiscordChannelForwardingRule.objects.get(
                event="fleet_ping"
            ).paused_at
        )

    def test_another_owners_rule_for_the_campaign_is_not_its_channel(self):
        guild, _ = DiscordGuild.objects.get_or_create(
            guild_id=settings.DISCORD_GUILD_ID, defaults={"name": "Ours"}
        )
        DiscordChannelForwardingRule.register(
            channel=DiscordChannel.objects.create(
                channel_id=61, guild=guild, name="war", channel_type="text"
            ),
            event=Event.FLEET_PING,
            owner=Owner.ALLIANCE,
            campaign=self.campaign,
        )
        self.assertEqual(campaign_channels(self.campaign), {})
        set_campaign_channels(self.campaign, {"fleets": None})
        self.assertEqual(self._channels("alliance"), {("fleet_ping", 61)})
