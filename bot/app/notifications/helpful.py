"""The "Was this helpful?" button on notification DMs.

The backend adds the button to Discord deliveries of notification types
registered with ask_helpful (backend: notifications/discord_buttons.py).
Clicking it opens a pop-up with Yes/No and an optional comment. The form is
static, so it opens inside Discord's three seconds; sending it saves the
answer through the API (POST /notifications/deliveries/{id}/feedback).
"""

from __future__ import annotations

import asyncio
import logging
import re

import discord
import requests

from app.custom_ids import NOTIF_HELPFUL_PREFIX, NOTIF_HELPFUL_TEMPLATE
from app.custom_ids import custom_id

from .api import NOTIFICATIONS_BASE_URL
from .service import AUTH_HEADERS

logger = logging.getLogger(__name__)

TITLE = "Was this helpful?"
COMMENT_MAX = 500
SAVED = "Thanks, your answer is saved. Click the button again to change it."
NOT_YOURS = "This message was sent to someone else."
SAVE_FAILED = "Your answer wasn't saved. Try again in a bit."


class FeedbackRefused(Exception):
    """The API said no (not the recipient, or the message is gone)."""


def save_feedback(
    delivery_id: int, discord_user_id: int, helpful: bool, comment: str
) -> dict:
    response = requests.post(
        f"{NOTIFICATIONS_BASE_URL}/deliveries/{delivery_id}/feedback",
        headers=AUTH_HEADERS,
        json={
            "discord_user_id": discord_user_id,
            "helpful": helpful,
            "comment": comment,
        },
        timeout=10,
    )
    if response.status_code in (403, 404):
        raise FeedbackRefused(str(response.status_code))
    response.raise_for_status()
    return response.json()


class HelpfulModal(discord.ui.Modal):
    """Yes/No and an optional comment."""

    def __init__(self, delivery_id: int):
        super().__init__(title=TITLE, timeout=None)
        self.delivery_id = delivery_id
        self.answer = discord.ui.Select(
            custom_id="helpful",
            placeholder="Pick one",
            options=[
                discord.SelectOption(label="Yes", value="yes"),
                discord.SelectOption(label="No", value="no"),
            ],
            min_values=1,
            max_values=1,
            required=True,
        )
        self.comment = discord.ui.TextInput(
            style=discord.TextStyle.long,
            custom_id="comment",
            required=False,
            max_length=COMMENT_MAX,
            placeholder="What made it useful, or what was off?",
        )
        self.add_item(discord.ui.Label(text="Your answer", component=self.answer))
        self.add_item(
            discord.ui.Label(
                text="Anything to add? (optional)", component=self.comment
            )
        )

    def helpful(self) -> bool:
        return bool(self.answer.values) and self.answer.values[0] == "yes"

    async def on_submit(self, interaction: discord.Interaction):
        # The API call can outlast Discord's three seconds: answer first.
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await asyncio.to_thread(
                save_feedback,
                self.delivery_id,
                interaction.user.id,
                self.helpful(),
                (self.comment.value or "").strip(),
            )
        except FeedbackRefused:
            await interaction.followup.send(NOT_YOURS, ephemeral=True)
            return
        except Exception:
            logger.exception(
                "Saving feedback on delivery %s failed", self.delivery_id
            )
            await interaction.followup.send(SAVE_FAILED, ephemeral=True)
            return
        await interaction.followup.send(SAVED, ephemeral=True)

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, /
    ) -> None:
        logger.exception("Helpful form failed", exc_info=error)


class HelpfulButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=NOTIF_HELPFUL_TEMPLATE,
):
    def __init__(self, delivery_id: int):
        super().__init__(
            discord.ui.Button(
                label=TITLE,
                style=discord.ButtonStyle.primary,
                custom_id=custom_id(NOTIF_HELPFUL_PREFIX, delivery_id),
            )
        )
        self.delivery_id = delivery_id

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
        /,
    ):
        return cls(int(match["delivery_id"]))

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(HelpfulModal(self.delivery_id))
