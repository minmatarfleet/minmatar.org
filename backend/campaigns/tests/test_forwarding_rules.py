"""Forwarding rules follow the campaign settings, and every schedule
trigger refreshes the registered channels (#3556)."""

from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.test import TestCase
from campaigns.services.discord_posts import queue_board_refresh
from campaigns.services.forwarding_rules import sync_all
from campaigns.models import Campaign, CampaignDiscordLink
from campaigns.tasks import (
    refresh_campaign_board,
    refresh_campaign_boards,
)
from discord import tasks as discord_tasks
from discord.channels import admin_picker_guilds
from discord.forwarding import boards
from discord.forwarding.matching import Event
from discord.models import (
    DiscordBoard,
    DiscordChannelForwardingRule,
    DiscordGuild,
)
from fleets.tasks import update_fleet_schedule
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

    def test_coordination_settings_are_mirrored(self):
        self.campaign.coordination_guild_id = 900_355_650
        self.campaign.coordination_schedule_channel_id = 11
        self.campaign.coordination_fleets_channel_id = 12
        self.campaign.save()
        self.assertEqual(
            self._channels("campaign_coordination"),
            {("fleet_schedule", 11), ("fleet_ping", 12)},
        )

        self.campaign.coordination_schedule_channel_id = 13
        self.campaign.coordination_fleets_channel_id = None
        self.campaign.save()
        self.assertEqual(
            self._channels("campaign_coordination"), {("fleet_schedule", 13)}
        )

    def test_a_stale_status_save_does_not_move_a_rule_back(self):
        self.campaign.coordination_guild_id = 900_355_650
        self.campaign.coordination_schedule_channel_id = 11
        self.campaign.save()
        stale = Campaign.objects.get(pk=self.campaign.pk)
        self.campaign.coordination_schedule_channel_id = 12
        self.campaign.save(update_fields=["coordination_schedule_channel_id"])

        stale.status = "paused"
        stale.save(update_fields=["status"])

        self.assertEqual(
            [12],
            list(
                DiscordChannelForwardingRule.objects.filter(
                    campaign=self.campaign
                ).values_list("channel__channel_id", flat=True)
            ),
        )

    def test_an_edit_that_skipped_the_save_signal_is_caught_up(self):
        self.campaign.coordination_schedule_channel_id = 15
        self.campaign.save()
        # As the previous release does while a deploy rolls out.
        Campaign.objects.filter(pk=self.campaign.pk).update(
            coordination_schedule_channel_id=16
        )

        sync_all()

        self.assertEqual(
            self._channels("campaign_coordination"), {("fleet_schedule", 16)}
        )

    def test_a_busy_board_does_not_stop_the_periodic_refresh(self):
        self.campaign.coordination_schedule_channel_id = 17
        self.campaign.coordination_timers_channel_id = 18
        self.campaign.save()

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

    def test_channels_on_our_own_server_are_mirrored(self):
        # Settings stores no server id for the alliance server.
        self.campaign.coordination_schedule_channel_id = 14
        self.campaign.save()
        self.assertEqual(
            self._channels("campaign_coordination"), {("fleet_schedule", 14)}
        )
        row = DiscordChannelForwardingRule.objects.get()
        self.assertEqual(row.channel.guild.guild_id, settings.DISCORD_GUILD_ID)

    def test_a_linked_server_is_mirrored_and_removed_with_its_link(self):
        link = CampaignDiscordLink.objects.create(
            campaign=self.campaign,
            guild_id=900_355_651,
            guild_name="Ally",
            schedule_channel_id=21,
        )
        self.assertEqual(
            self._channels("campaign_ally"), {("fleet_schedule", 21)}
        )
        link.delete()
        self.assertEqual(self._channels("campaign_ally"), set())

    def test_ally_channels_stay_out_of_the_alliance_pickers(self):
        CampaignDiscordLink.objects.create(
            campaign=self.campaign,
            guild_id=900_355_652,
            schedule_channel_id=22,
        )
        self.assertFalse(
            admin_picker_guilds().filter(guild_id=900_355_652).exists()
        )

    def test_an_intel_channel_gets_a_rule_per_kind(self):
        self.campaign.coordination_intel_channel_id = 41
        self.campaign.save()
        self.assertEqual(
            self._channels("campaign_coordination"),
            {("structure_intel", 41), ("timer_intel", 41)},
        )

    def test_the_catch_up_costs_nothing_for_campaigns_without_channels(self):
        self.campaign.coordination_schedule_channel_id = 42
        self.campaign.save()
        with CaptureQueriesContext(connection) as before:
            sync_all()
        now = timezone.now()
        for number in range(3):
            Campaign.objects.create(
                slug=f"quiet-{number}",
                short_code=f"Q{number}",
                name="Quiet",
                start_at=now,
                end_at=now + timedelta(days=7),
            )
        with CaptureQueriesContext(connection) as after:
            sync_all()
        self.assertEqual(len(after), len(before))

    def test_the_catch_up_removes_rules_of_a_cleared_campaign(self):
        self.campaign.coordination_schedule_channel_id = 43
        self.campaign.save()
        Campaign.objects.filter(pk=self.campaign.pk).update(
            coordination_schedule_channel_id=None
        )
        sync_all()
        self.assertEqual(self._channels("campaign_coordination"), set())

    def test_schedule_triggers_refresh_every_registered_channel(self):
        self.campaign.coordination_guild_id = 900_355_653
        self.campaign.coordination_schedule_channel_id = 31
        self.campaign.save()
        # A channel no longer registered still has a message to remove.
        DiscordBoard.objects.create(channel_id=32, event=Event.FLEET_SCHEDULE)

        for trigger in (
            update_fleet_schedule,
            lambda: refresh_campaign_board(self.campaign.id, "schedule"),
        ):
            with patch.object(
                discord_tasks.refresh_board, "apply_async"
            ) as queued:
                with self.captureOnCommitCallbacks(execute=True):
                    trigger()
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
        self.campaign.coordination_schedule_channel_id = 23
        self.campaign.save()
        self.assertTrue(admin_picker_guilds().filter(pk=guild.pk).exists())

    def test_the_catch_up_skips_finished_campaigns(self):
        self.campaign.coordination_schedule_channel_id = 44
        self.campaign.save()
        Campaign.objects.filter(pk=self.campaign.pk).update(
            status="completed", coordination_schedule_channel_id=45
        )
        sync_all()
        self.assertEqual(
            self._channels("campaign_coordination"), {("fleet_schedule", 44)}
        )

    def test_a_board_refresh_queues_the_channel_boards_directly(self):
        self.campaign.coordination_schedule_channel_id = 46
        self.campaign.save()
        with patch("discord.tasks.refresh_board.apply_async") as queued:
            with self.captureOnCommitCallbacks(execute=True):
                queue_board_refresh(self.campaign.pk, "schedule")
        self.assertEqual(
            queued.call_args.kwargs["args"], (46, "fleet_schedule")
        )
