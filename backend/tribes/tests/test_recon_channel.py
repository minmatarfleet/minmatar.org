"""Recon's Discord role and private channel, made by migration 0069."""

from unittest.mock import MagicMock

from django.apps import apps
from django.contrib.auth.models import Group
from django.test import TestCase

from discord.models import DiscordRole
from tribes.helpers.recon_channel import (
    GUILD_ID,
    TRIBES_CATEGORY_ID,
    make_recon_channel,
)
from tribes.models import TribeGroup
from tribes.tests.test_signals import (  # noqa: F401  # pylint: disable=unused-import
    setUpModule,
)

CATEGORY = {"id": str(TRIBES_CATEGORY_ID), "name": "Tribes"}


class ReconChannelTests(TestCase):
    def setUp(self):
        # Seeded by the migrations.
        self.recon = TribeGroup.objects.get(code="intel.scouts")
        self.client = MagicMock(guild_id=GUILD_ID)
        self.client.get_guild_channels_raw.return_value = [CATEGORY]
        self.client.get_roles.return_value = []
        self.client.create_role.return_value.json.return_value = {"id": "501"}
        self.client.post.return_value.json.return_value = {"id": "601"}

    def _run(self):
        made = make_recon_channel(apps, self.client)
        self.recon.refresh_from_db()
        return made

    def _assert_nothing_made(self):
        self.client.create_role.assert_not_called()
        self.client.post.assert_not_called()
        self.assertIsNone(self.recon.discord_channel_id)

    def test_makes_the_role_and_a_channel_only_recon_sees(self):
        self.assertTrue(self._run())

        self.assertEqual(self.recon.group.name, "Recon")
        role = DiscordRole.objects.get(group=self.recon.group)
        self.assertEqual(role.role_id, 501)
        self.assertEqual(self.recon.discord_channel_id, 601)
        channel = self.client.post.call_args.kwargs["json"]
        self.assertEqual(channel["parent_id"], str(TRIBES_CATEGORY_ID))
        self.assertEqual(
            channel["permission_overwrites"],
            [
                {"id": str(GUILD_ID), "type": 0, "allow": "0", "deny": "1024"},
                {"id": "501", "type": 0, "allow": "68608", "deny": "0"},
            ],
        )

    def test_second_run_makes_nothing(self):
        self._run()
        self.client.reset_mock()

        self.assertFalse(self._run())
        self.client.create_role.assert_not_called()
        self.client.post.assert_not_called()

    def test_a_role_it_already_has_is_used(self):
        self.recon.group = Group.objects.create(name="Recon")
        self.recon.save()
        DiscordRole.objects.create(
            role_id=77, name="Recon", group=self.recon.group
        )

        self.assertTrue(self._run())

        self.client.create_role.assert_not_called()
        overwrites = self.client.post.call_args.kwargs["json"][
            "permission_overwrites"
        ]
        self.assertEqual(overwrites[1]["id"], "77")

    def test_a_channel_or_role_made_by_hand_is_left_alone(self):
        self.client.get_guild_channels_raw.return_value = [
            CATEGORY,
            {"id": "9", "name": "recon"},
        ]
        with self.assertLogs("tribes.helpers.recon_channel", "ERROR"):
            self.assertFalse(self._run())
        self._assert_nothing_made()

        self.client.get_guild_channels_raw.return_value = [CATEGORY]
        self.client.get_roles.return_value = [{"id": "5", "name": "recon"}]
        with self.assertLogs("tribes.helpers.recon_channel", "ERROR"):
            self.assertFalse(self._run())
        self._assert_nothing_made()

    def test_another_server_is_never_touched(self):
        self.client.guild_id = 1
        self.assertFalse(self._run())
        self._assert_nothing_made()

    def test_a_failed_channel_keeps_the_role_for_the_next_run(self):
        self.client.post.side_effect = RuntimeError("Discord is down")
        with self.assertRaises(RuntimeError):
            self._run()

        self.recon.refresh_from_db()
        self.assertEqual(self.recon.group.name, "Recon")
        self.assertIsNone(self.recon.discord_channel_id)
