"""Celery task: post industry summary to Discord."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.test import override_settings
from django.utils import timezone

from app.test import TestCase as AppTestCase
from eveonline.models import EveCharacter
from industry.test_utils import create_industry_order
from reminders.tasks import send_industry_daily_summary


class SendIndustryDailySummaryTaskTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.character = EveCharacter.objects.create(
            character_id=991501,
            character_name="Summary Builder",
            user=self.user,
        )

    def _create_order(self, **kwargs):
        return create_industry_order(
            needed_by=(timezone.now() + timedelta(days=7)).date(),
            character=self.character,
            **kwargs,
        )

    @patch("reminders.tasks.DiscordClient")
    @override_settings(DISCORD_INDUSTRY_CHANNEL_ID=555001)
    def test_posts_message_when_channel_configured(self, mock_dc):
        self._create_order()
        mock_dc.return_value.create_message = MagicMock()
        send_industry_daily_summary()
        mock_dc.return_value.create_message.assert_called_once()
        call = mock_dc.return_value.create_message.call_args
        self.assertEqual(call.args[0], 555001)
        self.assertIn("# Industry order summary", call.args[1])

    @patch("reminders.tasks.DiscordClient")
    @override_settings(DISCORD_INDUSTRY_CHANNEL_ID=555001)
    def test_skips_when_no_active_orders(self, mock_dc):
        send_industry_daily_summary()
        mock_dc.return_value.create_message.assert_not_called()

    @patch("reminders.tasks.DiscordClient")
    @override_settings(DISCORD_INDUSTRY_CHANNEL_ID=555001)
    def test_skips_when_only_fulfilled_orders(self, mock_dc):
        self._create_order(fulfilled_at=timezone.now())
        send_industry_daily_summary()
        mock_dc.return_value.create_message.assert_not_called()

    @patch("reminders.tasks.DiscordClient")
    @override_settings(DISCORD_INDUSTRY_CHANNEL_ID=0)
    def test_skips_when_channel_unset(self, mock_dc):
        self._create_order()
        send_industry_daily_summary()
        mock_dc.return_value.create_message.assert_not_called()
