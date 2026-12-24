"""The Answer button on notification DMs that carry a form.

The backend sends it, instead of Mark as read, on Discord deliveries of
types registered with ask_form (backend: notifications/discord_buttons.py),
such as the alliance assistant's feedback forms. Clicking it loads the
questions and any saved answers from the API and opens a pop-up; sending it
saves the answers (GET and POST /notifications/deliveries/{id}/form).
"""

from __future__ import annotations

import asyncio
import logging
import re

import discord
import requests

from app.custom_ids import (
    NOTIF_FORM_PREFIX,
    NOTIF_FORM_TEMPLATE,
    custom_id,
)

from .api import NOTIFICATIONS_BASE_URL
from .helpful import NOT_YOURS
from .service import AUTH_HEADERS

logger = logging.getLogger(__name__)

# Discord answers a click only within 3 seconds, and the pop-up has to be
# that answer, so the form load leaves a second for the reply to arrive.
LOAD_TIMEOUT = 2.0
TITLE_MAX = 45
ANSWER_MAX = 1000
DEFAULT_TITLE = "Your feedback"
SAVED = "Thanks, saved. Click Answer again to change it."
GONE = "This form isn't available any more."
LOAD_FAILED = "The form didn't load. Click Answer again in a bit."
SAVE_FAILED = "Your answers weren't saved. Click Answer to try again."


class FormRefused(Exception):
    """The API said no; the message is for the person who clicked."""


def _checked(response: requests.Response) -> dict:
    if response.status_code == 403:
        raise FormRefused(NOT_YOURS)
    if response.status_code == 404:
        raise FormRefused(GONE)
    if response.status_code == 400:
        raise FormRefused(f"{response.json()['detail']}.")
    response.raise_for_status()
    return response.json()


def load_form(delivery_id: int, discord_user_id: int) -> dict:
    return _checked(
        requests.get(
            f"{NOTIFICATIONS_BASE_URL}/deliveries/{delivery_id}/form",
            headers=AUTH_HEADERS,
            params={"discord_user_id": discord_user_id},
            timeout=LOAD_TIMEOUT,
        )
    )


def save_form(
    delivery_id: int, discord_user_id: int, answers: list[str]
) -> dict:
    return _checked(
        requests.post(
            f"{NOTIFICATIONS_BASE_URL}/deliveries/{delivery_id}/form",
            headers=AUTH_HEADERS,
            json={"discord_user_id": discord_user_id, "answers": answers},
            timeout=10,
        )
    )


class FormModal(discord.ui.Modal):
    """One text box per question, filled with the saved answers."""

    def __init__(self, form: dict):
        title = form.get("title") or DEFAULT_TITLE
        if len(title) > TITLE_MAX:
            title = title[: TITLE_MAX - 1].rstrip() + "…"
        super().__init__(title=title, timeout=None)
        self.delivery_id = form["delivery_id"]
        self.inputs: list[discord.ui.TextInput] = []
        for index, question in enumerate(form["questions"]):
            box = discord.ui.TextInput(
                style=discord.TextStyle.long,
                custom_id=f"answer_{index}",
                required=False,
                max_length=ANSWER_MAX,
                default=question["answer"] or None,
            )
            self.inputs.append(box)
            self.add_item(
                discord.ui.Label(
                    text=question["label"],
                    description=question["description"] or None,
                    component=box,
                )
            )

    async def on_submit(self, interaction: discord.Interaction):
        # The API call can outlast Discord's three seconds: answer first.
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await asyncio.to_thread(
                save_form,
                self.delivery_id,
                interaction.user.id,
                [(box.value or "").strip() for box in self.inputs],
            )
        except FormRefused as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        except Exception:
            logger.exception(
                "Saving the form on delivery %s failed", self.delivery_id
            )
            await interaction.followup.send(SAVE_FAILED, ephemeral=True)
            return
        await interaction.followup.send(SAVED, ephemeral=True)

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, /
    ) -> None:
        logger.exception("Notification form failed", exc_info=error)


class AnswerFormButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=NOTIF_FORM_TEMPLATE,
):
    def __init__(self, delivery_id: int):
        super().__init__(
            discord.ui.Button(
                label="Answer",
                style=discord.ButtonStyle.primary,
                custom_id=custom_id(NOTIF_FORM_PREFIX, delivery_id),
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
        try:
            form = await asyncio.wait_for(
                asyncio.to_thread(
                    load_form, self.delivery_id, interaction.user.id
                ),
                timeout=LOAD_TIMEOUT,
            )
        except FormRefused as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        except Exception:
            logger.exception(
                "Loading the form on delivery %s failed", self.delivery_id
            )
            await interaction.response.send_message(
                LOAD_FAILED, ephemeral=True
            )
            return
        await interaction.response.send_modal(FormModal(form))
