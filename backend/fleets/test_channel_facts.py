"""Facts about real fleets and rules for channel matching (#3556)."""

from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.utils import timezone

from app.test import TestCase
from campaigns.models import Campaign
from campaigns.tests.helpers import make_link
from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
)
from discord.forwarding.matching import Event, Owner
from discord.testing import without_discord_group_sync
from eveonline.models import EveAlliance, EveCorporation
from fleets.helpers.channel_facts import (
    alliance_group_id,
    fleet_facts,
    rule_of,
)
from fleets.models import EveFleet, EveFleetAudience
from groups.models import AffiliationType

FL33T = 99011978


class ChannelFactsTest(TestCase):
    def setUp(self):
        super().setUp()
        self.now = timezone.now()
        self.campaign = Campaign.objects.create(
            slug="facts",
            short_code="FACTS",
            name="Facts",
            status="active",
            start_at=self.now,
            end_at=self.now + timedelta(days=7),
        )
        guild = DiscordGuild.objects.create(guild_id=900_355_620, name="G")
        self.channel = DiscordChannel.objects.create(
            channel_id=900, guild=guild, name="s", channel_type="text"
        )

    def _facts(self, fleet):
        return fleet_facts(
            fleet, commander=None, alliance_group=alliance_group_id()
        )

    def _fleet(self, **fields):
        return EveFleet.objects.create(
            type="strategic",
            status="pending",
            start_time=self.now + timedelta(hours=1),
            **fields,
        )

    def _audience(self, *group_names):
        audience = EveFleetAudience.objects.create(name="A")
        # Audience groups must not create Discord roles.
        with without_discord_group_sync():
            for name in group_names:
                audience.groups.add(Group.objects.get_or_create(name=name)[0])
        return audience

    def test_an_audience_is_alliance_wide_without_groups_or_with_alliance(
        self,
    ):
        with without_discord_group_sync():
            group, _ = Group.objects.get_or_create(name="Alliance")
        AffiliationType.objects.get_or_create(
            name="Alliance", defaults={"group": group, "priority": 900}
        )
        for names, expected in (
            ((), True),
            (("Alliance",), True),
            (("Strategic FC",), False),
        ):
            with self.subTest(groups=names):
                fleet = self._fleet(audience=self._audience(*names))
                self.assertEqual(
                    self._facts(fleet).audience_open_to_alliance, expected
                )

    def test_campaign_facts(self):
        facts = self._facts(self._fleet(campaign=self.campaign))
        self.assertEqual(
            (facts.campaign_id, facts.campaign_status),
            (self.campaign.id, "active"),
        )
        self.assertIsNone(facts.audience_id)

    def test_a_corporation_rule_reads_membership_now(self):
        alliance = EveAlliance.objects.create(alliance_id=FL33T, name="F")
        corporation = EveCorporation.objects.create(
            corporation_id=98_000_555, name="C", alliance=alliance
        )
        row = DiscordChannelForwardingRule.register(
            channel=self.channel,
            event=Event.FLEET_SCHEDULE,
            owner=Owner.CORPORATION,
            corporation=corporation,
        )
        self.assertTrue(rule_of(row).in_alliance)
        self.assertEqual(rule_of(row).corporation_id, 98_000_555)

        corporation.alliance = None
        corporation.save()
        row.refresh_from_db()
        self.assertFalse(rule_of(row).in_alliance)

    def test_a_coordinator_who_lost_the_role_gets_nothing(self):
        linker = User.objects.create(username="coordinator")
        link = make_link(
            campaign=self.campaign,
            guild_id=1234,
            linked_by=linker,
            channels={"schedule": 900},
        )
        row = DiscordChannelForwardingRule.register(
            channel=self.channel,
            event=Event.FLEET_SCHEDULE,
            owner=Owner.CAMPAIGN_ALLY,
            campaign_link=link,
        )
        rule = rule_of(row)
        self.assertEqual(rule.campaign_id, self.campaign.id)
        self.assertFalse(rule.active)

        link.linked_by = None
        link.save()
        row.refresh_from_db()
        self.assertTrue(rule_of(row).active)
