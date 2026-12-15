"""The DM sent when a help ticket closes links back to the ticket thread,
so the opener can read the replies after the thread is archived."""

import unittest
from unittest.mock import AsyncMock, MagicMock

from app.tickets.close_flow import _send_close_notice_dm

THREAD_URL = "https://discord.com/channels/1/2"


class CloseNoticeDmTestCase(unittest.IsolatedAsyncioTestCase):
    async def _send(self, close_reason="Fixed in the latest release"):
        opener = MagicMock()
        opener.send = AsyncMock()
        client = MagicMock()
        client.fetch_user = AsyncMock(return_value=opener)
        closed_by = MagicMock(display_name="Helper")
        thread = MagicMock(jump_url=THREAD_URL)
        await _send_close_notice_dm(
            client,
            opener_discord_id=42,
            closed_by=closed_by,
            close_reason=close_reason,
            thread=thread,
        )
        client.fetch_user.assert_awaited_once_with(42)
        opener.send.assert_awaited_once()
        return opener.send.await_args.args[0]

    async def test_dm_links_to_the_ticket_thread(self):
        content = await self._send()
        self.assertIn(THREAD_URL, content)
        self.assertIn("closed by Helper", content)
        self.assertIn("Fixed in the latest release", content)

    async def test_dm_links_to_the_thread_without_a_reason(self):
        content = await self._send(close_reason="  ")
        self.assertIn("No reason specified", content)
        self.assertIn(THREAD_URL, content)
