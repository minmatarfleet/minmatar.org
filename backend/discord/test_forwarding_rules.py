"""Stored channel registrations (issue #3556)."""

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction

from app.test import TestCase
from discord.models import (
    DiscordBoard,
    DiscordChannel,
    DiscordChannelSubscription,
    DiscordGuild,
)
from discord.forwarding.matching import Owner

Purpose = DiscordChannelSubscription.Purpose


class SubscriptionModelTest(TestCase):
    def setUp(self):
        super().setUp()
        guild = DiscordGuild.objects.create(
            guild_id=900_355_601, name="Dev Alliance"
        )
        self.channel = DiscordChannel.objects.create(
            channel_id=10, guild=guild, name="schedule", channel_type="text"
        )

    def _register(self, **fields):
        return DiscordChannelSubscription.register(
            channel=self.channel,
            purpose=Purpose.SCHEDULE,
            owner=Owner.ALLIANCE,
            **fields,
        )

    def test_registering_the_same_thing_twice_updates_it(self):
        first = self._register()
        user = User.objects.create(username="admin")
        second = self._register(registered_by=user)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(second.registered_by, user)
        self.assertEqual(DiscordChannelSubscription.objects.count(), 1)

    def test_a_filter_change_narrows_the_same_registration(self):
        self._register()
        narrowed = self._register(own_fleets_only=True)
        self.assertTrue(narrowed.own_fleets_only)
        self.assertEqual(DiscordChannelSubscription.objects.count(), 1)

    def test_leaving_a_filter_out_clears_it(self):
        self._register(own_fleets_only=True)
        self.assertFalse(self._register().own_fleets_only)

    def test_one_board_per_channel_and_purpose(self):
        DiscordBoard.objects.create(channel_id=10, purpose=Purpose.SCHEDULE)
        DiscordBoard.objects.create(channel_id=10, purpose=Purpose.TIMERBOARD)
        with self.assertRaises(IntegrityError), transaction.atomic():
            DiscordBoard.objects.create(
                channel_id=10, purpose=Purpose.SCHEDULE
            )
