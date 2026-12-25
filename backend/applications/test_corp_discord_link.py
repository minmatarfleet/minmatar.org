"""The corporation's Discord link reaches the applicant on acceptance only."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db.models import signals
from django.utils import timezone

from app.test import TestCase
from applications.discord import (
    application_starter_message,
    notify_application_accepted,
    notify_application_joined,
)
from applications.models import EveCorporationApplication
from discord.models import DiscordGuild, DiscordUser
from eveonline.models import EveCorporation

PASTED = "https://discord.gg/pasted"
BOT = "https://discord.gg/botcode"


class CorporationDiscordLinkTest(TestCase):
    def setUp(self):
        super().setUp()
        signals.post_save.disconnect(
            sender=EveCorporation,
            dispatch_uid="eve_corporation_post_save",
        )
        self.corporation = EveCorporation.objects.create(
            corporation_id=123,
            name="Test Corporation",
            discord_invite_url=PASTED,
        )
        user = User.objects.create(username="applicant")
        DiscordUser.objects.create(id=1, discord_tag="Applicant", user=user)
        self.application = EveCorporationApplication(
            user=user,
            corporation_id=123,
            description="Test application",
            discord_thread_id=555,
        )
        discord_patch = patch("applications.discord.discord")
        self.discord_mock = discord_patch.start()
        self.addCleanup(discord_patch.stop)

    def _posted(self, notify):
        notify(self.application)
        return self.discord_mock.create_message.call_args.kwargs["message"]

    def _connect_bot(self):
        self.corporation.discord_guild = DiscordGuild.objects.create(
            guild_id=42, name="Test server", is_active=True
        )
        self.corporation.discord_bot_status = EveCorporation.DISCORD_BOT_OK
        self.corporation.discord_bot_invite_code = "botcode"
        self.corporation.discord_bot_invite_expires_at = (
            timezone.now() + timedelta(days=5)
        )
        self.corporation.save()

    def test_accepted_notice_has_the_link(self):
        message = self._posted(notify_application_accepted)
        self.assertIn(f"Join the Test Corporation Discord: {PASTED}", message)

    def test_joined_notice_has_the_link(self):
        message = self._posted(notify_application_joined)
        self.assertIn(PASTED, message)

    def test_first_post_has_no_link(self):
        message = application_starter_message(self.application)
        self.assertNotIn("discord.gg", message)

    def test_dead_link_is_left_out(self):
        self.corporation.discord_invite_status = (
            EveCorporation.DISCORD_INVITE_DEAD
        )
        self.corporation.save()
        message = self._posted(notify_application_accepted)
        self.assertNotIn("Discord:", message)

    def test_no_link_adds_no_line(self):
        self.corporation.discord_invite_url = ""
        self.corporation.save()
        message = self._posted(notify_application_accepted)
        self.assertNotIn("Discord:", message)

    def test_pasted_link_wins_over_the_bots_expiring_one(self):
        self._connect_bot()
        message = self._posted(notify_application_accepted)
        self.assertIn(PASTED, message)
        self.assertNotIn(BOT, message)

    def test_bot_link_points_to_the_corporation_page_too(self):
        self.corporation.discord_invite_url = ""
        self._connect_bot()
        message = self._posted(notify_application_accepted)
        self.assertIn(BOT, message)
        self.assertIn("/alliance/corporations/test-corporation/", message)
