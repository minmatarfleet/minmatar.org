"""The LP team's buttons on a buyer's ticket pass the press to the API and
show the person what it answered."""

import re
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.lp_purchases import service, views


def interaction():
    fake = MagicMock()
    fake.user.id = 7
    fake.response.defer = AsyncMock()
    fake.followup.send = AsyncMock()
    return fake


class LpPurchaseButtonsTestCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        patcher = patch.object(views, "post_action")
        self.post_action = patcher.start()
        self.addCleanup(patcher.stop)

    async def test_each_button_acts_as_the_person_who_pressed(self):
        for button, action in (
            (views.TakeButton, "take"),
            (views.CantFillButton, "cant_fill"),
            (views.IskReceivedButton, "isk_received"),
            (views.SentButton, "sent"),
            (views.RefundButton, "refund"),
        ):
            with self.subTest(action):
                press = interaction()
                await button(5).callback(press)
                self.post_action.assert_called_with(5, 7, action)
                self.assertEqual(
                    button.done, press.followup.send.await_args.args[0]
                )

    async def test_a_button_is_rebuilt_from_its_id(self):
        for button in views.BUTTONS:
            built = button(5)
            match = re.fullmatch(
                built.template, built.item.custom_id  # the id Discord keeps
            )
            again = await button.from_custom_id(None, None, match)
            self.assertEqual(5, again.purchase_id)

    async def test_a_refusal_is_shown(self):
        self.post_action.side_effect = service.LpPurchaseActionError(
            "Not you."
        )
        press = interaction()
        await views.TakeButton(5).callback(press)
        self.assertEqual("Not you.", press.followup.send.await_args.args[0])

    async def test_a_crash_says_to_try_again(self):
        self.post_action.side_effect = RuntimeError("down")
        press = interaction()
        await views.SentButton(5).callback(press)
        self.assertIn("Try again", press.followup.send.await_args.args[0])
