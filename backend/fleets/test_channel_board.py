"""The one #schedule message a channel keeps (#3556, table E)."""

from datetime import timedelta
from unittest.mock import MagicMock

from django.contrib.auth.models import Group
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.test import TestCase
from campaigns.models import Campaign
from campaigns.services.forwarding_rules import set_campaign_channels
from campaigns.tests.helpers import make_link
from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
)
from discord.forwarding import registry
from discord.forwarding.boards import refresh_board
from discord.forwarding.matching import Event, Owner
from discord.testing import without_discord_group_sync
from eveonline.models import EveAlliance, EveCorporation
from fleets.helpers.channel_board import (
    NO_FLEETS_LINE,
    schedule_payload,
    schedule_standing,
)
from fleets.models import EveFleet, EveFleetAudience


@override_settings(
    DISCORD_FLEET_EMOJIS={"strategic": {"name": "strat", "id": 1}},
    DISCORD_GUILD_ID=900_355_630,
)
class ScheduleBoardTest(TestCase):
    def setUp(self):
        super().setUp()
        self.now = timezone.now()
        self.campaign = Campaign.objects.create(
            slug="board",
            short_code="BOARD",
            name="Board War",
            status="active",
            start_at=self.now,
            end_at=self.now + timedelta(days=7),
        )
        guild = DiscordGuild.objects.create(guild_id=900_355_630, name="G")
        self.channel = DiscordChannel.objects.create(
            channel_id=901, guild=guild, name="s", channel_type="text"
        )
        self.alliance = self._register(Owner.ALLIANCE)
        self.coordination = self._register(
            Owner.CAMPAIGN_COORDINATION, campaign=self.campaign
        )

    def _register(self, owner, **target):
        return DiscordChannelForwardingRule.register(
            channel=self.channel,
            event=Event.FLEET_SCHEDULE,
            owner=owner,
            **target,
        )

    def _fleet(self, hours=1, **fields):
        fields.setdefault("status", "pending")
        return EveFleet.objects.create(
            type="strategic",
            start_time=self.now + timedelta(hours=hours),
            **fields,
        )

    def _audience(self, name, *groups):
        audience = EveFleetAudience.objects.create(
            name=name, add_to_schedule=True
        )
        audience.groups.set(groups)
        return audience

    def test_a_restricted_fleets_objective_stays_off_the_alliance_schedule(
        self,
    ):
        with without_discord_group_sync():
            narrow = Group.objects.create(name="Narrow")
        self._fleet(
            campaign=self.campaign,
            audience=self._audience("Narrow", narrow),
            objective="Secret target",
        )
        alliance = schedule_payload([self.alliance])["content"]
        self.assertIn(" EVE (<t:", alliance)
        self.assertNotIn("Secret target", alliance)
        self.assertIn(
            "Secret target",
            schedule_payload([self.coordination])["content"],
        )
        # One message for both rules: every alliance pilot reads it.
        self.assertNotIn(
            "Secret target",
            schedule_payload([self.alliance, self.coordination])["content"],
        )

    def test_an_open_fleets_objective_is_on_the_alliance_schedule(self):
        self._fleet(audience=self._audience("All"), objective="Home defence")
        content = schedule_payload([self.alliance])["content"]
        self.assertIn("Home defence", content)

    def test_a_fleet_two_rules_match_is_listed_once(self):
        self._fleet(
            campaign=self.campaign,
            audience=self._audience("All"),
            objective="Only once",
        )
        content = schedule_payload([self.alliance, self.coordination])[
            "content"
        ]
        self.assertEqual(content.count("Only once"), 1)

    def test_header_names_the_campaign_only_when_all_are_narrowed_to_it(self):
        narrowed = schedule_payload([self.coordination])["content"]
        mixed = schedule_payload([self.alliance, self.coordination])["content"]
        self.assertTrue(narrowed.startswith("## Fleet Schedule · Board War\n"))
        self.assertTrue(mixed.startswith("## Fleet Schedule\n"))

    def test_no_fleets(self):
        content = schedule_payload([self.coordination])["content"]
        self.assertIn(NO_FLEETS_LINE, content)

    def test_earliest_first_and_forming_now(self):
        self._fleet(5, campaign=self.campaign, objective="Later")
        self._fleet(2, campaign=self.campaign, objective="Sooner")
        self._fleet(
            -1, campaign=self.campaign, objective="Live", status="active"
        )
        content = schedule_payload([self.coordination])["content"]
        self.assertLess(content.index("Live"), content.index("Sooner"))
        self.assertLess(content.index("Sooner"), content.index("Later"))
        self.assertIn("**forming now**", content)

    def test_a_fleet_left_active_long_ago_is_not_listed(self):
        self._fleet(
            -13, campaign=self.campaign, objective="Stale", status="active"
        )
        content = schedule_payload([self.coordination])["content"]
        self.assertNotIn("Stale", content)

    def test_a_long_schedule_is_cut_at_the_discord_limit(self):
        for _ in range(40):
            self._fleet(campaign=self.campaign, objective="x" * 100)
        content = schedule_payload([self.coordination])["content"]
        self.assertLessEqual(len(content), 2000)
        shown = content.count("x" * 100)
        self.assertIn(f"…and {40 - shown} more", content)

    def test_custom_emoji_only_on_the_alliance_server(self):
        self._fleet(campaign=self.campaign)
        ours = schedule_payload([self.coordination])["content"]
        with override_settings(DISCORD_GUILD_ID=1):
            theirs = schedule_payload([self.coordination])["content"]
        self.assertIn("<:strat:1>", ours)
        self.assertNotIn("<:strat:1>", theirs)

    def test_queries_do_not_grow_with_fleets(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                schedule_payload([self.alliance, self.coordination])
            return len(queries)

        self._fleet(campaign=self.campaign, created_by=self.user)
        one = count()
        for _ in range(5):
            self._fleet(campaign=self.campaign, created_by=self.user)
        self.assertEqual(count(), one)

    def test_queries_do_not_grow_with_corporation_rules(self):
        alliance = EveAlliance.objects.create(
            alliance_id=99011978, name="FL33T"
        )

        def register(number):
            corporation = EveCorporation.objects.create(
                corporation_id=98000000 + number,
                name=f"Corp {number}",
                alliance=alliance,
                discord_guild=self.channel.guild,
                discord_bot_status=EveCorporation.DISCORD_BOT_OK,
            )
            self._register(Owner.CORPORATION, corporation=corporation)

        def count():
            with CaptureQueriesContext(connection) as queries:
                refresh_board(901, Event.FLEET_SCHEDULE, client)
            return len(queries)

        client = MagicMock()
        client.get_messages.return_value = []
        client.get_current_user.return_value = {"id": "42"}
        client.create_message.return_value.json.return_value = {"id": "1"}
        self._fleet()
        register(1)
        count()  # The first run posts; later ones compare.
        one = count()
        register(2)
        register(3)
        self.assertEqual(count(), one)

    def test_standing_follows_the_campaign(self):
        self.assertEqual(schedule_standing(self.alliance), registry.LIVE)
        self.assertEqual(schedule_standing(self.coordination), registry.LIVE)
        self.campaign.coordination_guild_id = 900_355_630
        set_campaign_channels(self.campaign, {"schedule": 901})
        self.campaign.status = "completed"
        self.campaign.save()
        self.coordination.refresh_from_db()
        self.assertEqual(schedule_standing(self.coordination), registry.FROZEN)

    def test_an_ally_without_the_fleets_scope_is_revoked(self):
        link = make_link(
            campaign=self.campaign, guild_id=55, channels={"schedule": 901}
        )
        ally = self._register(Owner.CAMPAIGN_ALLY, campaign_link=link)
        self.campaign.coordinator_scopes = ["fleets"]
        self.campaign.save()
        ally.refresh_from_db()
        self.assertEqual(schedule_standing(ally), registry.LIVE)
        self.campaign.coordinator_scopes = []
        self.campaign.save()
        ally.campaign_link.refresh_from_db()
        ally.campaign_link.campaign.refresh_from_db()
        self.assertEqual(schedule_standing(ally), registry.REVOKED)

    def test_an_undisclosed_campaign_stays_off_alliance_channels(self):
        war = self._register(Owner.ALLIANCE, campaign=self.campaign)
        # update(): a save would mirror the campaign's (empty) columns.
        Campaign.objects.filter(pk=self.campaign.pk).update(undisclosed=True)
        for row in (war, self.coordination):
            row.refresh_from_db()
        self.assertEqual(schedule_standing(war), registry.REVOKED)
        self.assertEqual(schedule_standing(self.coordination), registry.LIVE)
