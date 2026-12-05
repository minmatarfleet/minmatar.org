"""The Was this helpful? button and form on notification DMs."""

import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("DISCORD_BOT_TOKEN", "test")
os.environ.setdefault("MINMATAR_API_TOKEN", "test")  # pragma: allowlist secret


def _interaction(user_id=4242):
    interaction = MagicMock()
    interaction.user.id = user_id
    interaction.response.defer = AsyncMock()
    interaction.response.send_modal = AsyncMock()
    interaction.followup.send = AsyncMock()
    return interaction


class HelpfulFormTest(unittest.IsolatedAsyncioTestCase):
    async def test_button_opens_the_form(self):
        from app.notifications.helpful import HelpfulButton, HelpfulModal

        button = HelpfulButton(77)
        self.assertEqual("notif_helpful:77", button.item.custom_id)
        interaction = _interaction()
        await button.callback(interaction)
        modal = interaction.response.send_modal.await_args.args[0]
        self.assertIsInstance(modal, HelpfulModal)
        self.assertEqual(77, modal.delivery_id)
        self.assertEqual(
            ["yes", "no"], [o.value for o in modal.answer.options]
        )
        self.assertFalse(modal.comment.required)

    async def test_submit_saves_and_answers_privately(self):
        from app.notifications import helpful

        modal = helpful.HelpfulModal(77)
        modal.answer._values = ["no"]
        modal.comment._value = "  Wrong corp  "
        interaction = _interaction()
        with patch.object(helpful, "save_feedback", return_value={}) as save:
            await modal.on_submit(interaction)
        interaction.response.defer.assert_awaited_once()
        save.assert_called_once_with(77, 4242, False, "Wrong corp")
        interaction.followup.send.assert_awaited_once_with(
            helpful.SAVED, ephemeral=True
        )

    async def test_someone_elses_message(self):
        from app.notifications import helpful

        modal = helpful.HelpfulModal(77)
        modal.answer._values = ["yes"]
        interaction = _interaction()
        with patch.object(
            helpful,
            "save_feedback",
            side_effect=helpful.FeedbackRefused("403"),
        ):
            await modal.on_submit(interaction)
        interaction.followup.send.assert_awaited_once_with(
            helpful.NOT_YOURS, ephemeral=True
        )

    async def test_api_failure(self):
        from app.notifications import helpful

        modal = helpful.HelpfulModal(77)
        modal.answer._values = ["yes"]
        interaction = _interaction()
        with patch.object(
            helpful, "save_feedback", side_effect=RuntimeError("down")
        ):
            await modal.on_submit(interaction)
        interaction.followup.send.assert_awaited_once_with(
            helpful.SAVE_FAILED, ephemeral=True
        )


class SaveFeedbackTest(unittest.TestCase):
    def test_posts_to_the_delivery(self):
        from app.notifications import helpful

        response = MagicMock(status_code=200)
        response.json.return_value = {"delivery_id": 77}
        with patch.object(
            helpful.requests, "post", return_value=response
        ) as post:
            helpful.save_feedback(77, 4242, True, "ok")
        url = post.call_args.args[0]
        self.assertTrue(url.endswith("/notifications/deliveries/77/feedback"))
        self.assertEqual(
            {"discord_user_id": 4242, "helpful": True, "comment": "ok"},
            post.call_args.kwargs["json"],
        )

    def test_refusal(self):
        from app.notifications import helpful

        with patch.object(
            helpful.requests, "post", return_value=MagicMock(status_code=403)
        ):
            with self.assertRaises(helpful.FeedbackRefused):
                helpful.save_feedback(77, 4242, True, "")
