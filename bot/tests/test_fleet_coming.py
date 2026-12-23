"""The I'm coming button on a fleet's ping."""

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


class ComingButtonTest(unittest.IsolatedAsyncioTestCase):
    async def test_answers_privately_with_the_link(self):
        from app.fleet_coming import views
        from app.fleet_coming.service import ComingReply

        interaction = _interaction()
        reply = ComingReply(
            message="You're coming to **Roam**.",
            link_label="Change your ship",
            link_url="https://my.minmatar.org/fleets/upcoming/7",
        )
        with patch.object(views, "sign_up", return_value=reply) as sign_up:
            await views.ComingButton(7).callback(interaction)
        sign_up.assert_called_once_with(7, 4242)
        # A private reply of its own: the ping stays as it is.
        interaction.response.defer.assert_awaited_once_with(
            ephemeral=True, thinking=True
        )
        sent = interaction.followup.send.await_args
        self.assertEqual(("You're coming to **Roam**.",), sent.args)
        self.assertTrue(sent.kwargs["ephemeral"])
        self.assertFalse(sent.kwargs["allowed_mentions"].everyone)
        link = sent.kwargs["view"].children[0]
        self.assertEqual("Change your ship", link.label)
        self.assertEqual(reply.link_url, link.url)

    async def test_a_failure_says_so_privately(self):
        from app.fleet_coming import views

        interaction = _interaction()
        with (
            patch.object(views, "sign_up", side_effect=RuntimeError("down")),
            self.assertLogs(views.logger, "ERROR"),
        ):
            await views.ComingButton(7).callback(interaction)
        interaction.followup.send.assert_awaited_once_with(
            views.FAILED, ephemeral=True
        )


class SignUpTest(unittest.TestCase):
    def test_posts_who_pressed(self):
        from app.fleet_coming import service

        response = MagicMock(status_code=200)
        response.json.return_value = {"message": "Hi"}
        with patch.object(
            service.requests, "post", return_value=response
        ) as post:
            reply = service.sign_up(7, 4242)
        self.assertEqual("Hi", reply.message)
        self.assertIsNone(reply.link_url)
        self.assertTrue(
            post.call_args.args[0].endswith("/fleets/7/discord-coming")
        )
        self.assertEqual(
            {"discord_user_id": 4242}, post.call_args.kwargs["json"]
        )

    def test_a_deleted_fleet(self):
        from app.fleet_coming import service

        with patch.object(
            service.requests,
            "post",
            return_value=MagicMock(status_code=404),
        ):
            reply = service.sign_up(7, 4242)
        self.assertEqual("This fleet was deleted.", reply.message)
