"""Stored forwarding rules (issue #3556)."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from app.test import TestCase
from campaigns.models import Campaign
from discord.forwarding.matching import Event, Owner
from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
)
from eveonline.models import EveCorporation
from fleets.models import EveFleetAudience


class ForwardingRuleTest(TestCase):
    def setUp(self):
        super().setUp()
        guild = DiscordGuild.objects.create(
            guild_id=900_355_601, name="Dev Alliance"
        )
        self.channel = DiscordChannel.objects.create(
            channel_id=10, guild=guild, name="pings", channel_type="text"
        )
        self.pings = EveFleetAudience.objects.create(name="Alliance")
        self.capitals = EveFleetAudience.objects.create(name="Capitals")
        now = timezone.now()
        self.campaign = Campaign.objects.create(
            slug="war",
            short_code="WAR",
            public_key="war-key",
            name="War",
            start_at=now,
            end_at=now + timedelta(days=7),
        )

    def _register(self, **fields):
        return DiscordChannelForwardingRule.register(
            **{
                "channel": self.channel,
                "event": Event.FLEET_PING,
                "owner": Owner.ALLIANCE,
                "audience": self.pings,
                **fields,
            }
        )

    def test_registering_the_same_rule_twice_updates_it(self):
        first = self._register()
        user = User.objects.create(username="admin")
        second = self._register(registered_by=user)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(second.registered_by, user)
        # Registered again by a job: who set it up stays.
        self.assertEqual(self._register().registered_by, user)

    def test_rules_with_different_filters_share_a_channel(self):
        self._register()
        self._register(audience=self.capitals)
        self._register(audience=None, campaign=self.campaign)
        self.assertEqual(self.channel.forwarding_rules.count(), 3)

    def test_the_database_refuses_a_duplicate(self):
        rule = self._register()
        rule.pk = None
        with self.assertRaises(IntegrityError), transaction.atomic():
            rule.save(force_insert=True)

    def test_own_fleets_only_changes_the_same_rule(self):
        corporation = EveCorporation.objects.create(
            corporation_id=98_000_001, name="Corp"
        )
        fields = {
            "owner": Owner.CORPORATION,
            "corporation": corporation,
            "audience": None,
        }
        self._register(**fields)
        self.assertTrue(
            self._register(**fields, own_fleets_only=True).own_fleets_only
        )
        self.assertFalse(self._register(**fields).own_fleets_only)
        self.assertEqual(self.channel.forwarding_rules.count(), 1)

    def test_a_rule_that_cannot_exist_is_refused(self):
        with self.assertRaises(ValidationError):
            self._register(audience=None)
        self.assertEqual(self.channel.forwarding_rules.count(), 0)

    def test_a_partial_save_keeps_the_key_right(self):
        rule = self._register()
        rule.audience = self.capitals
        rule.save(update_fields=["audience"])
        rule.refresh_from_db()
        self.assertEqual(rule.audience, self.capitals)
        self.assertEqual(rule.rule_key, rule.key())

    def test_saving_progress_from_a_stale_copy_leaves_the_key(self):
        stale = self._register()
        rule = DiscordChannelForwardingRule.objects.get(pk=stale.pk)
        rule.audience = self.capitals
        rule.save()
        stale.last_error = "missing access"
        stale.save(update_fields=["last_error"])
        rule.refresh_from_db()
        self.assertEqual(rule.last_error, "missing access")
        self.assertEqual(rule.rule_key, rule.key())

    def test_a_partial_save_stores_every_changed_key_field(self):
        rule = self._register()
        rule.audience = self.capitals
        rule.campaign = self.campaign
        rule.save(update_fields=["audience_id"])
        rule.refresh_from_db()
        self.assertEqual(rule.campaign, self.campaign)
        self.assertEqual(rule.rule_key, rule.key())
