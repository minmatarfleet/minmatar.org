"""The alliance's own posts each go where their rule says (#3556)."""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from app.test import TestCase
from campaigns.tests.helpers import make_campaign
from discord.forwarding.lookup import channel_for, channel_ids_for
from discord.forwarding.matching import (
    ALLIANCE_EVENTS,
    EVENT_CHANNEL_TYPES,
    SINGLE_CHANNEL_EVENTS,
    Event,
    Owner,
    rule_problem,
)
from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
)
from discord.testing import alliance_rule


class AllianceEventTest(TestCase):
    def setUp(self):
        super().setUp()
        self.guild = DiscordGuild.objects.create(guild_id=900, name="G")

    def _channel(self, channel_id):
        return DiscordChannel.objects.create(
            channel_id=channel_id,
            guild=self.guild,
            name=str(channel_id),
            channel_type="text",
        )

    def test_capital_pings_may_go_to_several_channels(self):
        alliance_rule(self._channel(1), Event.CAPITAL_PING)
        alliance_rule(self._channel(2), Event.CAPITAL_PING)
        self.assertEqual(sorted(channel_ids_for(Event.CAPITAL_PING)), [1, 2])

    def test_a_single_channel_event_moves_to_the_last_channel(self):
        for event in SINGLE_CHANNEL_EVENTS:
            with self.subTest(event=event):
                DiscordChannel.objects.all().delete()
                alliance_rule(self._channel(1), event)
                alliance_rule(self._channel(2), event)
                self.assertEqual(channel_for(event), (2, 900))
                self.assertEqual(channel_ids_for(event), [2])

    def test_no_channel_when_paused_or_the_server_is_inactive(self):
        channel = alliance_rule(self._channel(1), Event.BUYBACK)
        channel.forwarding_rules.update(paused_at=channel.created_at)
        self.assertIsNone(channel_for(Event.BUYBACK))
        self.assertEqual(channel_ids_for(Event.BUYBACK), [])

        channel.forwarding_rules.update(paused_at=None)
        self.assertEqual(channel_for(Event.BUYBACK), (1, 900))
        self.guild.is_active = False
        self.guild.save()
        self.assertIsNone(channel_for(Event.BUYBACK))

    def test_only_the_alliance_may_own_them_and_nothing_narrows_them(self):
        self.assertEqual(set(EVENT_CHANNEL_TYPES), set(ALLIANCE_EVENTS))
        for event in ALLIANCE_EVENTS:
            with self.subTest(event=event):
                self.assertIsNone(rule_problem(event=event, owner="alliance"))
                self.assertIsNotNone(
                    rule_problem(
                        event=event, owner="corporation", corporation_id=1
                    )
                )
                self.assertIsNotNone(
                    rule_problem(event=event, owner="alliance", campaign_id=1)
                )

    def test_a_second_rule_for_a_single_channel_event_is_refused(self):
        alliance_rule(self._channel(2), Event.BUYBACK)
        rule = DiscordChannelForwardingRule(
            channel=self._channel(1),
            event=Event.BUYBACK,
            owner=Owner.ALLIANCE,
        )
        # The key is the event alone, so another channel's rule is the same
        # row to the database.
        self.assertEqual(rule.key(), "buyback")
        with self.assertRaises(IntegrityError), transaction.atomic():
            rule.save()

    def test_a_campaign_cannot_narrow_them(self):
        rule = DiscordChannelForwardingRule(
            channel=self._channel(4), event=Event.BUYBACK, owner=Owner.ALLIANCE
        )
        rule.campaign = make_campaign()
        with self.assertRaises(ValidationError):
            rule.save()
