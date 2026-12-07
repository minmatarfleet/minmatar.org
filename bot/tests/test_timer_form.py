"""The /timer modal must not block the bot's event loop."""

import threading
import unittest
from unittest.mock import AsyncMock, MagicMock, patch


class TimerFormTestCase(unittest.IsolatedAsyncioTestCase):
    async def test_submit_runs_off_the_event_loop(self):
        # pylint: disable=import-outside-toplevel
        from app.timer_form import TimerForm

        loop_thread = threading.current_thread()
        seen = {}

        def fake_submit(request):
            seen["thread"] = threading.current_thread()
            seen["request"] = request
            return {}

        form = TimerForm()
        form.timer._value = "Sosala - Fort\n0\nReinforced until 2026.10.20"
        form.corporation_name._value = "Some Corp"
        form.structure_type._value = "Fortizar"
        form.structure_state._value = "armor"
        interaction = MagicMock()
        interaction.response.send_message = AsyncMock()

        with patch("app.timer_form.submit_timer", side_effect=fake_submit):
            await form.on_submit(interaction)

        self.assertIsNot(loop_thread, seen["thread"])
        self.assertEqual("fortizar", seen["request"].type.value)
        self.assertEqual("armor", seen["request"].state.value)
        interaction.response.send_message.assert_awaited_once_with(
            "Timer submitted!"
        )

    async def test_duplicate_timer_says_already_reported(self):
        # pylint: disable=import-outside-toplevel
        from app.timer_api import TimerAlreadyReported
        from app.timer_form import TimerForm

        form = TimerForm()
        form.timer._value = "Sosala - Fort\n0\nReinforced until 2026.10.20"
        form.corporation_name._value = "Some Corp"
        form.structure_type._value = "Fortizar"
        form.structure_state._value = "armor"
        interaction = MagicMock()
        interaction.response.send_message = AsyncMock()

        with patch(
            "app.timer_form.submit_timer", side_effect=TimerAlreadyReported()
        ):
            await form.on_submit(interaction)

        interaction.response.send_message.assert_awaited_once_with(
            "Already reported: that timer is on the board.", ephemeral=True
        )


class SubmitTimerTestCase(unittest.TestCase):
    def test_submit_timer_raises_already_reported_on_409(self):
        # pylint: disable=import-outside-toplevel
        from app.timer_api import (
            EveStructureTimerRequest,
            TimerAlreadyReported,
            submit_timer,
        )

        request = EveStructureTimerRequest(
            selected_item_window="Sosala - Fort",
            corporation_name="Some Corp",
            state="armor",
            type="fortizar",
        )
        response = MagicMock(status_code=409)
        with patch("app.timer_api.requests.post", return_value=response):
            with self.assertRaises(TimerAlreadyReported):
                submit_timer(request)
        response.raise_for_status.assert_not_called()
