"""Timerboards and intel channels come from rules (#3556)."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.utils import timezone

from app.test import TestCase
from campaigns.models import CampaignDiscordLink, CampaignStatus
from campaigns.services import discord_posts
from campaigns.services.channel_boards import timerboard_standing
from campaigns.tests.helpers import make_campaign
from discord.forwarding import boards, registry
from discord.forwarding.matching import Owner
from discord.models import DiscordChannelForwardingRule

SHARED = 700
THEIRS = 701


class ChannelTimerboardTest(TestCase):
    def setUp(self):
        super().setUp()
        self.campaign = make_campaign(coordination_timers_channel_id=SHARED)
        self.client = MagicMock()
        self.client.get_current_user.return_value = {"id": "1"}
        self.client.get_messages.return_value = []
        self.client.create_message.return_value.json.return_value = {
            "id": "900"
        }

    def _refresh(self, channel_id=SHARED):
        boards.refresh_board(channel_id, "timerboard", self.client)

    def _content(self):
        return self.client.create_message.call_args.kwargs["payload"]

    def test_two_campaigns_on_one_channel_share_one_message(self):
        other = make_campaign(
            slug="other",
            short_code="OTH",
            name="Other War",
            coordination_timers_channel_id=SHARED,
        )

        self._refresh()

        self.client.create_message.assert_called_once()
        payload = self._content()
        self.assertIn(f"## {self.campaign.name} · Timers", payload["content"])
        self.assertIn(f"## {other.name} · Timers", payload["content"])
        self.assertLessEqual(len(payload["content"]), 2000)
        self.assertEqual(len(payload["components"][0]["components"]), 2)

    def test_the_updated_time_alone_does_not_edit(self):
        self._refresh()
        later = timezone.now() + timedelta(minutes=15)
        with patch("django.utils.timezone.now", return_value=later):
            self._refresh()

        self.client.update_message.assert_not_called()

    def test_a_draft_campaign_posts_to_its_own_server_only(self):
        CampaignDiscordLink.objects.create(
            campaign=self.campaign,
            guild_id=555,
            timers_channel_id=THEIRS,
            intel_channel_id=THEIRS,
        )
        self.campaign.status = CampaignStatus.DRAFT
        self.campaign.save()

        self._refresh(THEIRS)

        self.client.create_message.assert_not_called()
        self.assertEqual(
            discord_posts.destinations(
                self.campaign, discord_posts.INTEL, "timers"
            ),
            [],
        )

    def test_intel_goes_only_to_channels_registered_for_the_topic(self):
        self.campaign.coordination_intel_channel_id = SHARED
        self.campaign.save()
        row = DiscordChannelForwardingRule.objects.get(event="structure_intel")
        row.delete()

        def channels(topic):
            found = discord_posts.destinations(
                self.campaign, discord_posts.INTEL, topic
            )
            return [destination.channel_id for destination in found]

        self.assertEqual(channels("timers"), [SHARED])
        self.assertEqual(channels("structures"), [])

    def test_an_alliance_timerboard_stops_outside_the_campaign(self):
        row = DiscordChannelForwardingRule.objects.get()
        row.owner = Owner.ALLIANCE
        row.save()
        for status, standing in (
            (CampaignStatus.ACTIVE, registry.LIVE),
            (CampaignStatus.DRAFT, registry.REVOKED),
            (CampaignStatus.COMPLETED, registry.FROZEN),
        ):
            with self.subTest(status=status):
                row.campaign.status = status
                self.assertEqual(timerboard_standing(row), standing)
