"""The I've done these button on a BUILD application checklist."""

from __future__ import annotations

import asyncio
import logging
import re

import discord

from app.custom_ids import (
    BUILD_APP_CONFIRM_PREFIX,
    BUILD_APP_CONFIRM_TEMPLATE,
    custom_id,
)

from .service import ConfirmError, confirm_build_application

logger = logging.getLogger(__name__)


class ConfirmBuildStepsButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=BUILD_APP_CONFIRM_TEMPLATE,
):
    def __init__(self, application_id: int):
        super().__init__(
            discord.ui.Button(
                label="I've done these",
                style=discord.ButtonStyle.success,
                custom_id=custom_id(BUILD_APP_CONFIRM_PREFIX, application_id),
            )
        )
        self.application_id = application_id

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
        /,
    ):
        return cls(int(match["application_id"]))

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            # The API updates the checklist once the confirmation is saved.
            await asyncio.to_thread(
                confirm_build_application,
                self.application_id,
                interaction.user.id,
            )
        except ConfirmError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        except Exception:
            logger.exception(
                "Failed to confirm BUILD application %s", self.application_id
            )
            await interaction.followup.send(
                "Couldn't save that. Try again in a bit.", ephemeral=True
            )
            return
        await interaction.followup.send(
            "Thanks! The checklist updates in a minute.", ephemeral=True
        )


def register_build_application_buttons(client: discord.Client) -> None:
    client.add_dynamic_items(ConfirmBuildStepsButton)
