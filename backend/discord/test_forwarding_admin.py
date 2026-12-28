"""Forwarding rules of every owner are made in Django admin (#3556)."""

from django.conf import settings
from django.urls import reverse

from app.test import TestCase
from campaigns.services.forwarding_rules import set_campaign_channels
from campaigns.tests.helpers import make_campaign
from discord.forwarding.lookup import channel_for
from discord.forwarding.matching import Event, Owner
from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
)
from eveonline.models import EveCorporation
from fleets.models import EveFleetAudience


class ForwardingRuleAdminTest(TestCase):
    def setUp(self):
        super().setUp()
        self.user.is_staff = True
        self.user.is_superuser = True
        self.user.save()
        self.client.force_login(self.user)
        self.ours = self._channel(settings.DISCORD_GUILD_ID, 11)
        self.theirs = self._channel(900_355_700, 12)
        self.campaign = make_campaign()

    def _channel(self, guild_id, channel_id):
        guild, _ = DiscordGuild.objects.get_or_create(
            guild_id=guild_id, defaults={"name": str(guild_id)}
        )
        return DiscordChannel.objects.create(
            channel_id=channel_id, guild=guild, name="c", channel_type="text"
        )

    def _add(self, **fields):
        data = {
            "channel": self.ours.pk,
            "event": Event.FLEET_SCHEDULE,
            "owner": Owner.ALLIANCE,
            **fields,
        }
        return self.client.post(
            reverse("admin:discord_discordchannelforwardingrule_add"), data
        )

    def test_a_rule_is_saved_with_who_made_it(self):
        self.assertEqual(self._add().status_code, 302)
        rule = DiscordChannelForwardingRule.objects.get()
        self.assertEqual(rule.registered_by, self.user)
        self.assertEqual(rule.rule_key, rule.key())

    def test_refused(self):
        self.assertEqual(self._add().status_code, 302)
        for fields, message in (
            ({}, "This rule already exists."),
            ({"channel": self.theirs.pk}, "on the alliance server"),
            ({"event": Event.FLEET_PING}, "needs an audience or a campaign"),
            ({"event": Event.BUYBACK}, "This event needs a forum channel."),
        ):
            with self.subTest(**fields):
                self.assertContains(self._add(**fields), message)
        self.assertEqual(DiscordChannelForwardingRule.objects.count(), 1)

    def test_an_alliance_event_is_sent_moved_and_stopped_here(self):
        event = Event.SHIP_HAUL_REQUEST
        self.assertEqual(self._add(event=event).status_code, 302)
        self.assertEqual(channel_for(event)[0], 11)

        rule = DiscordChannelForwardingRule.objects.get()
        moved = self.client.post(
            reverse(
                "admin:discord_discordchannelforwardingrule_change",
                args=[rule.pk],
            ),
            {
                "channel": self._channel(settings.DISCORD_GUILD_ID, 13).pk,
                "event": event,
                "owner": Owner.ALLIANCE,
            },
        )
        self.assertEqual(moved.status_code, 302)
        self.assertEqual(channel_for(event)[0], 13)

        self.client.post(
            reverse(
                "admin:discord_discordchannelforwardingrule_delete",
                args=[rule.pk],
            ),
            {"post": "yes"},
        )
        self.assertIsNone(channel_for(event))

    def test_an_audiences_ping_channel_is_picked_here(self):
        audience = EveFleetAudience.objects.create(name="A")
        self.assertIsNone(audience.discord_channel_id)
        response = self._add(event=Event.FLEET_PING, audience=audience.pk)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(audience.discord_channel_id, 11)

    def test_a_campaign_rule_may_name_an_audience(self):
        audience = EveFleetAudience.objects.create(name="A")
        response = self._add(
            event=Event.FLEET_PING,
            campaign=self.campaign.pk,
            audience=audience.pk,
        )
        self.assertEqual(response.status_code, 302)

    def test_a_campaign_rule_is_paused_here_and_made_in_its_settings(self):
        response = self._add(
            owner=Owner.CAMPAIGN_COORDINATION,
            campaign=self.campaign.pk,
            channel=self.theirs.pk,
        )
        self.assertContains(response, "can only be paused here")

        # As the campaign's settings make it.
        self.campaign.coordination_guild_id = self.theirs.guild.guild_id
        self.campaign.save()
        set_campaign_channels(
            self.campaign, {"schedule": self.theirs.channel_id}
        )
        rule = DiscordChannelForwardingRule.objects.get()
        url = reverse(
            "admin:discord_discordchannelforwardingrule_change",
            args=[rule.pk],
        )
        fields = {
            "channel": self.theirs.pk,
            "event": Event.FLEET_SCHEDULE,
            "owner": Owner.CAMPAIGN_COORDINATION,
            "campaign": self.campaign.pk,
        }
        moved = self.client.post(url, {**fields, "channel": self.ours.pk})
        self.assertContains(moved, "can only be paused here")

        response = self.client.post(
            url,
            {
                **fields,
                "paused_at_0": "2026-12-21",
                "paused_at_1": "10:00:00",
                "paused_reason": "Testing",
            },
        )
        self.assertEqual(response.status_code, 302)
        rule.refresh_from_db()
        self.assertIsNotNone(rule.paused_at)

    def test_a_corporation_rule_that_exists_is_refused_not_crashed(self):
        corporation = EveCorporation.objects.create(
            corporation_id=98_000_123, name="C"
        )
        fields = {
            "owner": Owner.CORPORATION,
            "corporation": corporation.pk,
            "channel": self.theirs.pk,
        }
        self.assertEqual(self._add(**fields).status_code, 302)
        self.assertContains(self._add(**fields), "This rule already exists.")
