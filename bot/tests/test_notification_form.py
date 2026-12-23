"""The Answer button and pop-up form on notification DMs."""

import os
import time
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("DISCORD_BOT_TOKEN", "test")
os.environ.setdefault("MINMATAR_API_TOKEN", "test")  # pragma: allowlist secret

FORM = {
    "delivery_id": 77,
    "title": "How are the recruit leads working?",
    "questions": [
        {"label": "Are they helpful?", "description": "", "answer": "Yes"},
        {"label": "What to change?", "description": "Any of it", "answer": ""},
    ],
}


def _interaction(user_id=4242):
    interaction = MagicMock()
    interaction.user.id = user_id
    interaction.response.defer = AsyncMock()
    interaction.response.send_modal = AsyncMock()
    interaction.response.send_message = AsyncMock()
    interaction.followup.send = AsyncMock()
    return interaction


def _response(status, body=None):
    response = MagicMock(status_code=status)
    response.json.return_value = body or {}
    if status >= 500:
        response.raise_for_status.side_effect = RuntimeError(str(status))
    return response


class AnswerFormButtonTest(unittest.IsolatedAsyncioTestCase):
    async def click(self, **load):
        from app.notifications import forms

        interaction = _interaction()
        with patch.object(forms, "load_form", **load) as load_form:
            await forms.AnswerFormButton(77).callback(interaction)
        load_form.assert_called_once_with(77, 4242)
        return interaction

    async def test_opens_the_form_with_saved_answers(self):
        interaction = await self.click(return_value=FORM)
        modal = interaction.response.send_modal.await_args.args[0]
        self.assertEqual(FORM["title"], modal.title)
        self.assertEqual(
            ["Are they helpful?", "What to change?"],
            [label.text for label in modal.children],
        )
        self.assertEqual("Any of it", modal.children[1].description)
        self.assertEqual(["Yes", None], [box.default for box in modal.inputs])
        self.assertFalse(any(box.required for box in modal.inputs))

    async def test_long_or_missing_title_fits_discord(self):
        from app.notifications.forms import DEFAULT_TITLE, FormModal

        self.assertEqual(
            45, len(FormModal({**FORM, "title": "x" * 200}).title)
        )
        self.assertEqual(DEFAULT_TITLE, FormModal({**FORM, "title": ""}).title)

    async def test_refused_click_says_why(self):
        from app.notifications import forms

        interaction = await self.click(
            side_effect=forms.FormRefused(forms.NOT_YOURS)
        )
        interaction.response.send_message.assert_awaited_once_with(
            forms.NOT_YOURS, ephemeral=True
        )
        interaction.response.send_modal.assert_not_awaited()

    async def test_load_failure_says_try_again(self):
        from app.notifications import forms

        interaction = await self.click(side_effect=RuntimeError("down"))
        interaction.response.send_message.assert_awaited_once_with(
            forms.LOAD_FAILED, ephemeral=True
        )

    async def test_slow_load_answers_before_discord_gives_up(self):
        from app.notifications import forms

        with patch.object(forms, "LOAD_TIMEOUT", 0.05):
            interaction = await self.click(
                side_effect=lambda *_: time.sleep(0.3)
            )
        interaction.response.send_message.assert_awaited_once_with(
            forms.LOAD_FAILED, ephemeral=True
        )
        interaction.response.send_modal.assert_not_awaited()

    async def test_registered_with_the_client(self):
        from app.notifications.forms import AnswerFormButton
        from app.notifications.views import register_notification_buttons

        client = MagicMock()
        register_notification_buttons(client)
        self.assertIn(
            AnswerFormButton, client.add_dynamic_items.call_args.args
        )


class SubmitTest(unittest.IsolatedAsyncioTestCase):
    async def submit(self, response):
        from app.notifications import forms

        modal = forms.FormModal(FORM)
        modal.inputs[0]._value = " Mostly "
        modal.inputs[1]._value = ""
        interaction = _interaction()
        with patch.object(
            forms.requests, "post", return_value=response
        ) as post:
            await modal.on_submit(interaction)
        interaction.response.defer.assert_awaited_once_with(
            ephemeral=True, thinking=True
        )
        self.assertTrue(post.call_args.args[0].endswith("/deliveries/77/form"))
        self.assertEqual(
            {"discord_user_id": 4242, "answers": ["Mostly", ""]},
            post.call_args.kwargs["json"],
        )
        return interaction.followup.send.await_args.args[0]

    async def test_saves_the_answers(self):
        from app.notifications import forms

        self.assertEqual(forms.SAVED, await self.submit(_response(200)))

    async def test_refusals_say_why(self):
        from app.notifications import forms

        self.assertEqual(forms.NOT_YOURS, await self.submit(_response(403)))
        self.assertEqual(forms.GONE, await self.submit(_response(404)))
        self.assertEqual(
            "Answer at least one question.",
            await self.submit(
                _response(400, {"detail": "Answer at least one question"})
            ),
        )

    async def test_api_failure_says_it_wasnt_saved(self):
        from app.notifications import forms

        self.assertEqual(forms.SAVE_FAILED, await self.submit(_response(500)))


class LoadFormTest(unittest.TestCase):
    def test_asks_for_the_clicker(self):
        from app.notifications import forms

        with patch.object(
            forms.requests, "get", return_value=_response(200, FORM)
        ) as get:
            self.assertEqual(FORM, forms.load_form(77, 4242))
        self.assertEqual(
            {"discord_user_id": 4242}, get.call_args.kwargs["params"]
        )
        self.assertLess(get.call_args.kwargs["timeout"], 3)

    def test_refusals_say_why(self):
        from app.notifications import forms

        for status, message in ((403, forms.NOT_YOURS), (404, forms.GONE)):
            with patch.object(
                forms.requests, "get", return_value=_response(status)
            ), self.assertRaisesRegex(forms.FormRefused, message):
                forms.load_form(77, 4242)
