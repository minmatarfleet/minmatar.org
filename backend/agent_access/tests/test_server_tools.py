"""Creating and editing the main Discord server's channels and roles, with
no way to delete or to hand out a moderator's rights."""

from unittest import mock

from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import override_settings

from agent_access import discord_api, mcp, pilot, server_tools
from agent_access.discord_api import AgentDiscordError
from agent_access.models import (
    AgentDiscordCall,
    AgentDiscordReadBlock,
    AgentDiscordSettings,
)
from agent_access.tests.pilot_helpers import PilotTestCase
from agent_access.tests.test_mcp import GUILD, OTHER_GUILD, USER
from discord.models import DiscordRole
from tribes.helpers.discord_channels import CACHE_KEY

STAFF = "200000000000000011"
CHAT = "200000000000000012"
VOICE = "200000000000000013"
THREAD = "200000000000000014"
ELSEWHERE = "200000000000000015"
NEW = "200000000000000099"
FC = "600000000000000001"
BOT_ROLE = "600000000000000002"
VIEW, SEND = 1 << 10, 1 << 11
MANAGE_CHANNELS = 1 << 4


def overwrite(target, allow=0, deny=0, kind=0):
    return {
        "id": target,
        "type": kind,
        "allow": str(allow),
        "deny": str(deny),
    }


class ServerCase(PilotTestCase):
    def setUp(self):
        super().setUp()
        self.channels = {
            STAFF: {
                "id": STAFF,
                "guild_id": GUILD,
                "type": 4,
                "name": "Staff",
                "permission_overwrites": [
                    overwrite(GUILD, deny=VIEW),
                    overwrite(FC, allow=VIEW | MANAGE_CHANNELS),
                ],
            },
            CHAT: {
                "id": CHAT,
                "guild_id": GUILD,
                "type": 0,
                "name": "chat",
                "topic": "Old topic",
                "parent_id": None,
                "permission_overwrites": [
                    overwrite(FC, allow=VIEW | MANAGE_CHANNELS, deny=SEND)
                ],
            },
            VOICE: {
                "id": VOICE,
                "guild_id": GUILD,
                "type": 2,
                "name": "Comms",
            },
            THREAD: {
                "id": THREAD,
                "guild_id": GUILD,
                "type": 11,
                "name": "talk",
                "parent_id": CHAT,
            },
            ELSEWHERE: {
                "id": ELSEWHERE,
                "guild_id": OTHER_GUILD,
                "type": 0,
                "name": "general",
            },
        }
        self.roles = [
            {"id": GUILD, "name": "@everyone"},
            {"id": FC, "name": "FC", "color": 0xFF0000},
            {"id": BOT_ROLE, "name": "Some app", "managed": True},
        ]
        settings = override_settings(DISCORD_GUILD_ID=int(GUILD))
        settings.enable()
        self.addCleanup(settings.disable)
        self.http = mock.patch.object(
            discord_api, "_request", side_effect=self.discord
        ).start()
        self.addCleanup(mock.patch.stopall)
        self.key = self.sign_in(self.superuser(), scope="pilot admin")[
            "access_token"
        ]

    def discord(self, method, path, **kwargs):
        """Discord, as far as these tools use it."""
        parts = path.strip("/").split("/")
        sent = kwargs.get("json") or {}
        if method == "GET" and parts[0] == "channels":
            return self.channels[parts[1]]
        if method == "GET" and parts[2] == "channels":
            return list(self.channels.values())
        if method == "GET" and parts[2] == "roles":
            return self.roles
        if method == "GET" and parts[2] == "members":
            return {"user": {"id": parts[3]}}
        if method == "POST":
            return {"id": NEW, **sent}
        if method == "PATCH" and parts[0] == "channels":
            return {**self.channels[parts[1]], **sent}
        if method == "PATCH":
            return {**self.roles[1], **sent}
        if method == "PUT":
            return None
        raise AssertionError(f"unexpected {method} {path}")

    def result(self, tool, **args):
        return self.call_tool(self.key, tool, args).json()["result"]

    def done(self, tool, **args):
        result = self.result(tool, **args)
        self.assertFalse(result["isError"], result)
        return result["structuredContent"]

    def refused(self, tool, **args):
        result = self.result(tool, **args)
        self.assertTrue(result["isError"], result)
        self.assertEqual(self.writes(), [])
        return result["content"][0]["text"]

    def writes(self):
        return [
            call for call in self.http.call_args_list if call.args[0] != "GET"
        ]

    def sent(self):
        (call,) = self.writes()
        return call.kwargs["json"]


class WhoMayTest(ServerCase):
    def test_only_an_admin_sign_in_is_offered_them(self):
        names = {tool.name for tool in server_tools.SERVER_TOOLS}
        self.assertLessEqual(names, set(self.tool_names(self.key)))
        plain = self.sign_in(self.superuser("other"))["access_token"]
        self.assertTrue(names.isdisjoint(self.tool_names(plain)))
        # Agent keys run without a person there.
        self.assertTrue(names.isdisjoint(t.name for t in mcp.DISCORD.tools))

    def test_nothing_deletes(self):
        self.assertFalse(
            [name for name in pilot.ALL_TOOLS if "delete" in name]
        )
        for tool, args in (
            ("create_channel", {"name": "new", "kind": "text"}),
            ("edit_channel", {"channel_id": CHAT, "name": "new"}),
            (
                "set_channel_permissions",
                {
                    "channel_id": CHAT,
                    "role_id": FC,
                    "default": ["view_channel"],
                },
            ),
            ("create_role", {"name": "Scouts"}),
            ("edit_role", {"role_id": FC, "color": "#ffffff"}),
        ):
            self.done(tool, **args)
        self.assertNotIn("DELETE", {c.args[0] for c in self.writes()})
        self.assertEqual(len(self.writes()), 5)

    def test_an_app_is_told_which_ones_change_something(self):
        for tool in server_tools.SERVER_TOOLS:
            hints = tool.definition()["annotations"]
            self.assertEqual(
                hints["destructiveHint"],
                tool.name.startswith(("edit_", "set_")),
            )
            self.assertEqual(
                hints["readOnlyHint"], tool.name.startswith("get_")
            )

    def test_the_write_switch_stops_them(self):
        AgentDiscordSettings.objects.update_or_create(
            pk=1, defaults={"writes_enabled": False}
        )
        self.assertIn(
            "switched off",
            self.refused("create_channel", name="new", kind="text"),
        )
        self.done("get_channel_settings", channel_id=CHAT)

    def test_only_the_main_server(self):
        self.assertIn(
            "Only the main",
            self.refused("edit_channel", channel_id=ELSEWHERE, name="new"),
        )
        self.refused("get_channel_settings", channel_id=ELSEWHERE)

    def test_a_blocked_channel_or_category_is_refused(self):
        AgentDiscordReadBlock.objects.create(guild_id=GUILD, channel_id=STAFF)
        self.assertIn(
            "blocked",
            self.refused(
                "create_channel", name="new", kind="text", category_id=STAFF
            ),
        )
        self.refused("get_channel_settings", channel_id=STAFF)

    def test_the_call_and_discords_log_say_who(self):
        self.done("create_channel", name="new", kind="text")
        call = AgentDiscordCall.objects.get(tool="create_channel")
        self.assertTrue(call.is_write)
        self.assertEqual(call.channel_id, NEW)
        (write,) = self.writes()
        self.assertIn("admin", write.kwargs["reason"])


class ChannelTest(ServerCase):
    def test_a_channel_starts_with_its_categorys_permissions(self):
        done = self.done(
            "create_channel",
            name="plans",
            kind="forum",
            category_id=STAFF,
            topic="Next week",
        )
        self.assertEqual(
            self.sent()["permission_overwrites"],
            self.channels[STAFF]["permission_overwrites"],
        )
        self.assertEqual(self.sent()["type"], 15)
        self.assertEqual(done["created"]["topic"], "Next week")
        self.assertIn(NEW, done["url"])

    def test_a_new_channel_is_in_the_sites_channel_list_at_once(self):
        cache.set(CACHE_KEY, [], 60)
        self.addCleanup(cache.delete, CACHE_KEY)
        self.done("create_channel", name="plans", kind="text")
        self.assertIsNone(cache.get(CACHE_KEY))

    def test_a_private_channel_is_hidden_from_the_start(self):
        self.done("create_channel", name="plans", kind="text", private=True)
        self.assertEqual(
            self.sent()["permission_overwrites"],
            [overwrite(GUILD, deny=VIEW)],
        )

    def test_private_in_a_category_lets_nobody_in(self):
        self.done(
            "create_channel",
            name="plans",
            kind="text",
            private=True,
            category_id=STAFF,
        )
        for sent in self.sent()["permission_overwrites"]:
            self.assertFalse(int(sent["allow"]) & VIEW, sent)

    def test_an_empty_or_odd_value_never_makes_a_public_channel(self):
        base = {"name": "plans", "kind": "text"}
        for odd in (
            {"category_id": ""},
            {"category_id": None},
            {"private": 1},
            {"private": None},
            {"kind": ["text"]},
        ):
            text = self.refused("create_channel", **{**base, **odd})
            self.assertNotIn("Internal error", text)

    def test_a_second_one_with_the_same_name_is_refused(self):
        self.assertIn(
            "that name there already",
            self.refused("create_channel", name="Chat", kind="text"),
        )

    def test_what_a_kind_does_not_have_is_refused(self):
        self.assertIn(
            "has no topic",
            self.refused(
                "create_channel", name="talk", kind="voice", topic="x"
            ),
        )
        self.refused(
            "create_channel", name="x", kind="category", category_id=STAFF
        )
        self.refused("create_channel", name="x", kind="text", category_id=CHAT)
        self.refused("create_channel", name=" ", kind="text")
        self.refused("edit_channel", channel_id=VOICE, user_limit=100)
        self.refused("edit_channel", channel_id=CHAT)
        self.refused("edit_channel", channel_id=THREAD, name="x")

    def test_an_edit_changes_only_what_is_sent(self):
        done = self.done("edit_channel", channel_id=CHAT, topic="New topic")
        self.assertEqual(self.sent(), {"topic": "New topic"})
        self.assertEqual(done["before"]["topic"], "Old topic")
        self.assertEqual(done["after"]["topic"], "New topic")

    def test_moving_a_channel_leaves_its_permissions(self):
        self.done("edit_channel", channel_id=CHAT, category_id=STAFF)
        self.assertEqual(self.sent(), {"parent_id": STAFF})
        call = AgentDiscordCall.objects.get(tool="edit_channel")
        self.assertEqual(call.channel_id, CHAT)

    def test_no_answer_from_discord_says_it_may_be_done(self):
        answer = self.http.side_effect

        def silent(method, path, **kwargs):
            if method != "GET":
                raise AgentDiscordError("Discord did not answer; try again")
            return answer(method, path, **kwargs)

        self.http.side_effect = silent
        result = self.result("create_channel", name="new", kind="text")
        self.assertIn("list_channels", result["content"][0]["text"])


class PermissionTest(ServerCase):
    def test_rights_that_are_not_named_stay(self):
        done = self.done(
            "set_channel_permissions",
            channel_id=CHAT,
            role_id=FC,
            allow=["send_messages"],
            deny=["view_channel"],
        )
        self.assertEqual(
            self.sent(),
            {
                "type": 0,
                "allow": str(SEND | MANAGE_CHANNELS),
                "deny": str(VIEW),
            },
        )
        self.assertEqual(
            done["before"]["allow"], ["view_channel", server_tools.OTHER]
        )
        self.assertEqual(done["after"]["deny"], ["view_channel"])

    def test_default_takes_a_right_out_of_both(self):
        self.done(
            "set_channel_permissions",
            channel_id=CHAT,
            role_id=FC,
            default=["view_channel", "send_messages"],
        )
        self.assertEqual(self.sent()["allow"], str(MANAGE_CHANNELS))
        self.assertEqual(self.sent()["deny"], "0")

    def synced_channel(self):
        self.channels[CHAT].update(
            parent_id=STAFF,
            permission_overwrites=list(
                self.channels[STAFF]["permission_overwrites"]
            ),
        )
        return {
            "channel_id": STAFF,
            "role_id": FC,
            "allow": ["send_messages"],
        }

    def test_channels_that_follow_a_category_are_named_first(self):
        args = self.synced_channel()
        told = self.refused("set_channel_permissions", **args)
        self.assertIn(f"chat ({CHAT})", told)
        done = self.done("set_channel_permissions", **args, synced_too=True)
        self.assertEqual(done["changed_too"], [f"chat ({CHAT})"])

    def test_a_blocked_channel_does_not_change_with_its_category(self):
        args = self.synced_channel()
        AgentDiscordReadBlock.objects.create(guild_id=GUILD, channel_id=CHAT)
        told = self.refused("set_channel_permissions", **args, synced_too=True)
        self.assertNotIn(CHAT, told)

    def test_one_member(self):
        self.done(
            "set_channel_permissions",
            channel_id=VOICE,
            user_id=USER,
            allow=["connect"],
        )
        self.assertEqual(self.sent()["type"], 1)

    def test_a_moderators_right_cannot_be_given(self):
        for right in (
            "manage_channels",
            "manage_messages",
            "mention_everyone",
            "administrator",
        ):
            self.assertIn(
                "set on Discord by a person",
                self.refused(
                    "set_channel_permissions",
                    channel_id=CHAT,
                    role_id=FC,
                    allow=[right],
                ),
            )

    def test_an_unclear_call_is_refused(self):
        base = {"channel_id": CHAT}
        see = {"allow": ["view_channel"]}
        tool = "set_channel_permissions"
        self.refused(tool, **base, **see)
        self.refused(tool, **base, **see, role_id=FC, user_id=USER)
        self.refused(tool, **base, role_id=FC)
        self.refused(tool, **base, **see, role_id=FC, deny=["view_channel"])
        self.refused(tool, **base, **see, role_id=STAFF)


class RoleTest(ServerCase):
    def test_a_new_role_has_no_rights(self):
        self.done("create_role", name="Scouts", color="#00ff00")
        self.assertEqual(
            self.sent(),
            {"name": "Scouts", "permissions": "0", "color": 0x00FF00},
        )

    def test_a_role_name_is_used_once(self):
        self.assertIn(FC, self.refused("create_role", name="fc"))
        self.assertIn(
            BOT_ROLE, self.refused("edit_role", role_id=FC, name="Some app")
        )

    def test_an_edit_answers_with_both_looks(self):
        done = self.done(
            "edit_role", role_id=FC, name="Commanders", color="#0000ff"
        )
        self.assertEqual(done["before"]["color"], "#ff0000")
        self.assertEqual(done["after"]["name"], "Commanders")

    def test_a_role_the_site_gives_out_keeps_its_name(self):
        group = Group.objects.create(name="FC")
        DiscordRole.objects.bulk_create(
            [DiscordRole(role_id=int(FC), name="FC", group=group)]
        )
        self.assertIn(
            "on the site", self.refused("edit_role", role_id=FC, name="X")
        )
        self.done("edit_role", role_id=FC, color="#0000ff")

    def test_a_role_with_a_moderators_rights_keeps_its_name(self):
        self.roles[1]["permissions"] = str(MANAGE_CHANNELS)
        self.assertIn(
            "beyond a member",
            self.refused("edit_role", role_id=FC, name="Logistics"),
        )

    def test_everyone_and_app_roles_are_left_alone(self):
        for role in (GUILD, BOT_ROLE):
            self.refused("edit_role", role_id=role, color="#0000ff")

    def test_a_wrong_color_is_refused(self):
        for color in ("red", "#12345", "-12345"):
            self.refused("create_role", name="Scouts", color=color)
