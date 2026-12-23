"""Staff buttons on the help ticket of a corporation joining Associates.

The API posts the ticket (backend: applications/associate_tickets.py) and
says in it what happened; the bot only passes on the press.
"""

from __future__ import annotations

import asyncio
import logging
import re

import discord

from app.custom_ids import (
    ASSOCIATE_ACCEPT_PREFIX,
    ASSOCIATE_ACCEPT_TEMPLATE,
    ASSOCIATE_MISSING_PREFIX,
    ASSOCIATE_MISSING_TEMPLATE,
    custom_id,
)

from .service import AssociateActionError, post_action

logger = logging.getLogger(__name__)

# The reasons the API knows, as on the website's task.
OTHER = "other"
REASONS = {
    "no_application": "No application in EVE",
    "transfers_on": "Structure transfers are on",
    OTHER: "Something else",
}


async def send_action(
    interaction: discord.Interaction,
    request_id: int,
    action: str,
    *,
    done: str,
    reason: str | None = None,
    note: str = "",
) -> None:
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        await asyncio.to_thread(
            post_action,
            request_id,
            interaction.user.id,
            action,
            reason,
            note,
        )
        answer = done
    except AssociateActionError as error:
        answer = str(error)
    except Exception:
        logger.exception("Associate request %s: %s failed", request_id, action)
        answer = "That didn't work. Try again in a bit."
    await interaction.followup.send(answer, ephemeral=True)


class SomethingElseModal(discord.ui.Modal, title="What needs fixing?"):
    note = discord.ui.TextInput(
        label="The CEO sees this",
        style=discord.TextStyle.paragraph,
        max_length=300,
    )

    def __init__(self, request_id: int):
        super().__init__()
        self.request_id = request_id

    async def on_submit(self, interaction: discord.Interaction):
        await send_action(
            interaction,
            self.request_id,
            "send_back",
            done="The CEO has been told.",
            reason=OTHER,
            note=str(self.note),
        )


class ReasonSelect(discord.ui.Select):
    def __init__(self, request_id: int):
        super().__init__(
            placeholder="What does the CEO need to fix?",
            options=[
                discord.SelectOption(label=label, value=value)
                for value, label in REASONS.items()
            ],
        )
        self.request_id = request_id

    async def callback(self, interaction: discord.Interaction):
        reason = self.values[0]
        if reason == OTHER:
            await interaction.response.send_modal(
                SomethingElseModal(self.request_id)
            )
            return
        await send_action(
            interaction,
            self.request_id,
            "send_back",
            done="The CEO has been told.",
            reason=reason,
        )


class AcceptedButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=ASSOCIATE_ACCEPT_TEMPLATE,
):
    def __init__(self, request_id: int):
        super().__init__(
            discord.ui.Button(
                label="Accepted in EVE",
                style=discord.ButtonStyle.primary,
                custom_id=custom_id(ASSOCIATE_ACCEPT_PREFIX, request_id),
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
        await send_action(
            interaction,
            self.request_id,
            "accept",
            done="Accepted. The ticket closes itself.",
        )


class MissingButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=ASSOCIATE_MISSING_TEMPLATE,
):
    def __init__(self, request_id: int):
        super().__init__(
            discord.ui.Button(
                label="Something's missing",
                style=discord.ButtonStyle.secondary,
                custom_id=custom_id(ASSOCIATE_MISSING_PREFIX, request_id),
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
        view = discord.ui.View()
        view.add_item(ReasonSelect(self.request_id))
        await interaction.response.send_message(view=view, ephemeral=True)


def register_associate_buttons(client: discord.Client) -> None:
    client.add_dynamic_items(AcceptedButton, MissingButton)
