"""Who is on a corporation's Discord server (#3639)."""

from datetime import timedelta
from unittest.mock import patch

import requests
from django.test import TestCase
from django.utils import timezone

from discord.client import DiscordClient
from discord.guild_members import (
    USABLE_FOR,
    corporation_guilds,
    save_member_snapshot,
    snapshot_corporation_guild_members,
    usable_member_ids,
)
from discord.models import DiscordGuild, DiscordGuildMember
from eveonline.models import EveCorporation


def member(discord_id: int) -> dict:
    return {"user": {"id": str(discord_id)}}


class GetMembersTest(TestCase):
    def test_reads_every_page_when_the_count_is_low(self):
        """Paging stops on a short page, not on the approximate count."""
        first = [member(i) for i in range(1, 1001)]
        second = [member(i) for i in range(1001, 1201)]
        client = DiscordClient.for_guild(5)
        with patch.object(
            DiscordClient, "get", side_effect=[first, second]
        ) as get:
            members = client.get_members()
        self.assertEqual(1200, len(members))
        self.assertEqual(2, get.call_count)
        self.assertIn("after=1000", get.call_args_list[1].args[0])

    def test_an_empty_server_page_ends_the_read(self):
        client = DiscordClient.for_guild(5)
        with patch.object(DiscordClient, "get", return_value=[]):
            self.assertEqual([], client.get_members())


class SnapshotTest(TestCase):
    def setUp(self):
        self.guild = DiscordGuild.objects.create(guild_id=10, name="Corp")

    def test_replaced_whole(self):
        save_member_snapshot(self.guild, [member(1), member(2)])
        save_member_snapshot(self.guild, [member(2), member(3)])
        self.assertEqual({2, 3}, usable_member_ids(self.guild))
        self.assertEqual(
            2, DiscordGuildMember.objects.filter(guild=self.guild).count()
        )

    def test_an_empty_read_is_not_an_empty_server(self):
        save_member_snapshot(self.guild, [member(1)])
        self.assertFalse(save_member_snapshot(self.guild, []))
        self.guild.refresh_from_db()
        self.assertFalse(self.guild.member_list_ok)
        self.assertIsNone(usable_member_ids(self.guild))

    def test_a_failed_read_marks_the_list_unusable(self):
        save_member_snapshot(self.guild, [member(1)])
        EveCorporation.objects.create(
            corporation_id=1,
            name="Corp",
            discord_guild=self.guild,
            discord_bot_status=EveCorporation.DISCORD_BOT_OK,
        )
        with patch.object(
            DiscordClient,
            "get_members",
            side_effect=requests.ConnectionError("down"),
        ):
            self.assertEqual(0, snapshot_corporation_guild_members())
        self.guild.refresh_from_db()
        self.assertIsNone(usable_member_ids(self.guild))

    def test_an_old_list_is_not_used(self):
        save_member_snapshot(self.guild, [member(1)])
        DiscordGuild.objects.filter(pk=self.guild.pk).update(
            member_list_read_at=timezone.now()
            - USABLE_FOR
            - timedelta(minutes=1)
        )
        self.guild.refresh_from_db()
        self.assertIsNone(usable_member_ids(self.guild))

    def test_never_read_is_unusable(self):
        self.assertIsNone(usable_member_ids(self.guild))
        self.assertIsNone(usable_member_ids(None))


class TaskTest(TestCase):
    def test_reads_only_connected_corporation_servers(self):
        connected = DiscordGuild.objects.create(guild_id=101, name="A")
        pending = DiscordGuild.objects.create(guild_id=102, name="B")
        gone = DiscordGuild.objects.create(
            guild_id=103, name="C", is_active=False
        )
        DiscordGuild.objects.create(guild_id=104, name="Tribe")
        for corporation_id, guild, status in (
            (1, connected, EveCorporation.DISCORD_BOT_OK),
            (2, pending, ""),
            (3, gone, EveCorporation.DISCORD_BOT_OK),
        ):
            EveCorporation.objects.create(
                corporation_id=corporation_id,
                name=f"Corp {corporation_id}",
                discord_guild=guild,
                discord_bot_status=status,
            )
        self.assertEqual([connected], list(corporation_guilds()))
        with patch.object(
            DiscordClient, "get_members", return_value=[member(7)]
        ):
            self.assertEqual(1, snapshot_corporation_guild_members())
        connected.refresh_from_db()
        self.assertEqual({7}, usable_member_ids(connected))
