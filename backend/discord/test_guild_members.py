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


class BreakItTest(TestCase):
    """Edge cases the plan doesn't cover (#3639)."""

    def setUp(self):
        self.guild = DiscordGuild.objects.create(guild_id=10, name="Corp")

    def connect(self, guild, corporation_id):
        return EveCorporation.objects.create(
            corporation_id=corporation_id,
            name=f"Corp {corporation_id}",
            discord_guild=guild,
            discord_bot_status=EveCorporation.DISCORD_BOT_OK,
        )

    def test_entries_without_a_user_do_not_break_the_snapshot(self):
        saved = save_member_snapshot(
            self.guild, [member(1), {}, {"user": {}}, {"user": None}]
        )
        self.assertTrue(saved)
        self.assertEqual({1}, usable_member_ids(self.guild))

    def test_only_malformed_entries_is_an_unusable_list(self):
        self.assertFalse(save_member_snapshot(self.guild, [{}, {"user": {}}]))
        self.assertIsNone(usable_member_ids(self.guild))

    def test_duplicate_ids_in_a_read_are_stored_once(self):
        save_member_snapshot(self.guild, [member(1), member(1), member(2)])
        self.assertEqual({1, 2}, usable_member_ids(self.guild))
        self.assertEqual(
            2, DiscordGuildMember.objects.filter(guild=self.guild).count()
        )

    def test_same_read_twice_is_idempotent(self):
        """A retried task writes the same rows, not doubles."""
        for _ in range(2):
            save_member_snapshot(self.guild, [member(1), member(2)])
        self.assertEqual(
            2, DiscordGuildMember.objects.filter(guild=self.guild).count()
        )
        self.assertEqual({1, 2}, usable_member_ids(self.guild))

    def test_good_read_after_a_failed_one_makes_the_list_usable_again(self):
        save_member_snapshot(self.guild, [member(1)])
        save_member_snapshot(self.guild, [])
        self.assertIsNone(usable_member_ids(self.guild))
        save_member_snapshot(self.guild, [member(1), member(3)])
        self.assertEqual({1, 3}, usable_member_ids(self.guild))

    def test_a_failed_read_does_not_wipe_other_servers(self):
        other = DiscordGuild.objects.create(guild_id=11, name="Other")
        self.connect(self.guild, 1)
        self.connect(other, 2)
        save_member_snapshot(other, [member(9)])

        def read(client):
            if client.guild_id == self.guild.guild_id:
                raise requests.ConnectionError("down")
            return [member(9), member(10)]

        with patch.object(DiscordClient, "get_members", autospec=True) as get:
            get.side_effect = read
            try:
                snapshot_corporation_guild_members()
            except Exception:  # pylint: disable=broad-except
                self.fail("one server failing must not stop the pass")
        self.assertIsNone(usable_member_ids(self.guild))
        self.assertEqual({9, 10}, usable_member_ids(other))

    def test_failed_read_keeps_old_rows_but_marks_unusable(self):
        save_member_snapshot(self.guild, [member(1), member(2)])
        self.connect(self.guild, 1)
        with patch.object(
            DiscordClient, "get_members", side_effect=RuntimeError("403")
        ):
            try:
                snapshot_corporation_guild_members()
            except RuntimeError:
                pass
        self.guild.refresh_from_db()
        self.assertIsNone(usable_member_ids(self.guild))

    def test_snapshot_for_one_guild_pk_only_reads_that_guild(self):
        other = DiscordGuild.objects.create(guild_id=11, name="Other")
        self.connect(self.guild, 1)
        self.connect(other, 2)
        with patch.object(
            DiscordClient, "get_members", return_value=[member(5)]
        ) as get:
            self.assertEqual(
                1, snapshot_corporation_guild_members(self.guild.pk)
            )
        self.assertEqual(1, get.call_count)
        self.assertIsNone(usable_member_ids(other))

    def test_snapshot_for_a_guild_that_is_not_connected_reads_nothing(self):
        with patch.object(
            DiscordClient, "get_members", return_value=[member(5)]
        ) as get:
            self.assertEqual(
                0, snapshot_corporation_guild_members(self.guild.pk)
            )
        get.assert_not_called()

    def test_snapshot_for_a_missing_guild_pk_is_harmless(self):
        with patch.object(DiscordClient, "get_members") as get:
            self.assertEqual(0, snapshot_corporation_guild_members(987654))
        get.assert_not_called()

    def test_two_corporations_on_one_server_are_read_once(self):
        self.connect(self.guild, 1)
        self.connect(self.guild, 2)
        self.assertEqual([self.guild], list(corporation_guilds()))

    def test_snapshot_exactly_at_the_usable_limit(self):
        save_member_snapshot(self.guild, [member(1)])
        DiscordGuild.objects.filter(pk=self.guild.pk).update(
            member_list_read_at=timezone.now()
            - USABLE_FOR
            + timedelta(seconds=30)
        )
        self.guild.refresh_from_db()
        self.assertEqual({1}, usable_member_ids(self.guild))

    def test_full_page_then_empty_page_ends_the_read(self):
        first = [member(i) for i in range(1, 1001)]
        client = DiscordClient.for_guild(5)
        with patch.object(
            DiscordClient, "get", side_effect=[first, []]
        ) as get:
            self.assertEqual(1000, len(client.get_members()))
        self.assertEqual(2, get.call_count)

    def test_a_page_failing_midway_raises_instead_of_returning_partial(self):
        first = [member(i) for i in range(1, 1001)]
        client = DiscordClient.for_guild(5)
        with patch.object(
            DiscordClient,
            "get",
            side_effect=[first, requests.ConnectionError("down")],
        ):
            with self.assertRaises(Exception):
                client.get_members()

    def test_a_page_returning_none_midway_is_not_a_complete_list(self):
        """A None/error body after a full page must not read as the end."""
        first = [member(i) for i in range(1, 1001)]
        client = DiscordClient.for_guild(5)
        with patch.object(DiscordClient, "get", side_effect=[first, None]):
            try:
                members = client.get_members()
            except Exception:  # pylint: disable=broad-except
                return
        self.assertNotEqual(1000, len(members))

    def test_a_dict_error_body_is_not_a_member_list(self):
        client = DiscordClient.for_guild(5)
        with patch.object(
            DiscordClient, "get", return_value={"message": "Missing Access"}
        ):
            try:
                members = client.get_members()
            except Exception:  # pylint: disable=broad-except
                return
        self.assertFalse(members)
