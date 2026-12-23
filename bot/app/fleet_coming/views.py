"""Discord UI for the I'm coming button on a fleet's ping
(docs/fleet-ships-and-refits.md)."""

from __future__ import annotations

import asyncio
import logging
import re

import discord

from app.custom_ids import (
    FLEET_COMING_PREFIX,
    FLEET_COMING_TEMPLATE,
    custom_id,
)

from .service import sign_up

logger = logging.getLogger(__name__)

FAILED = "Couldn't sign you up. Try again in a bit."


class ComingButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=FLEET_COMING_TEMPLATE,
):
    """Everyone in the channel sees the ping, so the answer is always
    private to the pilot who pressed."""

    def __init__(self, fleet_id: int):
        super().__init__(
            discord.ui.Button(
                label="I'm coming",
                style=discord.ButtonStyle.success,
                custom_id=custom_id(FLEET_COMING_PREFIX, fleet_id),
            )
        )
        self.fleet_id = fleet_id

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
        /,
    ):
        return cls(int(match["fleet_id"]))

    async def callback(self, interaction: discord.Interaction):
        # thinking: a new private reply, never an edit of the ping.
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            reply = await asyncio.to_thread(
                sign_up, self.fleet_id, interaction.user.id
            )
        except Exception:
            logger.exception("Failed to sign up for fleet %s", self.fleet_id)
            await interaction.followup.send(FAILED, ephemeral=True)
            return
        extra = {}
        if reply.link_url:
            view = discord.ui.View()
            view.add_item(
                discord.ui.Button(
                    label=reply.link_label or "Open", url=reply.link_url
                )
            )
            extra["view"] = view
        await interaction.followup.send(
            reply.message,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
            **extra,
        )


def register_fleet_coming_button(client: discord.Client) -> None:
    client.add_dynamic_items(ComingButton)
