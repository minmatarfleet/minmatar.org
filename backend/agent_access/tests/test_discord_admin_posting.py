"""A superuser's admin sign-in posts in any channel of an allowed server."""

from unittest import mock

from agent_access import tools
from agent_access.keys import create_key
from agent_access.models import (
    AgentDiscordPostTarget,
    AgentDiscordSettings,
    AgentDiscordReadBlock,
)
from agent_access.tests.pilot_helpers import PilotTestCase
from agent_access.tests.test_mcp import (
    CHANNEL,
    GUILD,
    OTHER_GUILD,
    THREAD,
    USER,
    fake_get,
)

# #chat: a channel in GUILD with no post target of its own.
CHAT = "200000000000000004"
# A channel in OTHER_GUILD, a server with no post target at all.
ELSEWHERE = "200000000000000005"
EXTRA = {
    CHAT: {"id": CHAT, "guild_id": GUILD, "type": 0, "name": "chat"},
    ELSEWHERE: {
        "id": ELSEWHERE,
        "guild_id": OTHER_GUILD,
        "type": 0,
        "name": "general",
    },
}


def get(path, params=None):
    parts = path.split("/")
    if path.startswith("/channels/") and len(parts) == 3:
        if parts[2] in EXTRA:
            return EXTRA[parts[2]]
    return fake_get(path, params)


class AdminSignInPostingTests(PilotTestCase):
    def setUp(self):
        super().setUp()
        for target, name, kwargs in (
            (tools.discord_api, "get", {"side_effect": get}),
            (
                tools.discord_api,
                "post_message",
                {"return_value": {"id": "500000000000000001"}},
            ),
        ):
            patcher = mock.patch.object(target, name, **kwargs)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        # GUILD is allowed through one channel's post target only.
        AgentDiscordPostTarget.objects.create(
            guild_id=GUILD, channel_id=THREAD
        )
        self.token = self.sign_in(self.superuser(), scope="pilot admin")[
            "access_token"
        ]

    def send(self, channel_id, **extra):
        reply = self.call_tool(
            self.token,
            "send_message",
            {"channel_id": channel_id, "content": "First post!", **extra},
        ).json()
        return reply["result"]

    def test_any_channel_of_an_allowed_server(self):
        result = self.send(CHAT)
        self.assertFalse(result["isError"], result)
        self.assertEqual(self.post_message.call_args.args[0], CHAT)

    def test_can_post_says_so(self):
        reply = self.call_tool(
            self.token, "get_channel_info", {"channel_id": CHAT}
        ).json()["result"]
        self.assertTrue(reply["structuredContent"]["can_post"])

    def test_creates_a_thread_in_any_channel_of_an_allowed_server(self):
        thread = "600000000000000001"
        arguments = {"name": "Intro", "member_user_ids": [USER]}
        with (
            mock.patch.object(
                tools.discord_api, "create_thread", return_value={"id": thread}
            ) as create,
            mock.patch.object(tools.discord_api, "add_thread_member") as add,
        ):
            results = [
                self.call_tool(
                    self.token,
                    "create_thread",
                    {"channel_id": channel_id, **arguments},
                ).json()["result"]
                for channel_id in (CHAT, ELSEWHERE)
            ]
        self.assertFalse(results[0]["isError"], results[0])
        self.assertTrue(results[1]["isError"], "a server with no target")
        self.assertEqual(create.call_args.args[0], CHAT)
        create.assert_called_once()
        add.assert_called_once_with(thread, USER)

    def test_not_in_a_server_without_post_targets(self):
        result = self.send(ELSEWHERE)
        self.assertTrue(result["isError"])
        self.post_message.assert_not_called()

    def test_read_blocked_channel_stays_closed(self):
        AgentDiscordReadBlock.objects.create(guild_id=GUILD, channel_id=CHAT)
        self.assertTrue(self.send(CHAT)["isError"])
        self.post_message.assert_not_called()

    def test_embed_reaches_discord(self):
        result = self.send(
            CHAT,
            content="",
            embeds=[
                {
                    "title": "Our first Instagram post",
                    "url": "https://www.instagram.com/minmatarfleet/",
                    "color": 0xB33A3A,
                    "footer": {"text": "Minmatar Fleet"},
                }
            ],
        )
        self.assertFalse(result["isError"], result)
        payload = self.post_message.call_args.args[1]
        self.assertEqual(
            payload["embeds"][0]["footer"], {"text": "Minmatar Fleet"}
        )
        self.assertEqual(payload["embeds"][0]["color"], 0xB33A3A)


class StoredKeyStaysNarrowTests(PilotTestCase):
    """A stored key still needs a target for the channel itself."""

    def test_stored_key_refused_in_untargeted_channel(self):
        AgentDiscordPostTarget.objects.create(
            guild_id=GUILD, channel_id=CHANNEL
        )
        key, _ = create_key("stored")
        ctx = tools.Context(key=key, settings=AgentDiscordSettings.get())
        self.assertFalse(tools.can_post(ctx, EXTRA[CHAT]))
