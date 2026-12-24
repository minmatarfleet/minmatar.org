"""Yes and No buttons on notification DMs that ask a question.

The backend sends them, instead of Mark as read, on Discord deliveries of
types registered with ask_yes_no (backend: notifications/discord_buttons.py),
such as the alliance assistant's permission requests. A click saves the
answer through the same API as Was this helpful? (POST
/notifications/deliveries/{id}/feedback); clicking the other button changes
it. The DM stays, so the question can be answered again. A type with its own
reply to an answer (backend: on_answer) has it in the API's response.
"""

from __future__ import annotations

import asyncio
import logging
import re

import discord

from app.custom_ids import (
    NOTIF_NO_PREFIX,
    NOTIF_NO_TEMPLATE,
    NOTIF_YES_PREFIX,
    NOTIF_YES_TEMPLATE,
    custom_id,
)

from .helpful import NOT_YOURS, SAVE_FAILED, FeedbackRefused, save_feedback

logger = logging.getLogger(__name__)

SAVED_YES = "Thanks, saved your Yes. Click No to change it."
SAVED_NO = "Thanks, saved your No. Click Yes to change it."


async def save_answer(
    interaction: discord.Interaction, delivery_id: int, answer: bool
) -> None:
    # The API call can outlast Discord's three seconds: answer first.
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        saved = await asyncio.to_thread(
            save_feedback, delivery_id, interaction.user.id, answer, ""
        )
    except FeedbackRefused:
        await interaction.followup.send(NOT_YOURS, ephemeral=True)
        return
    except Exception:
        logger.exception("Saving the answer on delivery %s failed", delivery_id)
        await interaction.followup.send(SAVE_FAILED, ephemeral=True)
        return
    await interaction.followup.send(
        saved.get("reply") or (SAVED_YES if answer else SAVED_NO),
        ephemeral=True,
    )


class YesButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=NOTIF_YES_TEMPLATE,
):
    def __init__(self, delivery_id: int):
        super().__init__(
            discord.ui.Button(
                label="Yes",
                style=discord.ButtonStyle.success,
                custom_id=custom_id(NOTIF_YES_PREFIX, delivery_id),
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
        await save_answer(interaction, self.delivery_id, True)


class NoButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=NOTIF_NO_TEMPLATE,
):
    def __init__(self, delivery_id: int):
        super().__init__(
            discord.ui.Button(
                label="No",
                style=discord.ButtonStyle.danger,
                custom_id=custom_id(NOTIF_NO_PREFIX, delivery_id),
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
        await save_answer(interaction, self.delivery_id, False)
