"""Timerboards and intel channels come from rules (#3556)."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.utils import timezone

from app.test import TestCase
from campaigns.models import (
    CampaignDiscordLink,
    CampaignStatus,
    CampaignStructure,
)
from campaigns.services import discord_posts
from campaigns.services.channel_boards import timerboard_standing
from campaigns.services.forwarding_rules import set_campaign_channels
from campaigns.tests.helpers import make_campaign
from campaigns.tests.helpers import make_link
from discord.forwarding import boards, registry
from discord.forwarding.matching import Owner
from discord.models import DiscordChannelForwardingRule
from structures.models import EveStructureTimer

SHARED = 700
THEIRS = 701


class ChannelTimerboardTest(TestCase):
    def setUp(self):
        super().setUp()
        self.campaign = make_campaign(channels={"timers": SHARED})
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
            channels={"timers": SHARED},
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
        make_link(
            campaign=self.campaign,
            guild_id=555,
            channels={"timers": THEIRS, "intel": THEIRS},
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
        set_campaign_channels(self.campaign, {"intel": SHARED})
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

    def _every_timer_rule(self):
        row = DiscordChannelForwardingRule.objects.get()
        row.owner = Owner.ALLIANCE
        row.campaign = None
        row.save()
        return row

    def _timer(self, name, hours, **fields):
        return EveStructureTimer.objects.create(
            name=name,
            state="armor",
            type="astrahus",
            timer=timezone.now() + timedelta(hours=hours),
            system_name="Sosala",
            alliance_name="Enemies",
            **fields,
        )

    def test_an_alliance_board_shows_every_upcoming_timer(self):
        self.assertEqual(
            timerboard_standing(self._every_timer_rule()), registry.LIVE
        )
        self._timer("Later", 5)
        self._timer("Ours", 2, campaign=self.campaign)
        self._timer("Passed", -1)

        self._refresh()

        content = self._content()["content"]
        self.assertTrue(content.startswith("## Alliance · Timers\n"))
        self.assertLess(content.index("Ours"), content.index("Later"))
        self.assertIn("Enemies", content)
        self.assertNotIn("Passed", content)
        self.assertIn("/universe/#timers", str(self._content()["components"]))

    def test_an_alliance_board_tells_nothing_a_campaign_keeps(self):
        self._every_timer_rule()
        self.campaign.undisclosed = True
        self.campaign.save()
        timer = self._timer("Keepout", 2, campaign=self.campaign)
        CampaignStructure.objects.create(
            campaign=self.campaign,
            timer=timer,
            name="Recon name",
            corporation_name="Recon corp",
            structure_type="astrahus",
            solar_system_id=1,
        )

        self._refresh()

        payload = str(self._content())
        self.assertIn("Keepout", payload)
        for secret in (self.campaign.name, self.campaign.slug, "Recon"):
            self.assertNotIn(secret, payload)

    def test_an_empty_alliance_board_says_so(self):
        self._every_timer_rule()
        self._refresh()
        self.assertIn("No upcoming timers.", self._content()["content"])

    def test_many_timers_stay_inside_one_message(self):
        self._every_timer_rule()
        for number in range(60):
            self._timer(f"Structure {number}", number + 1)

        self._refresh()

        content = self._content()["content"]
        self.assertLessEqual(len(content), 2000)
        self.assertRegex(content, r"…and \d+ more")

    def test_a_timer_with_no_campaign_refreshes_the_board(self):
        self._every_timer_rule()
        with patch("discord.tasks.refresh_board.apply_async") as queued:
            with self.captureOnCommitCallbacks(execute=True):
                timer = self._timer("New", 2)
            self.assertEqual(
                queued.call_args.kwargs["args"], (SHARED, "timerboard")
            )
            queued.reset_mock()
            with self.captureOnCommitCallbacks(execute=True):
                timer.delete()
            queued.assert_called_once()

    def test_an_undisclosed_campaign_stays_off_alliance_channels(self):
        row = DiscordChannelForwardingRule.objects.get()
        self.campaign.undisclosed = True
        self.campaign.save()
        row.refresh_from_db()
        self.assertEqual(timerboard_standing(row), registry.LIVE)
        row.owner = Owner.ALLIANCE
        self.assertEqual(timerboard_standing(row), registry.REVOKED)
