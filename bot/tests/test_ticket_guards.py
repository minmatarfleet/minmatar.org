"""A close button only closes the ticket of the thread it is in, and a pilot
can't open tickets faster than the cooldown."""

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import discord

from app.tickets import close_flow, ticket_flow


class CloseButtonTestCase(unittest.IsolatedAsyncioTestCase):
    async def _close(self, ticket_thread_id, channel_id):
        interaction = MagicMock()
        interaction.user = MagicMock(spec=discord.Member)
        interaction.user.id = 7
        interaction.channel = MagicMock(spec=discord.Thread)
        interaction.channel.id = channel_id
        interaction.response.defer = AsyncMock()
        interaction.response.send_message = AsyncMock()
        interaction.followup.send = AsyncMock()
        interaction.client.fetch_user = AsyncMock()
        ticket = MagicMock(thread_id=ticket_thread_id, opener_discord_id=7)
        with (
            patch.object(close_flow, "fetch_help_ticket", return_value=ticket),
            patch.object(close_flow, "close_help_ticket") as close_api,
            patch.object(close_flow.asyncio, "sleep", new=AsyncMock()),
        ):
            await close_flow.close_ticket(interaction, 5)
        return interaction, close_api

    async def test_a_ticket_id_from_another_thread_is_refused(self):
        interaction, close_api = await self._close(
            ticket_thread_id=111, channel_id=222
        )
        close_api.assert_not_called()
        self.assertIn(
            "doesn't belong", interaction.followup.send.await_args.args[0]
        )

    async def test_the_threads_own_ticket_closes(self):
        interaction, close_api = await self._close(
            ticket_thread_id=222, channel_id=222
        )
        close_api.assert_called_once()


class CooldownTestCase(unittest.TestCase):
    def setUp(self):
        ticket_flow._last_ticket_at.clear()

    def test_a_pilot_waits_between_tickets(self):
        self.assertEqual(0, ticket_flow.ticket_cooldown_left(1, now=100.0))
        ticket_flow.start_ticket_cooldown(1, now=100.0)
        self.assertEqual(60, ticket_flow.ticket_cooldown_left(1, now=100.0))
        self.assertEqual(11, ticket_flow.ticket_cooldown_left(1, now=149.0))
        self.assertEqual(0, ticket_flow.ticket_cooldown_left(1, now=160.0))

    def test_the_cooldown_is_per_pilot(self):
        ticket_flow.start_ticket_cooldown(1, now=100.0)
        self.assertEqual(0, ticket_flow.ticket_cooldown_left(2, now=100.0))
