"""Migration 0034 copies every picked channel into a rule."""

from datetime import timedelta

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, override_settings, tag
from django.utils import timezone

from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
)

BEFORE = [("discord", "0034_boards_pings_exposure")]
# The state of that time has a campaign column that campaigns 0058 drops.
WITH_OLD_COLUMN = [("campaigns", "0057_forget_corporation_projects")]
AFTER = [("discord", "0035_copy_channels_to_rules")]
ALLIANCE_GUILD = 900_355_610


@tag("migration")
@override_settings(
    DISCORD_GUILD_ID=ALLIANCE_GUILD, DISCORD_FLEET_SCHEDULE_CHANNEL_ID=100
)
class CopyChannelsMigrationTest(TransactionTestCase):
    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate(BEFORE + WITH_OLD_COLUMN)
        apps = executor.loader.project_state(BEFORE).apps
        guild = apps.get_model("discord", "DiscordGuild")
        campaign = apps.get_model("campaigns", "Campaign")
        link = apps.get_model("campaigns", "CampaignDiscordLink")
        board = apps.get_model("campaigns", "CampaignDiscordBoard")

        guild.objects.create(guild_id=ALLIANCE_GUILD, name="Alliance")
        audiences = apps.get_model("fleets", "EveFleetAudience").objects
        self.audience = audiences.create(name="A", discord_channel_id=150)
        audiences.create(name="No channel")
        now = timezone.now()
        self.campaign = campaign.objects.create(
            slug="copy",
            short_code="COPY",
            public_key="copy-key",
            name="Copy",
            start_at=now,
            end_at=now + timedelta(days=7),
            coordination_guild_id=900_355_611,
            coordination_timers_channel_id=201,
            coordination_schedule_channel_id=202,
        )
        self.link = link.objects.create(
            campaign=self.campaign,
            guild_id=900_355_612,
            guild_name="Allies",
            fleets_channel_id=301,
            intel_channel_id=302,
        )
        board.objects.create(
            campaign=self.campaign,
            channel_id=202,
            kind="schedule",
            message_id=555,
            content_hash="abc",
        )

        # A second campaign's board in one channel: they merge.
        second = campaign.objects.create(
            slug="copy-2",
            short_code="COPY2",
            public_key="copy-key-2",
            name="Copy 2",
            start_at=now,
            end_at=now + timedelta(days=7),
            # No server on record: our own.
            coordination_fleets_channel_id=204,
        )
        for owner, message_id in ((self.campaign, 601), (second, 602)):
            board.objects.create(
                campaign=owner,
                channel_id=203,
                kind="timers",
                message_id=message_id,
            )

        # A campaign board on our own #schedule.
        board.objects.create(
            campaign=second,
            channel_id=100,
            kind="schedule",
            message_id=777,
        )

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(AFTER)
        self.apps = executor.loader.project_state(AFTER).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_every_picked_channel_becomes_a_rule(self):
        rows = self.apps.get_model(
            "discord", "DiscordChannelForwardingRule"
        ).objects.values_list(
            "channel__channel_id", "event", "owner", "rule_key"
        )
        self.assertEqual(
            {row[:3] for row in rows},
            {
                (100, "fleet_schedule", "alliance"),
                (150, "fleet_ping", "alliance"),
                (201, "timerboard", "campaign_coordination"),
                (202, "fleet_schedule", "campaign_coordination"),
                (204, "fleet_ping", "campaign_coordination"),
                (301, "fleet_ping", "campaign_ally"),
                (302, "structure_intel", "campaign_ally"),
                (302, "timer_intel", "campaign_ally"),
            },
        )

        # The keys match what the model computes, so registering again
        # updates the copied row.
        for row in DiscordChannelForwardingRule.objects.all():
            self.assertEqual(row.rule_key, row.key())
            row.clean()
        ping = DiscordChannelForwardingRule.objects.get(
            channel__channel_id=150
        )
        self.assertEqual(ping.audience_id, self.audience.pk)

    def test_merged_boards_forget_their_messages(self):
        board = self.apps.get_model("discord", "DiscordBoard").objects.get(
            channel_id=203
        )
        self.assertIsNone(board.message_id)

    def test_a_board_on_our_schedule_channel_posts_afresh(self):
        board = self.apps.get_model("discord", "DiscordBoard").objects.get(
            channel_id=100
        )
        self.assertIsNone(board.message_id)

    def test_the_board_keeps_its_message(self):
        board = self.apps.get_model("discord", "DiscordBoard").objects.get(
            channel_id=202
        )
        self.assertEqual(
            (board.channel_id, board.event, board.message_id),
            (202, "fleet_schedule", 555),
        )


@tag("migration")
class CopySwitchesMigrationTest(TransactionTestCase):
    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_every_switch_becomes_a_rule_the_model_agrees_with(self):
        before = [("discord", "0036_guild_member_list")]
        executor = MigrationExecutor(connection)
        executor.migrate(before)
        apps = executor.loader.project_state(before).apps
        guilds = apps.get_model("discord", "DiscordGuild").objects
        channels = apps.get_model("discord", "DiscordChannel").objects
        # Not 1: the tests' alliance server is guild 1.
        live = guilds.create(guild_id=900_355_801, name="Live")
        gone = guilds.create(
            guild_id=900_355_802, name="Gone", is_active=False
        )
        for channel_id, guild, flags in (
            (1, live, {"receive_capital_pings": True}),
            (2, live, {"receive_capital_pings": True}),
            (3, gone, {"receive_buyback": True}),
            (4, live, {"receive_buyback": True}),
            (5, live, {}),
        ):
            channels.create(
                channel_id=channel_id,
                guild=guild,
                name=str(channel_id),
                channel_type="text",
                **flags,
            )

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([("discord", "0037_channel_switches_to_rules")])

        rules = DiscordChannelForwardingRule.objects.select_related("channel")
        self.assertEqual(
            sorted((rule.event, rule.channel.channel_id) for rule in rules),
            [("buyback", 4), ("capital_ping", 1), ("capital_ping", 2)],
        )
        for rule in rules:
            rule.clean()
            self.assertEqual(rule.rule_key, rule.key())


@tag("migration")
class ShipHaulSwitchMigrationTest(TransactionTestCase):
    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_the_channel_in_use_becomes_the_rule(self):
        before = [("discord", "0037_channel_switches_to_rules")]
        executor = MigrationExecutor(connection)
        executor.migrate(before)
        apps = executor.loader.project_state(before).apps
        guilds = apps.get_model("discord", "DiscordGuild").objects
        channels = apps.get_model("discord", "DiscordChannel").objects
        for channel_id, is_active in ((1, False), (2, True)):
            channels.create(
                channel_id=channel_id,
                guild=guilds.create(
                    guild_id=900_355_810 + channel_id,
                    name="G",
                    is_active=is_active,
                ),
                name=str(channel_id),
                channel_type="text",
                receive_ship_haul_requests=True,
            )

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([("discord", "0038_switches_off_channels")])

        rule = DiscordChannelForwardingRule.objects.get()
        rule.clean()
        self.assertEqual(rule.channel.channel_id, 2)
        self.assertEqual(rule.rule_key, rule.key())
        # The columns are still there, and need no value from new code.
        channel = DiscordChannel.objects.create(
            channel_id=3,
            # Not .guild: today's model may read columns added since.
            guild_id=rule.channel.guild_id,
            name="n",
            channel_type="text",
        )
        self.assertTrue(channel.pk)


@tag("migration")
class DroppedColumnsMigrationTest(TransactionTestCase):
    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def _columns(self, table):
        with connection.cursor() as cursor:
            return {
                column.name
                for column in connection.introspection.get_table_description(
                    cursor, table
                )
            }

    def _left(self):
        """Which of the retired columns and tables the database still has."""
        with connection.cursor() as cursor:
            tables = connection.introspection.table_names(cursor)
        return (
            "campaigns_campaigndiscordboard" in tables,
            "coordination_intel_channel_id"
            in self._columns("campaigns_campaign"),
            "intel_channel_id"
            in self._columns("campaigns_campaigndiscordlink"),
            "discord_channel_id" in self._columns("fleets_evefleetaudience"),
            "receive_buyback" in self._columns("discord_discordchannel"),
        )

    def test_the_columns_go_and_a_reverse_brings_them_back(self):
        guild = DiscordGuild.objects.create(guild_id=900_355_820, name="G")
        DiscordChannel.objects.create(
            channel_id=9, guild=guild, name="n", channel_type="text"
        )
        self.assertEqual(self._left(), (False,) * 5)

        executor = MigrationExecutor(connection)
        executor.migrate(
            [
                ("campaigns", "0059_forget_channel_columns"),
                ("discord", "0038_switches_off_channels"),
                ("fleets", "0080_forget_audience_channel"),
            ]
        )
        self.assertEqual(self._left(), (True,) * 5)
        self.assertEqual(DiscordChannel.objects.get().channel_id, 9)
