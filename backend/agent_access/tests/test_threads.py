"""create_thread on the Discord MCP."""

from unittest import mock

from django.test import override_settings

from agent_access import thread_tools, tools
from agent_access.discord_api import AgentDiscordError
from agent_access.models import (
    AgentDiscordCall,
    AgentDiscordPostTarget,
    AgentDiscordReadBlock,
    AgentDiscordSettings,
)
from agent_access.tests.test_mcp import (
    CATEGORY,
    CHANNEL,
    GUILD,
    THREAD,
    USER,
    McpTestCase,
    fake_get,
)

NEW_THREAD = "600000000000000001"
OTHER_USER = "400000000000000002"
THIRD_USER = "400000000000000003"
NEWS = "200000000000000006"
FORUM = "200000000000000007"
EXTRA = {
    NEWS: {"id": NEWS, "guild_id": GUILD, "type": 5, "name": "news"},
    FORUM: {"id": FORUM, "guild_id": GUILD, "type": 15, "name": "forum"},
}


def get(path, params=None):
    channel = EXTRA.get(path.removeprefix("/channels/"))
    return channel or fake_get(path, params)


class CreateThreadTests(McpTestCase):
    def setUp(self):
        super().setUp()
        self.get.side_effect = get
        for name, value in (
            ("create_thread", {"id": NEW_THREAD, "name": "Intro"}),
            ("add_thread_member", None),
        ):
            patcher = mock.patch.object(
                tools.discord_api, name, return_value=value
            )
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        self.target = AgentDiscordPostTarget.objects.create(
            guild_id=GUILD, channel_id=CHANNEL
        )

    def create(self, **extra):
        return self.call(
            "create_thread",
            **{
                "channel_id": CHANNEL,
                "name": "Intro",
                "member_user_ids": [USER, OTHER_USER],
                **extra,
            },
        )

    def created(self, **extra) -> dict:
        result = self.create(**extra)
        self.assertFalse(result["isError"], result)
        return result["structuredContent"]

    def refused(self, **extra) -> str:
        result = self.create(**extra)
        self.assertTrue(result["isError"], result)
        self.create_thread.assert_not_called()
        return result["content"][0]["text"]

    def test_private_by_default_with_people_and_a_message(self):
        result = self.created(content=f"Meet <@{USER}>")
        self.create_thread.assert_called_once_with(
            CHANNEL,
            {
                "name": "Intro",
                "type": 12,
                "auto_archive_duration": 10080,
                "invitable": False,
            },
        )
        self.assertEqual(
            self.add_thread_member.call_args_list,
            [mock.call(NEW_THREAD, USER), mock.call(NEW_THREAD, OTHER_USER)],
        )
        self.post.assert_called_once_with(
            NEW_THREAD,
            {
                "content": f"Meet <@{USER}>",
                "allowed_mentions": {
                    "parse": [],
                    "users": [USER, OTHER_USER],
                },
            },
        )
        self.assertTrue(result["private"])
        self.assertEqual(result["thread_id"], NEW_THREAD)
        self.assertEqual(
            result["url"],
            f"https://discord.com/channels/{GUILD}/{NEW_THREAD}",
        )
        self.assertEqual(result["not_added"], [])
        call = AgentDiscordCall.objects.get()
        self.assertTrue(call.is_write and call.ok)
        self.assertEqual((call.guild_id, call.channel_id), (GUILD, CHANNEL))

    def test_public_thread_needs_nobody(self):
        result = self.created(private=False, member_user_ids=[])
        payload = self.create_thread.call_args.args[1]
        self.assertEqual(payload["type"], 11)
        self.assertNotIn("invitable", payload)
        self.assertFalse(result["private"])
        self.add_thread_member.assert_not_called()
        self.post.assert_not_called()

    def test_private_thread_needs_people(self):
        self.assertIn("member_user_ids", self.refused(member_user_ids=[]))

    def test_same_person_twice_is_added_once(self):
        self.created(member_user_ids=[USER, USER])
        self.add_thread_member.assert_called_once_with(NEW_THREAD, USER)

    def test_person_who_cannot_be_added_is_reported_and_not_pinged(self):
        self.add_thread_member.side_effect = [
            AgentDiscordError("no", 403),
            None,
        ]
        result = self.created(content="Hello")
        self.assertEqual(result["added_user_ids"], [OTHER_USER])
        self.assertEqual(result["not_added"][0]["user_id"], USER)
        self.assertIn("can't see", result["not_added"][0]["reason"])
        mentions = self.post.call_args.args[1]["allowed_mentions"]
        self.assertEqual(mentions["users"], [OTHER_USER])

    def test_rate_limit_stops_adding_but_keeps_the_thread(self):
        self.add_thread_member.side_effect = [
            None,
            AgentDiscordError("Discord rate limit; retry after 3s", 429),
        ]
        result = self.created(member_user_ids=[USER, OTHER_USER, THIRD_USER])
        self.assertEqual(self.add_thread_member.call_count, 2)
        self.assertEqual(result["added_user_ids"], [USER])
        self.assertEqual(
            [(n["user_id"], n["reason"]) for n in result["not_added"]],
            [
                (OTHER_USER, "Discord rate limit; retry after 3s"),
                (THIRD_USER, "Discord rate limit; retry after 3s"),
            ],
        )

    def test_no_answer_stops_adding(self):
        self.add_thread_member.side_effect = AgentDiscordError("No answer")
        result = self.created()
        self.add_thread_member.assert_called_once()
        self.assertEqual(len(result["not_added"]), 2)

    def test_a_refused_person_does_not_stop_the_rest(self):
        self.add_thread_member.side_effect = [
            AgentDiscordError("Discord refused the request (400)", 400),
            None,
        ]
        result = self.created()
        self.assertEqual(result["added_user_ids"], [OTHER_USER])
        self.assertIn("400", result["not_added"][0]["reason"])

    def test_slow_adds_stop_in_time_to_answer(self):
        with mock.patch.object(thread_tools, "time") as clock:
            # The start, before each add, before the message.
            clock.monotonic.side_effect = [0, 1, 13, 19]
            result = self.created(content="Hello")
        self.assertEqual(result["added_user_ids"], [USER])
        self.assertIn("slow", result["not_added"][0]["reason"])
        self.assertIsNotNone(result["message_id"])

    def test_very_slow_create_skips_the_message_too(self):
        with mock.patch.object(thread_tools, "time") as clock:
            clock.monotonic.side_effect = [0, 24, 24]
            result = self.created(content="Hello")
        self.assertEqual(result["thread_id"], NEW_THREAD)
        self.assertEqual(len(result["not_added"]), 2)
        self.assertIn("send_message", result["message_error"])
        self.post.assert_not_called()

    def test_unconfirmed_thread_says_to_look_before_retrying(self):
        for status in (None, 502):
            with self.subTest(status=status):
                self.create_thread.side_effect = AgentDiscordError(
                    "Discord did not answer; try again", status
                )
                result = self.create()
                self.assertTrue(result["isError"])
                text = result["content"][0]["text"]
                self.assertIn("list_active_threads", text)
                self.assertNotIn("try again", text)

    def test_other_discord_refusals_are_passed_on(self):
        self.create_thread.side_effect = AgentDiscordError(
            "Discord rate limit; retry after 3s", 429
        )
        self.assertIn("rate limit", self.create()["content"][0]["text"])

    def test_failed_message_still_returns_the_thread(self):
        self.post.side_effect = AgentDiscordError("Discord did not answer")
        result = self.created(content="Hello")
        self.assertEqual(result["thread_id"], NEW_THREAD)
        self.assertIsNone(result["message_id"])
        self.assertIn("did not answer", result["message_error"])
        self.assertTrue(AgentDiscordCall.objects.get().ok)

    def test_missing_bot_permission_is_named(self):
        self.create_thread.side_effect = AgentDiscordError("no", 403)
        result = self.create()
        self.assertTrue(result["isError"])
        self.assertIn("Create Private Threads", result["content"][0]["text"])
        self.add_thread_member.assert_not_called()

    def test_refused_without_a_post_target(self):
        self.target.delete()
        self.assertIn("not allowed", self.refused())

    def test_refused_when_the_target_excludes_threads(self):
        self.target.include_threads = False
        for channel_id in (CHANNEL, ""):
            self.target.channel_id = channel_id
            self.target.save()
            with self.subTest(channel_id=channel_id):
                self.assertIn("include threads", self.refused())
                with override_settings(DISCORD_HELP_CHANNEL_ID=int(CHANNEL)):
                    self.assertIn("include threads", self.refused())

    def test_refused_when_the_target_is_another_channel(self):
        self.target.channel_id = NEWS
        self.target.save()
        self.assertIn("not allowed", self.refused())

    def test_refused_in_a_blocked_category(self):
        AgentDiscordReadBlock.objects.create(
            guild_id=GUILD, channel_id=CATEGORY
        )
        self.assertIn("blocked", self.refused())

    def test_refused_in_help_without_a_target(self):
        self.target.delete()
        with override_settings(DISCORD_HELP_CHANNEL_ID=int(CHANNEL)):
            self.refused()

    def test_refused_for_a_read_only_key(self):
        self.key.can_write = False
        self.key.save()
        self.assertIn("read-only", self.refused())

    def test_refused_when_writes_are_off(self):
        AgentDiscordSettings.objects.update_or_create(
            pk=1, defaults={"writes_enabled": False}
        )
        self.assertIn("switched off", self.refused())

    def test_counts_toward_the_write_limit(self):
        AgentDiscordSettings.objects.update_or_create(
            pk=1, defaults={"writes_per_minute": 1}
        )
        self.created()
        with self.assertLogs("agent_access.mcp", "ERROR"):
            self.assertTrue(self.create()["isError"])
        self.create_thread.assert_called_once()

    def test_channel_types(self):
        AgentDiscordPostTarget.objects.create(guild_id=GUILD)
        self.assertIn("Announcement", self.refused(channel_id=NEWS))
        for channel_id in (FORUM, THREAD, CATEGORY):
            with self.subTest(channel_id=channel_id):
                self.assertIn("text or", self.refused(channel_id=channel_id))
        self.created(channel_id=NEWS, private=False)
        self.assertEqual(self.create_thread.call_args.args[1]["type"], 10)

    def test_largest_allowed_arguments(self):
        people = [str(int(USER) + n) for n in range(10)]
        result = self.created(
            name="x" * 100, content="x" * 2000, member_user_ids=people
        )
        self.assertEqual(result["added_user_ids"], people)

    def test_bad_arguments(self):
        for bad in (
            {"name": "  "},
            {"name": "x" * 101},
            {"name": 5},
            {"content": "x" * 2001},
            {"private": "false"},
            {"member_user_ids": USER},
            {"member_user_ids": ["someone"]},
            {"member_user_ids": [str(int(USER) + n) for n in range(11)]},
        ):
            with self.subTest(bad=str(bad)[:60]):
                self.refused(**bad)


class AddThreadMembersTests(McpTestCase):
    """THREAD is a private thread under CHANNEL."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(tools.discord_api, "add_thread_member")
        self.add = patcher.start()
        self.addCleanup(patcher.stop)

    def add_people(self, channel_id=THREAD, people=(USER,)):
        return self.call(
            "add_thread_members",
            channel_id=channel_id,
            member_user_ids=list(people),
        )

    def allow(self, **extra):
        AgentDiscordPostTarget.objects.create(
            guild_id=GUILD, channel_id=CHANNEL, **extra
        )

    def test_adds_and_reports(self):
        self.allow()
        self.add.side_effect = [None, AgentDiscordError("no", 404)]
        result = self.add_people(people=(USER, OTHER_USER))
        self.assertFalse(result["isError"], result)
        output = result["structuredContent"]
        self.assertEqual(output["added_user_ids"], [USER])
        self.assertEqual(output["not_added"][0]["user_id"], OTHER_USER)
        self.assertTrue(AgentDiscordCall.objects.get().is_write)

    def test_refused_where_the_agent_may_not_post(self):
        self.assertTrue(self.add_people()["isError"])
        self.allow(include_threads=False)
        self.assertTrue(self.add_people()["isError"])
        self.add.assert_not_called()

    def test_needs_a_thread_and_people(self):
        self.allow()
        self.assertTrue(self.add_people(channel_id=CHANNEL)["isError"])
        self.assertTrue(self.add_people(people=())["isError"])
        self.add.assert_not_called()


class DiscordCallTests(McpTestCase):
    """The requests Discord gets."""

    def test_paths(self):
        with mock.patch.object(tools.discord_api, "_request") as request:
            tools.discord_api.create_thread(CHANNEL, {"name": "Intro"})
            tools.discord_api.add_thread_member(NEW_THREAD, USER)
        self.assertEqual(
            request.call_args_list,
            [
                mock.call(
                    "POST",
                    f"/channels/{CHANNEL}/threads",
                    json={"name": "Intro"},
                ),
                mock.call(
                    "PUT", f"/channels/{NEW_THREAD}/thread-members/{USER}"
                ),
            ],
        )
