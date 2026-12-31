"""Discord UI for a fleet's scouting post: Take beside a request, or the menu
when there are many, and Hand back on the private answer
(docs/fleets/scouting.md).

The backend edits the post itself; these only answer the scout.
"""

from __future__ import annotations

import asyncio
import logging
import re

import discord

from app.custom_ids import (
    FLEET_SCOUT_BACK_PREFIX,
    FLEET_SCOUT_BACK_TEMPLATE,
    FLEET_SCOUT_MENU_PREFIX,
    FLEET_SCOUT_MENU_TEMPLATE,
    FLEET_SCOUT_TAKE_PREFIX,
    FLEET_SCOUT_TAKE_TEMPLATE,
    custom_id,
)

from .service import claim

logger = logging.getLogger(__name__)

TAKE_FAILED = "Couldn't give it to you. Try again in a bit."
BACK_FAILED = "Couldn't hand it back. Try again in a bit."


async def _take(interaction: discord.Interaction, request_id: int) -> None:
    # thinking: a new private reply, never an edit of the post.
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        reply = await asyncio.to_thread(
            claim, request_id, interaction.user.id, take=True
        )
    except Exception:
        logger.exception("Failed to take scouting request %s", request_id)
        await interaction.followup.send(TAKE_FAILED, ephemeral=True)
        return
    extra = {}
    if reply.link_url or reply.held:
        view = discord.ui.View(timeout=None)
        if reply.link_url:
            view.add_item(
                discord.ui.Button(
                    label=reply.link_label or "Open", url=reply.link_url
                )
            )
        if reply.held:
            view.add_item(HandBackButton(request_id))
        extra["view"] = view
    await interaction.followup.send(
        reply.message,
        ephemeral=True,
        allowed_mentions=discord.AllowedMentions.none(),
        **extra,
    )


class TakeButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=FLEET_SCOUT_TAKE_TEMPLATE,
):
    def __init__(self, request_id: int):
        super().__init__(
            discord.ui.Button(
                label="Take",
                style=discord.ButtonStyle.secondary,
                custom_id=custom_id(FLEET_SCOUT_TAKE_PREFIX, request_id),
            )
        )
        self.request_id = request_id

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
        /,
    ):
        return cls(int(match["request_id"]))

    async def callback(self, interaction: discord.Interaction):
        await _take(interaction, self.request_id)


class TakeMenu(
    discord.ui.DynamicItem[discord.ui.Select],
    template=FLEET_SCOUT_MENU_TEMPLATE,
):
    """Its options are the requests nobody has."""

    def __init__(self, fleet_id: int):
        super().__init__(
            discord.ui.Select(
                custom_id=custom_id(FLEET_SCOUT_MENU_PREFIX, fleet_id),
                placeholder="Take one",
            )
        )
        self.fleet_id = fleet_id

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Select,
        match: re.Match[str],
        /,
    ):
        return cls(int(match["fleet_id"]))

    async def callback(self, interaction: discord.Interaction):
        await _take(interaction, int(self.item.values[0]))


class HandBackButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=FLEET_SCOUT_BACK_TEMPLATE,
):
    def __init__(self, request_id: int):
        super().__init__(
            discord.ui.Button(
                label="Hand back",
                style=discord.ButtonStyle.secondary,
                custom_id=custom_id(FLEET_SCOUT_BACK_PREFIX, request_id),
            )
        )
        self.request_id = request_id

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
        /,
    ):
        return cls(int(match["request_id"]))

    async def callback(self, interaction: discord.Interaction):
        # The private answer it sits on becomes this one.
        await interaction.response.defer()
        try:
            reply = await asyncio.to_thread(
                claim, self.request_id, interaction.user.id, take=False
            )
        except Exception:
            logger.exception(
                "Failed to hand back scouting request %s", self.request_id
            )
            await interaction.followup.send(BACK_FAILED, ephemeral=True)
            return
        await interaction.edit_original_response(
            content=reply.message, view=None
        )


def register_fleet_scouting_buttons(client: discord.Client) -> None:
    client.add_dynamic_items(TakeButton, TakeMenu, HandBackButton)
