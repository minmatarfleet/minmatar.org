"""Staff buttons on an Associates ticket pass the press to the API and show
the person what it answered."""

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.associates import service, views


def interaction():
    fake = MagicMock()
    fake.user.id = 7
    fake.response.defer = AsyncMock()
    fake.response.send_message = AsyncMock()
    fake.response.send_modal = AsyncMock()
    fake.followup.send = AsyncMock()
    return fake


class AssociateButtonsTestCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        patcher = patch.object(views, "post_action")
        self.post_action = patcher.start()
        self.addCleanup(patcher.stop)

    async def test_accepted_acts_as_the_person_who_pressed(self):
        press = interaction()
        await views.AcceptedButton(5).callback(press)
        self.post_action.assert_called_once_with(5, 7, "accept", None, "")
        self.assertIn("Accepted", press.followup.send.await_args.args[0])

    async def test_a_refusal_is_shown(self):
        self.post_action.side_effect = service.AssociateActionError("Not you.")
        press = interaction()
        await views.AcceptedButton(5).callback(press)
        self.assertEqual("Not you.", press.followup.send.await_args.args[0])

    async def test_missing_asks_for_the_reason(self):
        press = interaction()
        await views.MissingButton(5).callback(press)
        view = press.response.send_message.await_args.kwargs["view"]
        select = view.children[0]
        self.assertEqual(
            list(views.REASONS), [option.value for option in select.options]
        )
        with patch.object(
            views.ReasonSelect, "values", ["transfers_on"], create=True
        ):
            await select.callback(interaction())
        self.post_action.assert_called_once_with(
            5, 7, "send_back", "transfers_on", ""
        )

    async def test_something_else_opens_a_form(self):
        press = interaction()
        select = views.ReasonSelect(5)
        with patch.object(
            views.ReasonSelect, "values", [views.OTHER], create=True
        ):
            await select.callback(press)
        press.response.send_modal.assert_awaited_once()
        self.post_action.assert_not_called()


class ServiceTestCase(unittest.TestCase):
    def test_the_apis_reason_reaches_the_person(self):
        with patch.object(service.requests, "post") as post:
            post.return_value.status_code = 409
            post.return_value.json.return_value = {
                "detail": "It was already accepted."
            }
            with self.assertRaisesRegex(
                service.AssociateActionError, "already accepted"
            ):
                service.post_action(5, 7, "accept")
