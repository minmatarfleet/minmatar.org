"""The one message a channel keeps edited (#3556, table E)."""

from unittest.mock import MagicMock, patch

from celery.exceptions import Retry
from django.utils import timezone
from requests import HTTPError

from app.test import TestCase
from campaigns.tests.helpers import make_campaign
from discord import tasks
from discord.channel_exposure import PAUSED_REASON
from discord.models import (
    DiscordBoard,
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
)
from discord.forwarding import boards, registry
from discord.forwarding.matching import Event, Owner

CHANNEL = 902
BOT = "42"


class BoardTest(TestCase):
    def setUp(self):
        super().setUp()
        guild = DiscordGuild.objects.create(guild_id=900_355_640, name="G")
        channel = DiscordChannel.objects.create(
            channel_id=CHANNEL, guild=guild, name="s", channel_type="text"
        )
        self.row = DiscordChannelForwardingRule.register(
            channel=channel, event=Event.FLEET_SCHEDULE, owner=Owner.ALLIANCE
        )
        self.content = "## Fleet Schedule\nfirst"
        builder = patch.dict(
            registry.BUILDERS,
            {Event.FLEET_SCHEDULE: lambda rows: {"content": self.content}},
        )
        builder.start()
        self.addCleanup(builder.stop)
        self.client = MagicMock()
        self.client.get_messages.return_value = []
        self.client.get_current_user.return_value = {"id": BOT}
        self.client.create_message.return_value.json.return_value = {
            "id": "7001"
        }

    def _refresh(self):
        return boards.refresh_board(CHANNEL, Event.FLEET_SCHEDULE, self.client)

    def test_posts_once_then_only_edits_changed_content(self):
        self._refresh()
        self._refresh()
        self.client.create_message.assert_called_once()
        self.client.update_message.assert_not_called()

        self.content = "## Fleet Schedule\nsecond"
        self._refresh()
        self.client.update_message.assert_called_once()
        self.row.refresh_from_db()
        self.assertIsNotNone(self.row.last_posted_at)

    def test_first_post_removes_only_the_bots_old_schedules(self):
        self.client.get_messages.return_value = [
            {"id": "1", "author": {"id": BOT}, "content": "## Fleet Schedule"},
            {"id": "2", "author": {"id": BOT}, "content": "Form up now"},
            {"id": "3", "author": {"id": "9"}, "content": "## Fleet Schedule"},
        ]
        self._refresh()
        self.client.delete_message.assert_called_once_with(CHANNEL, "1")

    def test_a_message_deleted_by_hand_is_posted_again(self):
        self._refresh()
        self.client.update_message.side_effect = HTTPError(
            response=MagicMock(status_code=404)
        )
        self.content = "## Fleet Schedule\nsecond"
        self._refresh()
        self.assertEqual(self.client.create_message.call_count, 2)

    def test_a_failure_is_recorded_and_the_claim_released(self):
        self.client.create_message.side_effect = HTTPError("403 Forbidden")
        self._refresh()
        self.row.refresh_from_db()
        self.assertEqual(self.row.last_error, "error")
        self.assertIsNone(DiscordBoard.objects.get().sending_at)

    def test_a_bug_building_the_message_is_raised_not_blamed_on_the_channel(
        self,
    ):
        def broken(rows):
            raise ValueError("bug")

        with patch.dict(registry.BUILDERS, {Event.FLEET_SCHEDULE: broken}):
            with self.assertRaises(ValueError):
                self._refresh()
        self.row.refresh_from_db()
        self.assertEqual(self.row.last_error, "")
        self.assertFalse(
            DiscordBoard.objects.filter(sending_at__isnull=False).exists()
        )

    def test_a_claimed_board_is_left_to_its_sender(self):
        DiscordBoard.objects.create(
            channel_id=CHANNEL,
            event=Event.FLEET_SCHEDULE,
            sending_at=timezone.now(),
        )
        self.assertEqual(self._refresh(), boards.BUSY)
        self.client.create_message.assert_not_called()

    def test_removing_the_last_rule_deletes_the_message(self):
        self._refresh()
        self.row.delete()
        self._refresh()
        self.client.delete_message.assert_called_once_with(CHANNEL, 7001)
        self.assertFalse(DiscordBoard.objects.exists())

    def test_a_paused_channel_keeps_its_message_untouched(self):
        self._refresh()
        self.row.paused_at = timezone.now()
        self.row.save()
        self.content = "## Fleet Schedule\nsecond"
        self._refresh()
        self.client.update_message.assert_not_called()
        self.assertTrue(DiscordBoard.objects.exists())

    def test_an_exposure_pause_removes_the_message_until_it_lifts(self):
        self._refresh()
        self.row.paused_at = timezone.now()
        self.row.paused_reason = PAUSED_REASON
        self.row.save()
        self._refresh()
        self.client.delete_message.assert_called_once_with(CHANNEL, 7001)
        self.assertFalse(DiscordBoard.objects.exists())

        self.row.paused_at = None
        self.row.paused_reason = ""
        self.row.save()
        self._refresh()
        self.assertEqual(self.client.create_message.call_count, 2)

    def test_the_task_retries_when_the_board_is_busy(self):
        with patch.object(
            boards, "refresh_board", return_value=boards.BUSY
        ), patch.object(
            tasks.refresh_board, "retry", side_effect=Retry()
        ) as retry:
            with self.assertRaises(Retry):
                tasks.refresh_board(CHANNEL, Event.FLEET_SCHEDULE)
        retry.assert_called_once_with(countdown=10)

    def test_revoked_rules_remove_the_board(self):
        self._refresh()
        with patch.dict(
            registry.STANDINGS,
            {Event.FLEET_SCHEDULE: lambda row: registry.REVOKED},
        ):
            self._refresh()
        self.client.delete_message.assert_called_once_with(CHANNEL, 7001)
        self.assertFalse(DiscordBoard.objects.exists())

    def test_a_revoked_rule_leaves_no_content_beside_a_paused_one(
        self,
    ):
        self._refresh()
        paused = DiscordChannelForwardingRule.register(
            channel=self.row.channel,
            event=Event.FLEET_SCHEDULE,
            owner=Owner.CAMPAIGN_COORDINATION,
            campaign=make_campaign(),
        )
        paused.paused_at = timezone.now()
        paused.save()
        with patch.dict(
            registry.STANDINGS,
            {
                Event.FLEET_SCHEDULE: lambda row: (
                    registry.LIVE if row.pk == paused.pk else registry.REVOKED
                )
            },
        ):
            self._refresh()
        self.client.delete_message.assert_called_once_with(CHANNEL, 7001)

    def test_a_message_that_could_not_be_removed_is_tried_again(self):
        self._refresh()
        self.row.delete()
        self.client.delete_message.side_effect = HTTPError(
            response=MagicMock(status_code=500)
        )
        self._refresh()
        self.assertTrue(DiscordBoard.objects.exists())

        self.client.delete_message.side_effect = None
        self._refresh()
        self.assertFalse(DiscordBoard.objects.exists())

    def test_a_board_being_sent_is_not_removed_under_its_sender(self):
        self._refresh()
        self.row.delete()
        DiscordBoard.objects.update(sending_at=timezone.now())

        self.assertEqual(self._refresh(), boards.BUSY)
        self.client.delete_message.assert_not_called()
        self.assertTrue(DiscordBoard.objects.exists())

    def test_a_finished_campaigns_board_is_left_as_it_was(self):
        self._refresh()
        self.content = "## Fleet Schedule\nsecond"
        with patch.dict(
            registry.STANDINGS,
            {Event.FLEET_SCHEDULE: lambda row: registry.FROZEN},
        ):
            self._refresh()
        self.client.update_message.assert_not_called()
        self.client.delete_message.assert_not_called()
        self.assertTrue(DiscordBoard.objects.exists())

    def test_first_timerboard_post_removes_the_old_timerboards(self):
        old = {"author": {"id": BOT}, "content": "## War · Timers\n- one"}
        self.assertTrue(boards.is_old_board(Event.TIMERBOARD, old["content"]))
        self.assertFalse(
            boards.is_old_board(Event.TIMERBOARD, "## Fleet Schedule")
        )
