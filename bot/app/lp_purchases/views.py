"""The LP team's buttons on the help ticket of a pilot buying LP.

The API posts the ticket (backend: industry/helpers/lp_purchase_discord.py)
and says in it what happened; the bot only passes on the press.
"""

from __future__ import annotations

import asyncio
import logging
import re

import discord

from app.custom_ids import (
    LP_PURCHASE_CANT_FILL_PREFIX,
    LP_PURCHASE_CANT_FILL_TEMPLATE,
    LP_PURCHASE_ISK_PREFIX,
    LP_PURCHASE_ISK_TEMPLATE,
    LP_PURCHASE_REFUND_PREFIX,
    LP_PURCHASE_REFUND_TEMPLATE,
    LP_PURCHASE_SENT_PREFIX,
    LP_PURCHASE_SENT_TEMPLATE,
    LP_PURCHASE_TAKE_PREFIX,
    LP_PURCHASE_TAKE_TEMPLATE,
    custom_id,
)

from .service import LpPurchaseActionError, post_action

logger = logging.getLogger(__name__)


class _StepButton:
    """What the buttons share: pass the press on, say what came back."""

    prefix: str
    label: str
    action: str
    done: str

    def __init__(self, purchase_id: int):
        super().__init__(
            discord.ui.Button(
                label=self.label,
                style=discord.ButtonStyle.primary,
                custom_id=custom_id(self.prefix, purchase_id),
            )
        )
        self.purchase_id = purchase_id

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
        /,
    ):
        return cls(int(match["purchase_id"]))

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await asyncio.to_thread(
                post_action,
                self.purchase_id,
                interaction.user.id,
                self.action,
            )
            answer = self.done
        except LpPurchaseActionError as error:
            answer = str(error)
        except Exception:
            logger.exception(
                "LP order %s: %s failed", self.purchase_id, self.action
            )
            answer = "That didn't work. Try again in a bit."
        await interaction.followup.send(answer, ephemeral=True)


class TakeButton(
    _StepButton,
    discord.ui.DynamicItem[discord.ui.Button],
    template=LP_PURCHASE_TAKE_TEMPLATE,
):
    prefix = LP_PURCHASE_TAKE_PREFIX
    label = "Take the order"
    action = "take"
    done = "It's yours. The buyer has been told how to pay."


class CantFillButton(
    _StepButton,
    discord.ui.DynamicItem[discord.ui.Button],
    template=LP_PURCHASE_CANT_FILL_TEMPLATE,
):
    prefix = LP_PURCHASE_CANT_FILL_PREFIX
    label = "Can't fill it"
    action = "cant_fill"
    done = "The buyer has been told. The ticket closes itself."


class IskReceivedButton(
    _StepButton,
    discord.ui.DynamicItem[discord.ui.Button],
    template=LP_PURCHASE_ISK_TEMPLATE,
):
    prefix = LP_PURCHASE_ISK_PREFIX
    label = "ISK received"
    action = "isk_received"
    done = "The buyer has been told. Send their order next."


class SentButton(
    _StepButton,
    discord.ui.DynamicItem[discord.ui.Button],
    template=LP_PURCHASE_SENT_TEMPLATE,
):
    prefix = LP_PURCHASE_SENT_PREFIX
    label = "Sent"
    action = "sent"
    done = "Done. The ticket closes itself."


class RefundButton(
    _StepButton,
    discord.ui.DynamicItem[discord.ui.Button],
    template=LP_PURCHASE_REFUND_TEMPLATE,
):
    prefix = LP_PURCHASE_REFUND_PREFIX
    label = "ISK sent back"
    action = "refund"
    done = "The buyer has been told. The ticket closes itself."


BUTTONS = (
    TakeButton,
    CantFillButton,
    IskReceivedButton,
    SentButton,
    RefundButton,
)


def register_lp_purchase_buttons(client: discord.Client) -> None:
    client.add_dynamic_items(*BUTTONS)
