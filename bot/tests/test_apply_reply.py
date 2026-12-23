"""The bot answers a message that is only "apply" in #public, once in a while."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import discord

from app import apply_reply
from app.settings import settings


def _message(content="apply", channel_id=None, bot=False, webhook_id=None):
    message = MagicMock(spec=discord.Message)
    message.content = content
    message.author = SimpleNamespace(bot=bot)
    message.webhook_id = webhook_id
    message.channel = MagicMock()
    message.channel.id = channel_id or settings.DISCORD_PUBLIC_CHANNEL_ID
    message.channel.fetch_message = AsyncMock()
    message.reference = None
    message.reply = AsyncMock()
    return message


class ApplyReplyTestCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        apply_reply._last_answer.clear()

    async def test_answers_apply_in_any_case_with_the_shared_quiz_link(self):
        message = _message("  APPLY ")
        self.assertTrue(await apply_reply.answer_apply(message))
        kwargs = message.reply.await_args.kwargs
        self.assertEqual(kwargs["embed"].title, "Find your corporation")
        links = [(b.label, b.url) for b in kwargs["view"].children]
        self.assertEqual(
            links,
            [
                (
                    "Take the quiz",
                    f"{settings.WEB_URL}/go/apply/quiz",
                ),
                (
                    "See all corporations",
                    f"{settings.WEB_URL}/go/apply/corporations",
                ),
            ],
        )

    async def test_ignores_other_words_channels_bots_and_webhooks(self):
        for message in (
            _message("how do I apply?"),
            _message(""),
            _message(channel_id=42),
            _message(bot=True),
            _message(webhook_id=7),
        ):
            self.assertFalse(await apply_reply.answer_apply(message))
            message.reply.assert_not_awaited()

    async def test_a_reply_to_someone_is_answered_to_them(self):
        newcomer = _message("which corporation?")
        message = _message()
        message.reference = SimpleNamespace(message_id=1, resolved=newcomer)
        await apply_reply.answer_apply(message)
        newcomer.reply.assert_awaited_once()
        message.reply.assert_not_awaited()

    async def test_a_replied_to_message_is_fetched_when_not_cached(self):
        newcomer = _message("which corporation?")
        message = _message()
        message.reference = SimpleNamespace(message_id=1, resolved=None)
        message.channel.fetch_message.return_value = newcomer
        await apply_reply.answer_apply(message)
        newcomer.reply.assert_awaited_once()

    async def test_a_deleted_or_bot_message_leaves_the_answer_on_apply(self):
        deleted = MagicMock(spec=discord.DeletedReferencedMessage)
        for resolved in (deleted, _message("hi", bot=True)):
            apply_reply._last_answer.clear()
            message = _message()
            message.reference = SimpleNamespace(
                message_id=1, resolved=resolved
            )
            await apply_reply.answer_apply(message)
            message.reply.assert_awaited_once()

    async def test_waits_between_answers(self):
        with patch.object(apply_reply.time, "monotonic") as clock:
            clock.return_value = 100.0
            self.assertTrue(await apply_reply.answer_apply(_message()))
            clock.return_value = 100.0 + apply_reply.WAIT_SECONDS - 1
            self.assertFalse(await apply_reply.answer_apply(_message()))
            clock.return_value = 100.0 + apply_reply.WAIT_SECONDS
            self.assertTrue(await apply_reply.answer_apply(_message()))

    async def test_a_failed_answer_does_not_start_the_wait(self):
        failed = _message()
        failed.reply.side_effect = discord.HTTPException(
            MagicMock(status=500, reason="x"), "x"
        )
        self.assertFalse(await apply_reply.answer_apply(failed))
        self.assertTrue(await apply_reply.answer_apply(_message()))


class MessageContentTestCase(unittest.IsolatedAsyncioTestCase):
    def _application(self, **flags):
        application = MagicMock()
        application.flags = discord.ApplicationFlags(**flags)
        return application

    def test_reads_messages_only_when_discord_allows_it(self):
        self.assertFalse(apply_reply.may_read_messages(None))
        self.assertFalse(apply_reply.may_read_messages(self._application()))
        for flag in (
            "gateway_message_content",
            "gateway_message_content_limited",
        ):
            self.assertTrue(
                apply_reply.may_read_messages(self._application(**{flag: True}))
            )

    async def test_the_client_asks_for_messages_only_when_allowed(self):
        # pylint: disable-next=import-outside-toplevel
        from app import client as client_module

        for allowed in (False, True):
            client = client_module.MyClient()
            client._application = self._application(
                gateway_message_content_limited=allowed
            )
            client.tree = MagicMock(sync=AsyncMock())
            with (
                patch.object(client_module, "register_fleet_invite_feedback"),
                patch.object(
                    client_module, "register_campaign_report_commands"
                ),
            ):
                await client.setup_hook()
            self.assertIs(client.intents.message_content, allowed)
