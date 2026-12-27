"""The switches on a Discord channel are forwarding rules too (#3556)."""

from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from app.test import TestCase
from campaigns.tasks import refresh_campaign_boards
from campaigns.tests.helpers import make_campaign
from discord.forwarding import channel_switches
from discord.forwarding.lookup import channel_for, channel_ids_for
from discord.forwarding.matching import (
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


class ChannelSwitchTest(TestCase):
    def setUp(self):
        super().setUp()
        self.guild = DiscordGuild.objects.create(guild_id=900, name="G")

    def _channel(self, channel_id, **flags):
        return DiscordChannel.objects.create(
            channel_id=channel_id,
            guild=self.guild,
            name=str(channel_id),
            channel_type="text",
            **flags,
        )

    def test_each_switch_is_one_rule(self):
        for number, (flag, event) in enumerate(
            channel_switches.SWITCH_EVENTS.items()
        ):
            with self.subTest(flag=flag):
                channel = self._channel(100 + number, **{flag: True})
                rule = channel.forwarding_rules.get()
                self.assertEqual(
                    (rule.event, rule.owner), (event, Owner.ALLIANCE)
                )
                setattr(channel, flag, False)
                channel.save()
                self.assertFalse(channel.forwarding_rules.exists())

    def test_capital_pings_may_go_to_several_channels(self):
        self._channel(1, receive_capital_pings=True)
        self._channel(2, receive_capital_pings=True)
        self.assertEqual(sorted(channel_ids_for(Event.CAPITAL_PING)), [1, 2])

    def test_the_other_switches_move_to_the_last_channel(self):
        self._channel(1, receive_recruiter_alerts=True)
        second = self._channel(2, receive_recruiter_alerts=True)
        self.assertEqual(channel_for(Event.RECRUITER_ALERT), (2, 900))
        self.assertEqual(
            DiscordChannelForwardingRule.objects.get().channel, second
        )

    def test_no_channel_when_paused_or_the_server_is_inactive(self):
        channel = self._channel(1, receive_buyback=True)
        channel.forwarding_rules.update(paused_at=channel.created_at)
        self.assertIsNone(channel_for(Event.BUYBACK))
        self.assertEqual(channel_ids_for(Event.BUYBACK), [])

        channel.forwarding_rules.update(paused_at=None)
        self.assertEqual(channel_for(Event.BUYBACK), (1, 900))
        self.guild.is_active = False
        self.guild.save()
        self.assertIsNone(channel_for(Event.BUYBACK))

    def test_renaming_a_channel_from_an_old_copy_keeps_its_rules(self):
        stale = self._channel(1)
        DiscordChannel.objects.get(pk=stale.pk)
        fresh = DiscordChannel.objects.get(pk=stale.pk)
        fresh.receive_capital_pings = True
        fresh.save()
        stale.name = "renamed"
        stale.save(update_fields=["name"])
        self.assertEqual(channel_ids_for(Event.CAPITAL_PING), [1])

    def test_the_catch_up_copies_what_skipped_the_signal(self):
        old = self._channel(1, receive_lp_buyback=True)
        new = self._channel(2)
        # As the previous release does while a deploy rolls out.
        DiscordChannel.objects.filter(pk=old.pk).update(
            receive_lp_buyback=False
        )
        DiscordChannel.objects.filter(pk=new.pk).update(
            receive_lp_buyback=True
        )
        channel_switches.sync_all()
        self.assertEqual(channel_for(Event.LP_BUYBACK), (2, 900))
        self.assertEqual(DiscordChannelForwardingRule.objects.count(), 1)

    def test_the_catch_up_leaves_a_single_rule_where_it_works(self):
        # Two channels can share a switch after an update(); the last by
        # name is on a server the bot has left.
        self._channel(1, receive_buyback=True)
        gone = DiscordGuild.objects.create(
            guild_id=901, name="Gone", is_active=False
        )
        other = self._channel(2)
        DiscordChannel.objects.filter(pk=other.pk).update(
            guild=gone, receive_buyback=True
        )
        channel_switches.sync_all()
        channel_switches.sync_all()
        self.assertEqual(channel_for(Event.BUYBACK), (1, 900))

    def test_a_campaigns_rules_on_the_channel_are_left_alone(self):
        channel = self._channel(1)
        rule = DiscordChannelForwardingRule.register(
            channel=channel,
            event=Event.TIMER_INTEL,
            owner=Owner.CAMPAIGN_COORDINATION,
            campaign=make_campaign(),
        )
        channel.save()
        channel_switches.sync_all()
        self.assertTrue(
            DiscordChannelForwardingRule.objects.filter(pk=rule.pk).exists()
        )

    def test_only_the_alliance_may_own_them_and_nothing_narrows_them(self):
        for event in channel_switches.SWITCH_EVENTS.values():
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
        channel = self._channel(1)
        self._channel(2, receive_buyback=True)
        self.assertIn(Event.BUYBACK, SINGLE_CHANNEL_EVENTS)
        rule = DiscordChannelForwardingRule(
            channel=channel, event=Event.BUYBACK, owner=Owner.ALLIANCE
        )
        self.assertEqual(rule.key(), "buyback")
        # Channel 2's switch already made the rule: another channel's
        # rule for the same event is the same row to the database.
        self.assertEqual(
            DiscordChannelForwardingRule.objects.get(
                event=Event.BUYBACK
            ).rule_key,
            "buyback",
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            rule.save()

    def test_a_campaign_cannot_narrow_a_switch_rule(self):
        rule = DiscordChannelForwardingRule(
            channel=self._channel(4), event=Event.BUYBACK, owner=Owner.ALLIANCE
        )
        with self.assertRaises(ValidationError):
            rule.campaign = make_campaign()
            rule.save()

    def test_one_failing_sync_does_not_skip_the_switch_catch_up(self):
        channel = self._channel(5)
        DiscordChannel.objects.filter(pk=channel.pk).update(
            receive_lp_buyback=True
        )
        with patch(
            "campaigns.services.forwarding_rules.sync_all",
            side_effect=RuntimeError("bad row"),
        ), patch("campaigns.tasks.queue_boards") as queued:
            refresh_campaign_boards()

        self.assertEqual(channel_for(Event.LP_BUYBACK)[0], channel.channel_id)
        queued.assert_called()
