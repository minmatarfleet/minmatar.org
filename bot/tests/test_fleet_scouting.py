"""Take, the menu and Hand back on a fleet's scouting post."""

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
    interaction.edit_original_response = AsyncMock()
    return interaction


class ScoutingButtonsTest(unittest.IsolatedAsyncioTestCase):
    def _reply(self, **fields):
        from app.fleet_scouting.service import ClaimReply

        return ClaimReply(**fields)

    async def test_take_answers_privately_with_both_buttons(self):
        from app.fleet_scouting import views

        interaction = _interaction()
        reply = self._reply(
            message="Vard is yours.",
            link_label="Send Local",
            link_url="https://my.minmatar.org/fleets/upcoming/7/#scouting",
            held=True,
        )
        with patch.object(views, "claim", return_value=reply) as claim:
            await views.TakeButton(5).callback(interaction)
        claim.assert_called_once_with(5, 4242, take=True)
        interaction.response.defer.assert_awaited_once_with(
            ephemeral=True, thinking=True
        )
        sent = interaction.followup.send.await_args
        self.assertTrue(sent.kwargs["ephemeral"])
        self.assertFalse(sent.kwargs["allowed_mentions"].users)
        rows = sent.kwargs["view"].to_components()
        link, back = rows[0]["components"]
        self.assertEqual("Send Local", link["label"])
        self.assertEqual("fleet_scout_back:5", back["custom_id"])

    async def test_a_refusal_has_no_buttons(self):
        from app.fleet_scouting import views

        interaction = _interaction()
        reply = self._reply(message="<@1> already took Vard.")
        with patch.object(views, "claim", return_value=reply):
            await views.TakeButton(5).callback(interaction)
        self.assertNotIn("view", interaction.followup.send.await_args.kwargs)

    async def test_the_menu_takes_the_one_picked(self):
        from app.fleet_scouting import views

        interaction = _interaction()
        menu = views.TakeMenu(7)
        menu._refresh_state(interaction, {"values": ["12"]})
        reply = self._reply(message="Dal is yours.", held=True)
        with patch.object(views, "claim", return_value=reply) as claim:
            await menu.callback(interaction)
        claim.assert_called_once_with(12, 4242, take=True)

    async def test_hand_back_replaces_the_private_answer(self):
        from app.fleet_scouting import views

        interaction = _interaction()
        reply = self._reply(message="You handed Vard back.")
        with patch.object(views, "claim", return_value=reply) as claim:
            await views.HandBackButton(5).callback(interaction)
        claim.assert_called_once_with(5, 4242, take=False)
        interaction.edit_original_response.assert_awaited_once_with(
            content="You handed Vard back.", view=None
        )

    async def test_failures_say_so_privately(self):
        from app.fleet_scouting import views

        for button, words in (
            (views.TakeButton(5), views.TAKE_FAILED),
            (views.HandBackButton(5), views.BACK_FAILED),
        ):
            interaction = _interaction()
            with (
                patch.object(views, "claim", side_effect=RuntimeError("down")),
                self.assertLogs(views.logger, "ERROR"),
            ):
                await button.callback(interaction)
            interaction.followup.send.assert_awaited_once_with(
                words, ephemeral=True
            )


class ClaimTest(unittest.TestCase):
    def test_posts_who_pressed(self):
        from app.fleet_scouting import service

        response = MagicMock()
        response.json.return_value = {"message": "Hi"}
        with patch.object(
            service.requests, "post", return_value=response
        ) as post:
            reply = service.claim(5, 4242, take=True)
        self.assertFalse(reply.held)
        self.assertTrue(
            post.call_args.args[0].endswith("/fleets/scouting/5/discord-claim")
        )
        self.assertEqual(
            {"discord_user_id": 4242, "take": True},
            post.call_args.kwargs["json"],
        )
