"""The Yes and No buttons on notification DMs that ask a question."""

import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("DISCORD_BOT_TOKEN", "test")
os.environ.setdefault("MINMATAR_API_TOKEN", "test")  # pragma: allowlist secret


def _interaction(user_id=4242):
    interaction = MagicMock()
    interaction.user.id = user_id
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()
    return interaction


class YesNoButtonTest(unittest.IsolatedAsyncioTestCase):
    async def test_custom_ids(self):
        from app.notifications.yes_no import NoButton, YesButton

        self.assertEqual("notif_yes:77", YesButton(77).item.custom_id)
        self.assertEqual("notif_no:77", NoButton(77).item.custom_id)

    async def test_yes_saves_yes_and_answers_privately(self):
        from app.notifications import yes_no

        interaction = _interaction()
        with patch.object(yes_no, "save_feedback", return_value={}) as save:
            await yes_no.YesButton(77).callback(interaction)
        save.assert_called_once_with(77, 4242, True, "")
        interaction.response.defer.assert_awaited_once_with(
            ephemeral=True, thinking=True
        )
        interaction.followup.send.assert_awaited_once_with(
            yes_no.SAVED_YES, ephemeral=True
        )

    async def test_no_saves_no(self):
        from app.notifications import yes_no

        interaction = _interaction()
        with patch.object(yes_no, "save_feedback", return_value={}) as save:
            await yes_no.NoButton(77).callback(interaction)
        save.assert_called_once_with(77, 4242, False, "")
        interaction.followup.send.assert_awaited_once_with(
            yes_no.SAVED_NO, ephemeral=True
        )

    async def test_a_reply_of_the_type_itself(self):
        from app.notifications import yes_no

        interaction = _interaction()
        with patch.object(
            yes_no, "save_feedback", return_value={"reply": "Someone else is"}
        ):
            await yes_no.YesButton(77).callback(interaction)
        interaction.followup.send.assert_awaited_once_with(
            "Someone else is", ephemeral=True
        )

    async def test_someone_else_is_told_so(self):
        from app.notifications import helpful, yes_no

        interaction = _interaction()
        with patch.object(
            yes_no,
            "save_feedback",
            side_effect=helpful.FeedbackRefused("403"),
        ):
            await yes_no.YesButton(77).callback(interaction)
        interaction.followup.send.assert_awaited_once_with(
            helpful.NOT_YOURS, ephemeral=True
        )

    async def test_api_failure_says_it_wasnt_saved(self):
        from app.notifications import helpful, yes_no

        interaction = _interaction()
        with patch.object(
            yes_no, "save_feedback", side_effect=RuntimeError("down")
        ):
            await yes_no.NoButton(77).callback(interaction)
        interaction.followup.send.assert_awaited_once_with(
            helpful.SAVE_FAILED, ephemeral=True
        )

    async def test_registered_with_the_client(self):
        from app.notifications.views import register_notification_buttons
        from app.notifications.yes_no import NoButton, YesButton

        client = MagicMock()
        register_notification_buttons(client)
        items = client.add_dynamic_items.call_args.args
        self.assertIn(YesButton, items)
        self.assertIn(NoButton, items)
